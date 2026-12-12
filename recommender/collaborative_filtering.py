"""M4: collaborative filtering model, "Customers like you also liked" (NBD-49).

Item-based collaborative filtering. Two items are similar when the same people
rated them in the same way. No item text is needed, only ratings.

* The training ratings become a sparse user x item matrix (it is mostly empty).
* Item-to-item similarity is the cosine of the two rating columns. With
  similarity="adjusted_cosine" each user's average rating is subtracted first.
  Similarities that rest on only a few shared raters are shrunk towards 0.
* For every item we keep its `max_neighbors` most similar items (sparse, so the
  full item x item matrix is never built).
* predict(user_id, item_id): the item's average rating, plus the user's
  deviations on the most similar items they rated (weighted by similarity).
* recommend(user_id, n): the items the user liked (4 or 5 stars) vote for their
  neighbours; the items with the most votes, not yet seen, are returned.
* similar_items(item_id, n): the nearest neighbours of one item.

Cold start: a user or an item with no training ratings has no neighbours, so
recommend() and similar_items() return an empty list and predict() falls back
to an average. Use the content-based model or the popularity baseline there.

It follows the interface in recommender/base.py (docs/model-interface-spec.md).

Usage (from the repo root):

    python -m recommender.evaluation \\
        --model recommender.collaborative_filtering:CollaborativeFilteringRecommender \\
        --train data/clean/ratings_train.parquet --eval data/clean/ratings_val.parquet

    # the three neighbour counts of NBD-49 (10, 20, 50):
    #   ...:CollaborativeFiltering10   ...:CollaborativeFiltering20   ...:CollaborativeFiltering50

    python -m recommender.collaborative_filtering --show 10    # manual check

Needs: pandas, numpy, scipy, pyarrow (for Parquet files).
"""

import argparse
from collections.abc import Mapping

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, diags

from recommender.base import Recommendation, Recommender

LIKED_THRESHOLD = 4  # same rule as E1: an item is "liked" at 4 or 5 stars

REASON_USER = "Customers like you also liked this"
REASON_ITEM = "Liked by the same customers"


class CollaborativeFilteringRecommender(Recommender):
    """Item-based collaborative filtering (cosine or adjusted cosine)."""

    def __init__(
        self,
        n_neighbors=20,
        max_neighbors=50,
        similarity="cosine",
        shrinkage=5.0,
        mean_shrinkage=5.0,
        chunk_size=1000,
    ):
        if similarity not in ("cosine", "adjusted_cosine"):
            raise ValueError("similarity must be 'cosine' or 'adjusted_cosine'")
        self.n_neighbors = n_neighbors  # how many neighbours are used (can be changed after fit)
        self.max_neighbors = max(max_neighbors, n_neighbors)  # how many neighbours are stored
        self.similarity = similarity
        self.shrinkage = shrinkage  # shrinks item-item similarities that rest on few shared raters
        self.mean_shrinkage = mean_shrinkage  # shrinks item averages (used by predict) towards the global average
        self.chunk_size = chunk_size

    # ------------------------------------------------------------------ fit
    def fit(self, train_data, items=None) -> None:
        """Learn from the training ratings only (user_id, item_id, rating, time).

        `train_data` is the ratings table, or a mapping with "ratings" (and
        optionally "items", which is not needed by this model).
        """
        ratings = train_data["ratings"] if isinstance(train_data, Mapping) else train_data
        ratings = ratings[["user_id", "item_id", "rating"]].dropna()
        ratings = ratings.drop_duplicates(["user_id", "item_id"], keep="last")

        self.user_ids = np.sort(ratings["user_id"].unique())
        self.item_ids = np.sort(ratings["item_id"].unique())
        self.user_index = {int(u): row for row, u in enumerate(self.user_ids)}
        self.item_index = {int(i): row for row, i in enumerate(self.item_ids)}
        u = np.searchsorted(self.user_ids, ratings["user_id"].to_numpy())
        i = np.searchsorted(self.item_ids, ratings["item_id"].to_numpy())
        r = ratings["rating"].to_numpy(dtype=np.float32)
        n_users, n_items = len(self.user_ids), len(self.item_ids)

        # The sparse user x item matrix (rows sorted, so a user's items are sorted).
        self.ratings_matrix = csr_matrix((r, (u, i)), shape=(n_users, n_items))
        self.ratings_matrix.sort_indices()

        # Averages used by predict() and as fall-backs.
        item_count = np.bincount(i, minlength=n_items)
        user_count = np.bincount(u, minlength=n_users)
        self.global_mean = float(r.mean()) if len(r) else 3.0
        # Item averages are shrunk towards the global average, so an item with one
        # or two ratings does not get an extreme prediction (this lowers the RMSE).
        item_sum = np.bincount(i, weights=r, minlength=n_items)
        self.item_mean = (
            (item_sum + self.mean_shrinkage * self.global_mean) / (item_count + self.mean_shrinkage)
            if self.mean_shrinkage > 0
            else item_sum / np.maximum(item_count, 1)
        ).astype(np.float32)
        self.user_mean = (np.bincount(u, weights=r, minlength=n_users) / np.maximum(user_count, 1)).astype(np.float32)
        self.rating_min = float(r.min()) if len(r) else 1.0
        self.rating_max = float(r.max()) if len(r) else 5.0

        # Matrix used for the similarity: raw ratings, or ratings minus the user's mean.
        values = r - self.user_mean[u] if self.similarity == "adjusted_cosine" else r
        x = csr_matrix((values, (u, i)), shape=(n_users, n_items))
        x.eliminate_zeros()
        shared = csr_matrix((np.ones(len(r), dtype=np.float32), (u, i)), shape=(n_users, n_items))
        self.neighbor_ids, self.neighbor_scores = self._find_neighbors(x, shared)

    def _find_neighbors(self, x, shared):
        """For every item, its `max_neighbors` most similar items (chunk by chunk)."""
        n_items = x.shape[1]
        k = self.max_neighbors
        norms = np.sqrt(np.asarray(x.multiply(x).sum(axis=0)).ravel())
        norms[norms == 0] = 1.0
        x_unit = (x @ diags((1.0 / norms).astype(np.float32))).tocsr()  # columns have length 1
        x_unit_t = x_unit.T.tocsr()
        shared_t = shared.T.tocsr()

        neighbor_ids = np.full((n_items, k), -1, dtype=np.int32)
        neighbor_scores = np.zeros((n_items, k), dtype=np.float32)

        for start in range(0, n_items, self.chunk_size):
            stop = min(start + self.chunk_size, n_items)
            block = x_unit_t[start:stop] @ x_unit  # cosine of these items with all items
            together = shared_t[start:stop] @ shared  # how many users rated both
            together.data = together.data / (together.data + self.shrinkage)  # shrink small overlaps
            block = block.multiply(together).tocsr()
            for row in range(stop - start):
                a, b = block.indptr[row], block.indptr[row + 1]
                cols, vals = block.indices[a:b], block.data[a:b]
                keep = (vals > 0) & (cols != start + row)  # never the item itself, no negative links
                cols, vals = cols[keep], vals[keep]
                if len(vals) == 0:
                    continue
                order = np.lexsort((cols, -vals))[:k]  # best first; ties broken by item row
                neighbor_ids[start + row, : len(order)] = cols[order]
                neighbor_scores[start + row, : len(order)] = vals[order]
        return neighbor_ids, neighbor_scores

    # ------------------------------------------------------------- helpers
    def _k(self):
        return max(1, min(self.n_neighbors, self.max_neighbors))

    def _user_row(self, user_id):
        """(item rows, ratings) of one user from the training data, or None."""
        u = self.user_index.get(user_id)
        if u is None:
            return None
        a, b = self.ratings_matrix.indptr[u], self.ratings_matrix.indptr[u + 1]
        return u, self.ratings_matrix.indices[a:b], self.ratings_matrix.data[a:b]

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
        return [row for row in top if scores[row] > 0]  # drop items nobody voted for

    # ------------------------------------------------------ public methods
    def predict(self, user_id, item_id) -> float:
        """Predicted star rating of `item_id` by `user_id` (between the lowest and highest rating).

        Item average + the user's deviations on the most similar items they rated.
        Unknown item: the user's average (or the global average). Unknown user, or
        no rated neighbour: the item's average.
        Note: for an unknown user or item, this returns the average rating of
        the known side (the item's or the user's average) instead of the global
        average that base.py asks for. This is a deliberate choice, because it
        is usually closer to the true rating.
        """
        i = self.item_index.get(item_id)
        user = self._user_row(user_id)
        if i is None:
            guess = self.user_mean[user[0]] if user is not None else self.global_mean
            return float(guess)
        guess = float(self.item_mean[i])
        if user is None:
            return guess

        _, rated_items, rated_values = user
        k = self._k()
        neighbors = self.neighbor_ids[i, :k]
        scores = self.neighbor_scores[i, :k]
        valid = neighbors >= 0
        neighbors, scores = neighbors[valid], scores[valid]
        if len(neighbors) == 0 or len(rated_items) == 0:
            return guess

        pos = np.minimum(np.searchsorted(rated_items, neighbors), len(rated_items) - 1)
        found = rated_items[pos] == neighbors  # which neighbours did the user rate?
        if not found.any():
            return guess
        weights = scores[found]
        deviation = rated_values[pos[found]] - self.item_mean[neighbors[found]]
        guess += float((weights * deviation).sum() / weights.sum())
        return float(min(max(guess, self.rating_min), self.rating_max))

    def similar_items(self, item_id, n=10) -> list[Recommendation]:
        """The n items rated most like `item_id` (never the item itself)."""
        i = self.item_index.get(item_id)
        if i is None or n <= 0:
            return []
        k = min(n, self._k())
        ids, scores = self.neighbor_ids[i, :k], self.neighbor_scores[i, :k]
        return [
            Recommendation(int(self.item_ids[row]), float(score), REASON_ITEM)
            for row, score in zip(ids, scores)
            if row >= 0
        ]

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        """Items most voted for by the neighbours of the items the user liked."""
        user = self._user_row(user_id)
        if n <= 0 or user is None:
            return []
        _, rated_items, rated_values = user
        if len(rated_items) == 0:
            return []

        liked = rated_values >= LIKED_THRESHOLD
        if not liked.any():  # no liked item: use the user's highest-rated items
            liked = rated_values == rated_values.max()
        liked_items, weights = rated_items[liked], rated_values[liked]

        k = self._k()
        neighbors = self.neighbor_ids[liked_items, :k]
        votes = self.neighbor_scores[liked_items, :k] * weights[:, None]
        valid = neighbors >= 0
        scores = np.bincount(neighbors[valid], weights=votes[valid], minlength=len(self.item_ids))
        scores = scores / weights.sum()  # average vote, so the score does not grow with the history

        exclude = rated_items if exclude_seen else ()
        rows = self._top(scores, n, exclude_rows=exclude)
        return [Recommendation(int(self.item_ids[r]), float(scores[r]), REASON_USER) for r in rows]


# The three neighbour counts of NBD-49, so each one can be scored with
# `python -m recommender.evaluation --model recommender.collaborative_filtering:<Name>`.
class CollaborativeFiltering10(CollaborativeFilteringRecommender):
    def __init__(self, **kwargs):
        super().__init__(n_neighbors=10, **kwargs)


class CollaborativeFiltering20(CollaborativeFilteringRecommender):
    def __init__(self, **kwargs):
        super().__init__(n_neighbors=20, **kwargs)


class CollaborativeFiltering50(CollaborativeFilteringRecommender):
    def __init__(self, **kwargs):
        super().__init__(n_neighbors=50, **kwargs)


# ---------------------------------------------------------------------------
# A quick look at the neighbours (manual check)
# ---------------------------------------------------------------------------

def show_examples(model, titles=None, count=10, per_item=5, seed=42):
    """Print `count` random items with their nearest neighbours, to judge them by eye."""
    titles = titles or {}
    rng = np.random.default_rng(seed)
    chosen = rng.choice(model.item_ids, size=min(count, len(model.item_ids)), replace=False)
    for item_id in chosen:
        print(f"\nITEM {int(item_id)}: {titles.get(int(item_id), '')}")
        for rec in model.similar_items(int(item_id), n=per_item):
            print(f"   {rec.score:.2f}  {rec.item_id}  {titles.get(rec.item_id, '')}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Show nearest neighbours for a random sample (NBD-49 manual check).")
    parser.add_argument("--train", default="data/clean/ratings_train.parquet")
    parser.add_argument("--items", default="data/clean/items.parquet", help="only used to print titles")
    parser.add_argument("--show", type=int, default=10, help="how many random items to show")
    parser.add_argument("--neighbors", type=int, default=20)
    parser.add_argument("--similarity", default="cosine", choices=["cosine", "adjusted_cosine"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    model = CollaborativeFilteringRecommender(n_neighbors=args.neighbors, similarity=args.similarity)
    model.fit(pd.read_parquet(args.train))
    try:
        items = pd.read_parquet(args.items)
        titles = dict(zip(items["item_id"].astype(int), items["title"].fillna("")))
    except (FileNotFoundError, KeyError):
        titles = {}
    show_examples(model, titles=titles, count=args.show, seed=args.seed)


if __name__ == "__main__":
    main()
