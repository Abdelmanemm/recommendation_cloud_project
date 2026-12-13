"""H1: the hybrid model. Combines the approaches M1 to M5 (NBD-54).

Which approaches are used depends on how many ratings the user has in the
training data:

    0 ratings      demographic (M1) + popular items
    1 to 4 ratings content-based (M3) + demographic (M1) + popular items
    5 or more      weighted mix of matrix factorization (M5),
                   collaborative filtering (M4) and content-based (M3)

How the mix works:
1. Each approach returns its own ranked list (a "pool" of candidates).
2. Each list is scaled so scores of different models can be added. Two ways:
   "rank": 1 / (10 + position in the list), which only looks at the order (the default,
           it tuned better).
   "minmax": best item 1.0, worst item 0.0.
3. The scaled scores are multiplied by the weight of the approach and added up.
4. The top n items win. Each item gets the reason of the approach that
   contributed most to it, so the app can show why it was recommended.

An approach that is missing, or returns nothing, is skipped. So the hybrid works
with the models that exist today, and M1 and M4 can be added later with no changes:

    Hybrid({"mf": M5(), "content": ContentModel()}, fit_models=True)

Component names: "demographic" (M1), "content" (M3), "collaborative" (M4), "mf" (M5).
"popularity" is built in. M2 (knowledge-based) answers filter questions in the app,
not "what for this user", so it is not part of the mix.

Follows the T3 interface: fit, recommend, predict.
"""

from collections import Counter, defaultdict

import numpy as np

from recommender.base import Recommendation, Recommender

try:
    from recommender.content_based import REASON_USER
except ImportError:  # scikit-learn is not installed: use the same text
    REASON_USER = "Similar to items you rated highly"

POPULARITY_REASON = "Trending right now"

# Starting weights. They are tuned on the validation set with tune_weights().
# "many" was tuned on the validation set (M5 and M3 equal, scaling by position).
# "collaborative" stays 0.0 until M4 is merged and the search is run again.
# "cold" and "few" cannot be tuned on the validation set (every validation user has
# 5 or more ratings), so they are starting values, checked by the cold-start run (H2).
DEFAULT_TIERS = {
    "cold": {"demographic": 1.0, "popularity": 0.5},
    "few": {"content": 1.0, "demographic": 0.5, "popularity": 0.5},
    "many": {"mf": 1.0, "collaborative": 0.0, "content": 1.0},
}
# "demographic" is only used when the caller gives a user_id (H2 sets its weight).
DEFAULT_NEW_USER = {"mf": 1.0, "content": 1.0, "popularity": 0.25, "demographic": 0.5}


class Hybrid(Recommender):
    def __init__(self, models, tiers=None, new_user_weights=None, few_max=4,
                 pool_size=100, fit_models=True, liked_threshold=4, scaling="rank"):
        """
        models        dict: name -> model (see the module text for the names)
        tiers         dict: "cold" / "few" / "many" -> {name: weight}
        few_max       users with 1 to few_max ratings are in the "few" tier
        pool_size     how many candidates each approach contributes
        scaling       "rank" (default) or "minmax" (see the module text)
        fit_models    True: fit() also fits every component model.
                      False: the components are already fitted, fit() only learns
                      the rating counts and popularity (use this when tuning).
        """
        self.models = dict(models)
        self.tiers = {name: dict(w) for name, w in (tiers or DEFAULT_TIERS).items()}
        self.new_user_weights = dict(new_user_weights or DEFAULT_NEW_USER)
        self.few_max = few_max
        self.pool_size = pool_size
        self.fit_models = fit_models
        self.liked_threshold = liked_threshold
        if scaling not in ("minmax", "rank"):
            raise ValueError('scaling must be "minmax" or "rank"')
        self.scaling = scaling

    # ------------------------------------------------------------------ fit

    def fit(self, train_data, **tables) -> None:
        """Train the components (if fit_models) and learn rating counts and popularity.

        `tables` are the extra tables some components need, e.g. items=..., users=...
        """
        if self.fit_models:
            self._fit_components(train_data, **tables)
        users = train_data["user_id"].to_numpy()
        items = train_data["item_id"].to_numpy()
        ratings = train_data["rating"].to_numpy()
        self.rating_counts = Counter(users.tolist())
        self.seen = defaultdict(set)
        self.liked = defaultdict(list)
        for u, i, r in zip(users.tolist(), items.tolist(), ratings.tolist()):
            self.seen[u].add(i)
            if r >= self.liked_threshold:
                self.liked[u].append(i)
        popular = Counter(items.tolist()).most_common()
        self._popular = [item for item, _ in popular]
        self._popular_counts = dict(popular)

    def _fit_components(self, train_data, **tables):
        for model in self.models.values():
            model.fit(train_data)

    # ------------------------------------------------------------ recommend

    def tier_of(self, user_id) -> str:
        count = self.rating_counts.get(_key(user_id), 0)
        if count == 0:
            return "cold"
        return "few" if count <= self.few_max else "many"

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        user_id = _key(user_id)
        weights = self.tiers[self.tier_of(user_id)]
        exclude = self.seen.get(user_id, set()) if exclude_seen else set()
        lists = {name: self._component_list(name, user_id, exclude_seen)
                 for name in weights if name == "popularity" or name in self.models}
        return self._combine(lists, weights, n, exclude)

    def recommend_for_new_user(self, ratings, n=10, user_id=None) -> list[Recommendation]:
        """Recommendations for a user who is not in the training data.

        `ratings` is a list of (item_id, rating) pairs (can be empty). Uses the
        fold-in of M5, similar items from M3 for the items the user liked, and
        popular items, mixed with `new_user_weights`.

        `user_id` is optional. If it is given and the demographic model (M1) knows
        the user's profile, the "popular with people like you" list of M1 is added
        too. This helps most when `ratings` is empty. Without `user_id` nothing changes.
        """
        ratings = [(_key(i), r) for i, r in ratings]
        exclude = {i for i, _ in ratings}
        lists = {}
        mf = self.models.get("mf")
        if mf is not None and mf.supports("recommend_for_new_user") and ratings:
            lists["mf"] = mf.recommend_for_new_user(ratings, n=self.pool_size)
        content = self.models.get("content")
        liked = [i for i, r in ratings if r >= self.liked_threshold]
        if content is not None and liked:
            lists["content"] = self._from_similar_items(content, liked)
        demographic = self.models.get("demographic")
        if user_id is not None and demographic is not None and demographic.supports("recommend"):
            lists["demographic"] = demographic.recommend(
                _key(user_id), n=self.pool_size, exclude_seen=False)
        lists["popularity"] = self._popularity_list(exclude)
        return self._combine(lists, self.new_user_weights, n, exclude)

    def predict(self, user_id, item_id) -> float:
        """Rating prediction from the first component that can predict."""
        for name in ("mf", "collaborative"):
            model = self.models.get(name)
            if model is not None and model.supports("predict"):
                return model.predict(user_id, item_id)
        raise NotImplementedError("no component model can predict ratings")

    # ------------------------------------------------------------- the parts

    def _component_list(self, name, user_id, exclude_seen):
        if name == "popularity":
            return self._popularity_list(self.seen.get(user_id, set()) if exclude_seen else set())
        model = self.models[name]
        if model.supports("recommend"):
            return model.recommend(user_id, n=self.pool_size, exclude_seen=exclude_seen)
        if model.supports("similar_items") and self.liked.get(user_id):
            return self._from_similar_items(model, self.liked[user_id])
        return []

    def _popularity_list(self, exclude):
        picked = [i for i in self._popular if i not in exclude][: self.pool_size]
        return [Recommendation(i, float(self._popular_counts[i]), POPULARITY_REASON)
                for i in picked]

    def _from_similar_items(self, model, liked_items):
        """Content-based list for a user: add up the items similar to what they liked."""
        scores = defaultdict(float)
        for item in liked_items[-5:]:  # the 5 most recent liked items
            for rec in model.similar_items(item, n=self.pool_size):
                if rec.item_id in liked_items:
                    continue
                scores[rec.item_id] += rec.score
        ranked = sorted(scores, key=lambda i: (-scores[i], i))[: self.pool_size]
        # These items are recommended because of what the USER liked, so they carry the
        # user reason, not the "Similar to this item" reason of a product page.
        return [Recommendation(i, scores[i], REASON_USER) for i in ranked]

    def _combine(self, lists, weights, n, exclude):
        totals = defaultdict(float)
        best = {}  # item -> (contribution, reason) of the strongest approach
        for name, recs in lists.items():
            weight = weights.get(name, 0.0)
            scaled = _scale(recs) if self.scaling == "minmax" else _rank_scale(recs)
            for rec, value in zip(recs, scaled):
                if rec.item_id in exclude:
                    continue
                part = weight * value
                totals[rec.item_id] += part
                if rec.item_id not in best or part > best[rec.item_id][0]:
                    best[rec.item_id] = (part, rec.reason)
        ranked = sorted(totals, key=lambda i: (-totals[i], i))[:n]
        return [Recommendation(i, float(totals[i]), best[i][1]) for i in ranked]


class HybridRecommender(Hybrid):
    """H1 for the trainer: no constructor arguments, builds its own components.

    The components come from recommender/registry.py (names "mf", "content",
    "demographic", "collaborative"). A component whose code is not in the
    repository yet, or whose extra table (items, users) is missing, is skipped
    with a message, so the hybrid works with whatever exists and grows as models
    are merged. Register it with one line:

        ModelSpec("hybrid", "recommender.hybrid:HybridRecommender", "NBD-54",
                  ("items", "users")),
    """

    COMPONENTS = ("mf", "content", "demographic", "collaborative")

    def __init__(self, specs=None, **kwargs):
        from recommender import registry

        self._specs = {}
        for spec in (specs if specs is not None else registry.MODELS):
            if spec.name in self.COMPONENTS:
                self._specs[spec.name] = spec
        models = {}
        for name, spec in self._specs.items():
            try:
                models[name] = registry.build(spec)
            except registry.ModelNotAvailable as error:
                print(f"hybrid: skipping {name}: {error}")
        super().__init__(models, **kwargs)

    def _fit_components(self, train_data, items=None, users=None, **_):
        from recommender import registry

        tables = {"ratings": train_data, "items": items, "users": users}
        for name in list(self.models):
            spec = self._specs[name]
            missing = [t for t in spec.fit_inputs if tables[t] is None]
            if missing:
                print(f"hybrid: skipping {name}: needs the {', '.join(missing)} table")
                del self.models[name]
                continue
            registry.fit(spec, self.models[name], tables)


# ----------------------------------------------------------------- helpers

def _key(value):
    return value.item() if hasattr(value, "item") else value


def _scale(recs):
    """Scale scores to 0..1 (best 1.0, worst 0.0). One item, or all equal: 1.0."""
    if not recs:
        return []
    scores = np.array([r.score for r in recs], dtype=float)
    low, high = scores.min(), scores.max()
    if high == low:
        return [1.0] * len(recs)
    return list((scores - low) / (high - low))


def _rank_scale(recs):
    """Score by position only: 1 / (10 + position). Position 0 is the best item."""
    return [1.0 / (10 + position) for position in range(len(recs))]


# ------------------------------------------------------------------ tuning

def tune_weights(hybrid, val, tier="many", grid=(0.0, 0.1, 0.25, 0.5, 1.0), k=10,
                 max_users=3000, seed=0):
    """Find the weights of one tier that give the best NDCG@k on the validation set.

    The components are asked for their lists once per user. After that every
    weight combination is cheap. Returns rows sorted by NDCG@k, best first.
    Only users that belong to `tier` are used.
    """
    import itertools

    from recommender.evaluation import ndcg_at_k

    liked = val[val["rating"] >= hybrid.liked_threshold].groupby("user_id")["item_id"].apply(set)
    users = [u for u in liked.index if hybrid.tier_of(u) == tier]
    if len(users) > max_users:
        users = list(np.random.default_rng(seed).choice(users, size=max_users, replace=False))
    if not users:
        raise ValueError(f"no validation users in the {tier!r} tier")
    names = [n for n in hybrid.tiers[tier] if n == "popularity" or n in hybrid.models]

    cache = {}
    for user in users:
        user = _key(user)
        cache[user] = {name: hybrid._component_list(name, user, True) for name in names}

    rows = []
    for combo in itertools.product(grid, repeat=len(names)):
        if not any(combo):
            continue
        weights = dict(zip(names, combo))
        total = 0.0
        for user in users:
            user = _key(user)
            recs = hybrid._combine(cache[user], weights, k, hybrid.seen.get(user, set()))
            total += ndcg_at_k([r.item_id for r in recs], liked[user], k)
        rows.append({"weights": weights, f"ndcg@{k}": total / len(users)})
    return sorted(rows, key=lambda r: -r[f"ndcg@{k}"])
