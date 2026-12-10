"""M3: content-based model, "Similar items" (NBD-48).

Each item is described by its text (title, category, brand, description).
The text is turned into numbers with TF-IDF, and two items are similar when
their TF-IDF vectors point in the same direction (cosine similarity).

* similar_items(item_id, n): the n items most similar to one item.
* recommend(user_id, n): the user's liked items are averaged into one
  "taste" vector, and the items closest to it are returned.

Because it only needs text, it also works for items that have no ratings yet.
It follows the interface in recommender/base.py (docs/model-interface-spec.md).

Usage (from the repo root):

    python -m recommender.evaluation \\
        --model recommender.content_based:ContentBasedRecommender \\
        --train data/clean/ratings_train.parquet --eval data/clean/ratings_val.parquet

    python -m recommender.content_based --show 10      # the 10-item manual check

Needs: pandas, numpy, scipy, scikit-learn, pyarrow (for Parquet files).
"""

import argparse
import re
from collections.abc import Mapping

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer

from recommender.base import Recommendation, Recommender

LIKED_THRESHOLD = 4  # same rule as E1: an item is "liked" at 4 or 5 stars

REASON_USER = "Similar to items you rated highly"
REASON_ITEM = "Similar to this item"


def clean_text(value):
    """Lowercase, remove symbols and extra spaces. Empty or missing values give ''."""
    if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
        return ""
    text = str(value).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)  # symbols and punctuation become spaces
    return re.sub(r"\s+", " ", text).strip()


def build_item_text(items, title_weight=2, max_description_chars=2000):
    """One cleaned text per item: title (repeated), category, brand, description."""
    title = items["title"].map(clean_text)
    category = items["category"].map(clean_text) if "category" in items else ""
    brand = items["brand"].map(clean_text) if "brand" in items else ""
    description = (
        items["description"].map(lambda d: clean_text(d)[:max_description_chars])
        if "description" in items
        else ""
    )
    parts = [" ".join([t] * title_weight) for t in title]
    text = pd.Series(parts, index=items.index)
    text = text + " " + category + " " + brand + " " + description
    return text.str.replace(r"\s+", " ", regex=True).str.strip()


class ContentBasedRecommender(Recommender):
    """TF-IDF + cosine similarity on the item text."""

    def __init__(self, items_path="data/clean/items.parquet", title_weight=2):
        self.items_path = items_path
        self.title_weight = title_weight

    # ------------------------------------------------------------------ fit
    def fit(self, train_data, items=None) -> None:
        """Learn from the training ratings and the items table.

        `train_data` is the ratings table (user_id, item_id, rating, time), or a
        mapping with "ratings" and "items". If no items table is given, it is read
        from `items_path` (the clean items file). Only training ratings are used.
        """
        if isinstance(train_data, Mapping):
            ratings = train_data["ratings"]
            if items is None:
                items = train_data.get("items")
        else:
            ratings = train_data
        if items is None:
            items = pd.read_parquet(self.items_path)

        items = items.drop_duplicates("item_id").sort_values("item_id").reset_index(drop=True)
        self.item_ids = items["item_id"].to_numpy()
        self.row_of_item = {int(i): row for row, i in enumerate(self.item_ids)}
        self.titles = dict(zip(self.item_ids.tolist(), items["title"].fillna("").tolist()))

        text = build_item_text(items, title_weight=self.title_weight)
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=2,
            max_df=0.5,
            max_features=200_000,
            sublinear_tf=True,
            dtype=np.float32,
        )
        matrix = vectorizer.fit_transform(text)  # rows are L2-normalised: dot product = cosine
        self.matrix = matrix.tocsr()
        self.matrix_by_column = matrix.tocsc()  # fast scoring against a sparse taste vector

        # What each user liked, and what each user has seen (training data only).
        self.seen_by_user = ratings.groupby("user_id")["item_id"].agg(set).to_dict()
        self.liked_rows_by_user = {}
        for user_id, group in ratings.groupby("user_id"):
            liked = group[group["rating"] >= LIKED_THRESHOLD]
            if liked.empty:  # no liked item: use the user's highest-rated items
                liked = group[group["rating"] == group["rating"].max()]
            rows = [self.row_of_item[i] for i in liked["item_id"] if i in self.row_of_item]
            if rows:
                self.liked_rows_by_user[user_id] = np.array(sorted(set(rows)))

    # ------------------------------------------------------------- helpers
    def _scores_for_vector(self, vector):
        """Cosine similarity of every item with a (sparse, 1 x features) vector."""
        vector = vector.tocsr()
        if vector.nnz == 0:
            return np.zeros(len(self.item_ids), dtype=np.float32)
        return self.matrix_by_column[:, vector.indices] @ vector.data

    def _top(self, scores, n, exclude_rows=()):
        """Row numbers of the n best items. Ties are broken by item_id (deterministic)."""
        scores = np.array(scores, dtype=np.float64)
        if len(exclude_rows):
            scores[list(exclude_rows)] = -np.inf
        k = min(n, len(scores))
        if k <= 0:
            return []
        part = np.argpartition(-scores, k - 1)[:k]
        kth = scores[part].min()
        candidates = np.flatnonzero(scores >= kth)
        order = np.lexsort((self.item_ids[candidates], -scores[candidates]))[:k]
        top = candidates[order]
        return [row for row in top if scores[row] > 0]  # drop items with no similarity at all

    # ------------------------------------------------------ public methods
    def similar_items(self, item_id, n=10) -> list[Recommendation]:
        """The n items most similar to `item_id` (never the item itself)."""
        row = self.row_of_item.get(item_id)
        if row is None or n <= 0:
            return []
        scores = self._scores_for_vector(self.matrix[row])
        rows = self._top(scores, n, exclude_rows=[row])
        return [Recommendation(int(self.item_ids[r]), float(scores[r]), REASON_ITEM) for r in rows]

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        """Items closest to the average of the items the user liked."""
        if n <= 0 or user_id not in self.seen_by_user:
            return []
        liked_rows = self.liked_rows_by_user.get(user_id)
        if liked_rows is None:
            return []

        taste = self.matrix[liked_rows].mean(axis=0)  # average of the liked items
        vector = csr_matrix(taste)
        scores = self._scores_for_vector(vector)

        exclude = set()
        if exclude_seen:
            exclude = {self.row_of_item[i] for i in self.seen_by_user[user_id] if i in self.row_of_item}
        rows = self._top(scores, n, exclude_rows=exclude)
        return [Recommendation(int(self.item_ids[r]), float(scores[r]), REASON_USER) for r in rows]


# ---------------------------------------------------------------------------
# The "check 10 items by hand" step of NBD-48
# ---------------------------------------------------------------------------

def show_examples(model, count=10, per_item=5, seed=42):
    """Print `count` random items with their most similar items, to judge them by eye."""
    rng = np.random.default_rng(seed)
    chosen = rng.choice(model.item_ids, size=min(count, len(model.item_ids)), replace=False)
    for item_id in chosen:
        print(f"\nITEM {int(item_id)}: {model.titles[int(item_id)]}")
        for rec in model.similar_items(int(item_id), n=per_item):
            print(f"   {rec.score:.2f}  {model.titles[rec.item_id]}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Show similar items for a random sample (NBD-48 manual check).")
    parser.add_argument("--train", default="data/clean/ratings_train.parquet")
    parser.add_argument("--items", default="data/clean/items.parquet")
    parser.add_argument("--show", type=int, default=10, help="how many random items to show")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    model = ContentBasedRecommender(items_path=args.items)
    model.fit(pd.read_parquet(args.train))
    show_examples(model, count=args.show, seed=args.seed)


if __name__ == "__main__":
    main()
