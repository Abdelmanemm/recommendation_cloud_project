"""M5: matrix factorization model, "Picked for you" (NBD-50).

Every user and every item gets a short list of hidden "taste numbers" (factors)
and one bias number. A rating is predicted as

    global average + user bias + item bias + (user taste numbers . item taste numbers)

The model is trained with ALS (alternating least squares): the user numbers are
solved with the item numbers held fixed, then the other way round, and this is
repeated a few times. Only NumPy is needed.

Follows the T3 interface in recommender/base.py: fit, recommend, predict.
Extra for new users (fold-in, no retraining): recommend_for_new_user.

Tune it on the validation set with:

    python -m recommender.matrix_factorization \
        --train data/clean/ratings_train.parquet --val data/clean/ratings_val.parquet
"""

import argparse

import numpy as np

from recommender.base import Recommendation, Recommender

REASON = "Picked for you based on your taste"


class MatrixFactorization(Recommender):
    """Biased matrix factorization trained with ALS."""

    def __init__(self, n_factors=50, reg=0.1, n_iterations=10, seed=0):
        self.n_factors = n_factors
        self.reg = reg
        self.n_iterations = n_iterations
        self.seed = seed
        self._fitted = False

    # ------------------------------------------------------------------ fit

    def fit(self, train_data) -> None:
        """Train on a ratings table with columns user_id, item_id, rating."""
        users = train_data["user_id"].to_numpy()
        items = train_data["item_id"].to_numpy()
        ratings = train_data["rating"].to_numpy(dtype=float)

        self.user_ids, u = np.unique(users, return_inverse=True)
        self.item_ids, i = np.unique(items, return_inverse=True)
        self._user_index = {x.item(): k for k, x in enumerate(self.user_ids)}
        self._item_index = {x.item(): k for k, x in enumerate(self.item_ids)}
        n_users, n_items = len(self.user_ids), len(self.item_ids)

        self.global_mean = float(ratings.mean())
        rng = np.random.default_rng(self.seed)
        k = self.n_factors
        self.user_bias = np.zeros(n_users)
        self.item_bias = np.zeros(n_items)
        self.user_factors = rng.normal(0, 0.1, (n_users, k))
        self.item_factors = rng.normal(0, 0.1, (n_items, k))

        # Ratings grouped by user and grouped by item (CSR layout).
        by_user = _group(u, i, ratings, n_users)
        by_item = _group(i, u, ratings, n_items)
        self._seen_ptr, self._seen_items, _ = by_user

        for _ in range(self.n_iterations):
            self.user_bias, self.user_factors = self._solve_side(
                by_user, self.item_bias, self.item_factors, self.user_bias, self.user_factors
            )
            self.item_bias, self.item_factors = self._solve_side(
                by_item, self.user_bias, self.user_factors, self.item_bias, self.item_factors
            )
        self._fitted = True

    def _solve_side(self, grouped, other_bias, other_factors, bias, factors):
        """Solve bias and taste numbers for one side, the other side held fixed."""
        indptr, cols, vals = grouped
        k = self.n_factors
        other = np.hstack([np.ones((len(other_bias), 1)), other_factors])
        target = vals - self.global_mean - other_bias[cols]
        new_bias, new_factors = bias.copy(), factors.copy()
        eye = np.eye(k + 1)
        for row in range(len(indptr) - 1):
            start, end = indptr[row], indptr[row + 1]
            count = end - start
            if count == 0:
                continue
            x = other[cols[start:end]]
            a = x.T @ x + self.reg * count * eye  # reg grows with the number of ratings
            w = np.linalg.solve(a, x.T @ target[start:end])
            new_bias[row], new_factors[row] = w[0], w[1:]
        return new_bias, new_factors

    # -------------------------------------------------------------- predict

    def predict(self, user_id, item_id) -> float:
        """Predicted rating, 1.0 to 5.0. Unknown user or item: global average."""
        u = self._user_index.get(_key(user_id))
        i = self._item_index.get(_key(item_id))
        if u is None or i is None:
            return float(np.clip(self.global_mean, 1.0, 5.0))
        value = (
            self.global_mean
            + self.user_bias[u]
            + self.item_bias[i]
            + self.user_factors[u] @ self.item_factors[i]
        )
        return float(np.clip(value, 1.0, 5.0))

    # ------------------------------------------------------------ recommend

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        """Top n items for a user known from training. Unknown user: empty list."""
        u = self._user_index.get(_key(user_id))
        if u is None:
            return []
        scores = (
            self.global_mean
            + self.user_bias[u]
            + self.item_bias
            + self.item_factors @ self.user_factors[u]
        )
        seen = None
        if exclude_seen:
            seen = self._seen_items[self._seen_ptr[u] : self._seen_ptr[u + 1]]
        return self._top_n(scores, n, seen)

    def recommend_for_new_user(self, ratings, n=10) -> list[Recommendation]:
        """Recommendations for a user who is not in the training data.

        `ratings` is a list of (item_id, rating) pairs, for example the first
        5 ratings of the new user. Their taste numbers are worked out from these
        ratings alone (fold-in), with no retraining. Items they rated are left out.
        Returns an empty list if none of the items are known.
        """
        rated = [(self._item_index[_key(item)], r)
                 for item, r in ratings if _key(item) in self._item_index]
        if not rated:
            return []
        idx = np.array([i for i, _ in rated])
        vals = np.array([r for _, r in rated], dtype=float)
        x = np.hstack([np.ones((len(idx), 1)), self.item_factors[idx]])
        y = vals - self.global_mean - self.item_bias[idx]
        a = x.T @ x + self.reg * len(idx) * np.eye(self.n_factors + 1)
        w = np.linalg.solve(a, x.T @ y)
        scores = self.global_mean + w[0] + self.item_bias + self.item_factors @ w[1:]
        return self._top_n(scores, n, idx)

    def _top_n(self, scores, n, exclude_idx):
        scores = scores.copy()
        if exclude_idx is not None and len(exclude_idx):
            scores[exclude_idx] = -np.inf
        n = min(n, int(np.isfinite(scores).sum()))
        if n <= 0:
            return []
        # Highest score first; ties broken by item position, so results are repeatable.
        order = np.lexsort((np.arange(len(scores)), -scores))[:n]
        return [
            Recommendation(self.item_ids[i].item(), float(scores[i]), REASON)
            for i in order
        ]


# ---------------------------------------------------------------- helpers

def _key(value):
    """Plain Python value, so numpy ints and ints find the same dictionary key."""
    return value.item() if hasattr(value, "item") else value


def _group(rows, cols, vals, n_rows):
    """Group (row, col, val) triples by row. Returns (indptr, cols, vals)."""
    order = np.argsort(rows, kind="stable")
    counts = np.bincount(rows, minlength=n_rows)
    indptr = np.concatenate([[0], np.cumsum(counts)])
    return indptr, cols[order], vals[order]


# ----------------------------------------------------------------- tuning

def tune(train, val, factors=(20, 50, 100), regs=(0.05, 0.1, 0.2), n_iterations=10, seed=0):
    """Try every combination on the validation set. Returns rows sorted by RMSE.

    Ratings in `val` for users or items not seen in training get the global
    average (the same rule the models follow in predict()).
    """
    rows = []
    for k in factors:
        for reg in regs:
            model = MatrixFactorization(k, reg, n_iterations, seed)
            model.fit(train)
            actual = val["rating"].to_numpy(dtype=float)
            predicted = np.array(
                [model.predict(u, i) for u, i in zip(val["user_id"], val["item_id"])]
            )
            rows.append(
                {"n_factors": k, "reg": reg,
                 "rmse": float(np.sqrt(np.mean((actual - predicted) ** 2)))}
            )
    return sorted(rows, key=lambda r: r["rmse"])


def main(argv=None):
    from recommender.evaluation import evaluate_model, format_results, read_table

    parser = argparse.ArgumentParser(description="Tune M5 on the validation set.")
    parser.add_argument("--train", required=True, help="training ratings (.parquet or .csv)")
    parser.add_argument("--val", required=True, help="validation ratings (.parquet or .csv)")
    parser.add_argument("--iterations", type=int, default=10)
    args = parser.parse_args(argv)

    train, val = read_table(args.train), read_table(args.val)
    results = tune(train, val, n_iterations=args.iterations)
    print("Validation RMSE, best first:")
    for r in results:
        print(f"  factors={r['n_factors']:<4} reg={r['reg']:<5} rmse={r['rmse']:.4f}")
    best = results[0]
    print(f"\nBest: factors={best['n_factors']}, reg={best['reg']}. Scoring it with E1:")
    model = MatrixFactorization(best["n_factors"], best["reg"], args.iterations)
    print(format_results(evaluate_model(model, train, val)))


if __name__ == "__main__":
    main()
