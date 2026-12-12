"""Ask the trained models for recommendations (NBD-52, B2).

The models come from `recommender.model_store.ModelStore` (B3), which loads the
live version from MODELS_DIR and swaps in a new one after a retrain. The hybrid
(H1) is not a separate saved model: it is built here from the models the store
already loaded (`Hybrid(models, fit_models=False)`), once per model version, so
the big models are in memory only once.

Users the models were trained on get the models' own results. Everyone else (a
new account, or a user who rated items only after the last retrain) is a "new
user": their ratings and profile are read from the database and passed to the
models that can use them (M5 fold-in, M3 similar items, M1 groups). Popularity
is the fallback for everything, so the website works even with no model.
"""

import logging
import threading
from datetime import datetime

import pandas as pd

from api import catalog
from recommender.base import Recommendation
from recommender.hybrid import Hybrid

log = logging.getLogger(__name__)

HYBRID_COMPONENTS = ("mf", "content", "demographic", "collaborative")
POPULAR_REASON = "Trending right now"
DEMOGRAPHIC_REASON = "Popular with people like you"
SAME_CATEGORY_REASON = "From the same category"
FILTER_REASON = "Matches your choices"
MAX_N = 50

# One row per approach, in the order the website shows them.
ROWS = (
    ("hybrid", "Recommended for you"),
    ("mf", "Picked for you based on your taste"),
    ("collaborative", "People with similar taste also liked"),
    ("demographic", "Popular with people like you"),
    ("popular", "Trending right now"),
)


class ModelService:
    def __init__(self, store):
        self.store = store
        self._hybrid = (None, None)  # (model version, Hybrid or None)
        self._hybrid_lock = threading.Lock()

    # ------------------------------------------------------------ models

    def model(self, name):
        return self.store.get(name) if self.store is not None else None

    def trained_seen(self, user_id):
        """Items the user rated in the training data, or None if the models do not know the user."""
        for name in ("popular", "content", "demographic"):
            model = self.model(name)
            seen = getattr(model, "seen_by_user", None)
            if seen is None and model is not None:
                seen = getattr(getattr(model, "popularity", None), "seen_by_user", None)
            if seen is not None:
                return seen.get(user_id)
        return None

    def hybrid(self):
        """The hybrid for the live model version, built on first use after a switch."""
        version = self.store.version if self.store is not None else None
        if version is None:
            return None
        current_version, hybrid = self._hybrid
        if current_version == version:
            return hybrid
        with self._hybrid_lock:
            if self._hybrid[0] != version:
                try:
                    self._hybrid = (version, self._build_hybrid())
                except Exception:  # e.g. the database is down: no hybrid row now, try again next time
                    log.exception("could not build the hybrid for version %s", version)
                    return None
            return self._hybrid[1]

    def _build_hybrid(self):
        models = {name: self.model(name) for name in HYBRID_COMPONENTS if self.model(name) is not None}
        if not models:
            return None
        hybrid = Hybrid(models, fit_models=False)
        # Skip approaches with weight 0 (today M4 in the "many" tier): calling them costs time for nothing.
        hybrid.tiers = {tier: {n: w for n, w in weights.items() if w > 0}
                        for tier, weights in hybrid.tiers.items()}
        rows = catalog.ratings_until(_trained_at_ms(self.store.manifest))
        ratings = pd.DataFrame(rows, columns=["user_id", "item_id", "rating"])
        hybrid.fit(ratings.astype("int64"))
        log.info("hybrid built from %s on %d ratings", ", ".join(sorted(models)), len(ratings))
        return hybrid

    # ------------------------------------------------- the recommendation rows

    def rows(self, user_id, n):
        """[(key, title, [Recommendation])] for the user (None = a guest), empty rows left out."""
        if user_id is None:
            return [("popular", dict(ROWS)["popular"], self.popular(n))]

        db_ratings = catalog.user_ratings(user_id)
        rated = {item for item, _ in db_ratings}
        trained = self.trained_seen(user_id)
        lists = {}
        if trained is not None:
            extra = len(rated - set(trained))  # rated in the app after the last retrain
            pool = n + extra
            hybrid = self.hybrid()
            if hybrid is not None:
                lists["hybrid"] = hybrid.recommend(user_id, n=pool)
            for name in ("mf", "collaborative", "demographic"):
                model = self.model(name)
                if model is not None and model.supports("recommend"):
                    lists[name] = model.recommend(user_id, n=pool)
            if "demographic" in lists:  # the popular fill-up has its own row
                lists["demographic"] = [r for r in lists["demographic"] if r.reason == DEMOGRAPHIC_REASON]
        else:
            profile = catalog.user_profile(user_id)
            lists["demographic"] = self.demographic_for_profile(profile, rated, n)
            lists["hybrid"] = self.hybrid_for_new_user(db_ratings, lists["demographic"], rated, n)
            mf = self.model("mf")
            if mf is not None and db_ratings and mf.supports("recommend_for_new_user"):
                lists["mf"] = mf.recommend_for_new_user(db_ratings, n=n)
        lists["popular"] = self.popular(n, exclude=rated)

        rows = []
        for key, title in ROWS:
            recs = [r for r in lists.get(key) or [] if r.item_id not in rated][:n]
            if recs:
                rows.append((key, title, recs))
        return rows

    def hybrid_for_new_user(self, db_ratings, demographic, rated, n):
        hybrid = self.hybrid()
        if hybrid is None:
            return []
        if db_ratings:
            return hybrid.recommend_for_new_user(db_ratings, n=n)
        # No ratings yet: the hybrid's "cold" tier, demographic groups and popular items.
        lists = {"demographic": demographic, "popularity": hybrid._popularity_list(rated)}
        return hybrid._combine(lists, hybrid.tiers["cold"], n, rated)

    def demographic_for_profile(self, profile, exclude, n):
        """M1 for a user it was not trained on: the best items of the user's groups."""
        model = self.model("demographic")
        if model is None or not profile or not getattr(model, "group_rankings", None):
            return []
        values = {field: (str(profile.get(field) or "").strip().casefold() or None)
                  for field in model.group_fields}
        picked, seen = [], set(exclude)
        for fields, groups in model.group_rankings.items():  # most specific groups first
            for item_id in groups.get(tuple(values[f] for f in fields), ()):
                if item_id not in seen:
                    seen.add(item_id)
                    picked.append(Recommendation(int(item_id), 1.0 / (len(picked) + 1), DEMOGRAPHIC_REASON))
                    if len(picked) == n:
                        return picked
        return picked

    def popular(self, n, exclude=()):
        """Most-rated items: from the trained popularity baseline, or straight from the database."""
        exclude = set(exclude)
        model = self.model("popular")
        if model is not None and getattr(model, "ranked_items", None) is not None:
            picked = []
            for item_id, count in model.ranked_items:
                if item_id not in exclude:
                    picked.append(Recommendation(int(item_id), float(count), POPULAR_REASON))
                    if len(picked) == n:
                        break
            return picked
        return [Recommendation(i, c, POPULAR_REASON) for i, c in catalog.popular_item_ids(n, exclude)]

    # --------------------------------------------------------- other questions

    def similar(self, item_id, category, n):
        """(source, [Recommendation]): M3 content-based, or the same category for an item M3 does not know."""
        content = self.model("content")
        if content is not None and item_id in getattr(content, "row_of_item", {}):
            recs = [r for r in content.similar_items(item_id, n=n + 1) if r.item_id != item_id][:n]
            if recs:
                return "content", recs
        if not category:
            return "none", []
        level = [part.strip() for part in category.split(">") if part.strip()][-1:]
        found = catalog.popular_item_ids(n, exclude=[item_id], category=level[0] if level else category)
        return "category", [Recommendation(i, c, SAME_CATEGORY_REASON) for i, c in found]

    def by_filters(self, filters, n):
        """(source, [Recommendation]): M2 knowledge-based, or the database when M2 is not loaded."""
        knowledge = self.model("knowledge")
        if knowledge is not None and knowledge.supports("recommend_by_filters"):
            return "knowledge", knowledge.recommend_by_filters(filters, n=n)
        found = catalog.popular_item_ids(n, **filters)
        return "popular", [Recommendation(i, c, FILTER_REASON) for i, c in found]


def _trained_at_ms(manifest):
    """The time the live models were trained, in ms, so the hybrid learns from the same ratings."""
    created = (manifest or {}).get("created_at")
    try:
        return int(datetime.fromisoformat(created).timestamp() * 1000) if created else None
    except ValueError:
        return None
