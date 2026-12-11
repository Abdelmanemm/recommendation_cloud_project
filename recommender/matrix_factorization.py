"""M5: matrix factorization model, "Picked for you" (NBD-50).

Every user and every item gets a short list of hidden "taste numbers" (factors)
and one bias number. A rating is predicted as

    global average + user bias + item bias + (user taste numbers . item taste numbers)

The model is trained with ALS (alternating least squares): the user numbers are
solved with the item numbers held fixed, then the other way round, and this is
repeated a few times. Only NumPy is needed.

Follows the T3 interface in recommender/base.py: fit, recommend, predict.
Extra for new users (fold-in, no retraining): recommend_for_new_user.

Two jobs, two trained parts (class M5 combines them):
* MatrixFactorization (explicit): learns the star values. Used for predict().
* ImplicitALS: learns who interacted with what. Used for recommend(). Ratings
  alone rank badly on sparse data, so the ranked lists come from this part.

Tune the ranking part on the validation set (slow, many models):

    python -m recommender.matrix_factorization \
        --train data/clean/ratings_train.parquet --val data/clean/ratings_val.parquet

Or score one setting only (fast), for example:

    python -m recommender.matrix_factorization \
        --train data/clean/ratings_train.parquet --val data/clean/ratings_val.parquet \
        --factors 100 --iterations 5
"""

import argparse
import time

import numpy as np

from recommender.base import Recommendation, Recommender

REASON = "Picked for you based on your taste"


class MatrixFactorization(Recommender):
    """Biased matrix factorization trained with ALS.

    Regularization: the taste numbers are penalized in proportion to the number of
    ratings (reg), the biases by a fixed amount (bias_reg). The fixed penalty keeps
    items and users with very few ratings from getting extreme biases, which would
    push obscure items to the top of the recommendations. For the same reason,
    items with fewer than min_item_ratings training ratings are never recommended.
    """

    def __init__(self, n_factors=50, reg=0.1, n_iterations=10, seed=0, bias_reg=10.0,
                 min_item_ratings=5, verbose=False):
        self.n_factors = n_factors
        self.reg = reg
        # Penalty on the bias numbers. It is a fixed amount, not multiplied by the
        # number of ratings. An item with one 5-star rating then gets only a small
        # bias, instead of looking like the best item in the shop.
        self.verbose = verbose  # print progress during fit
        self.bias_reg = bias_reg
        # Items with fewer training ratings than this are never recommended. The
        # model cannot judge them well, and they are rarely what a user picks next.
        # Does not change training or predict(), so it can be changed after fit().
        self.min_item_ratings = min_item_ratings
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

        self.item_counts = np.bincount(i, minlength=n_items)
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

        started = time.time()
        for step in range(self.n_iterations):
            self.user_bias, self.user_factors = self._solve_side(
                by_user, self.item_bias, self.item_factors, self.user_bias, self.user_factors
            )
            self.item_bias, self.item_factors = self._solve_side(
                by_item, self.user_bias, self.user_factors, self.item_bias, self.item_factors
            )
            if self.verbose:
                print(f"  iteration {step + 1}/{self.n_iterations} done "
                      f"({time.time() - started:.0f} s)", flush=True)
        self._fitted = True

    def _solve_side(self, grouped, other_bias, other_factors, bias, factors):
        """Solve bias and taste numbers for one side, the other side held fixed."""
        indptr, cols, vals = grouped
        k = self.n_factors
        other = np.hstack([np.ones((len(other_bias), 1)), other_factors])
        target = vals - self.global_mean - other_bias[cols]
        new_bias, new_factors = bias.copy(), factors.copy()
        for row in range(len(indptr) - 1):
            start, end = indptr[row], indptr[row + 1]
            count = end - start
            if count == 0:
                continue
            x = other[cols[start:end]]
            a = x.T @ x + np.diag(self._penalty(count))
            w = np.linalg.solve(a, x.T @ target[start:end])
            new_bias[row], new_factors[row] = w[0], w[1:]
        return new_bias, new_factors

    def _penalty(self, count):
        """Penalty for [bias, factors]: factors grow with the rating count.

        The bias penalty is fixed (bias_reg), or, if bias_reg is None, grows with the
        rating count like the factors (best for predicting ratings, bad for ranking).
        """
        bias = self.reg * count if self.bias_reg is None else self.bias_reg
        return np.concatenate([[bias], np.full(self.n_factors, self.reg * count)])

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
        a = x.T @ x + np.diag(self._penalty(len(idx)))
        w = np.linalg.solve(a, x.T @ y)
        scores = self.global_mean + w[0] + self.item_bias + self.item_factors @ w[1:]
        return self._top_n(scores, n, idx)

    def _top_n(self, scores, n, exclude_idx):
        scores = scores.copy()
        scores[self.item_counts < self.min_item_ratings] = -np.inf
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


class ImplicitALS(Recommender):
    """Ranking model: learns who interacted with what, not the star values.

    Every rating counts as "this user interacted with this item". Higher ratings
    count more (confidence = 1 + alpha * rating / 5). This is implicit-feedback ALS
    (Hu, Koren and Volinsky, 2008). It only needs fit() and recommend().
    """

    def __init__(self, n_factors=50, reg=0.1, alpha=10.0, n_iterations=10, seed=0,
                 min_item_ratings=5, verbose=False):
        self.n_factors = n_factors
        self.reg = reg
        self.alpha = alpha
        self.n_iterations = n_iterations
        self.seed = seed
        self.min_item_ratings = min_item_ratings
        self.verbose = verbose

    def fit(self, train_data) -> None:
        users = train_data["user_id"].to_numpy()
        items = train_data["item_id"].to_numpy()
        ratings = train_data["rating"].to_numpy(dtype=float)
        self.user_ids, u = np.unique(users, return_inverse=True)
        self.item_ids, i = np.unique(items, return_inverse=True)
        self._user_index = {x.item(): k for k, x in enumerate(self.user_ids)}
        self._item_index = {x.item(): k for k, x in enumerate(self.item_ids)}
        n_users, n_items = len(self.user_ids), len(self.item_ids)
        self.item_counts = np.bincount(i, minlength=n_items)

        rng = np.random.default_rng(self.seed)
        self.user_factors = rng.normal(0, 0.1, (n_users, self.n_factors))
        self.item_factors = rng.normal(0, 0.1, (n_items, self.n_factors))

        confidence = 1.0 + self.alpha * ratings / 5.0
        by_user = _group(u, i, confidence, n_users)
        by_item = _group(i, u, confidence, n_items)
        self._seen_ptr, self._seen_items, _ = by_user

        started = time.time()
        for step in range(self.n_iterations):
            self.user_factors = self._solve_side(by_user, self.item_factors, self.user_factors)
            self.item_factors = self._solve_side(by_item, self.user_factors, self.item_factors)
            if self.verbose:
                print(f"  implicit iteration {step + 1}/{self.n_iterations} done "
                      f"({time.time() - started:.0f} s)", flush=True)

    def _solve_side(self, grouped, other, current):
        """Solve one side with the other held fixed (all items count, seen or not)."""
        indptr, cols, conf = grouped
        gram = other.T @ other + self.reg * np.eye(self.n_factors)
        new = current.copy()
        for row in range(len(indptr) - 1):
            start, end = indptr[row], indptr[row + 1]
            if end == start:
                continue
            x = other[cols[start:end]]
            c = conf[start:end]
            a = gram + (x * (c - 1.0)[:, None]).T @ x
            new[row] = np.linalg.solve(a, c @ x)
        return new

    def _fold_in(self, item_idx, conf):
        other = self.item_factors
        gram = other.T @ other + self.reg * np.eye(self.n_factors)
        x = other[item_idx]
        a = gram + (x * (conf - 1.0)[:, None]).T @ x
        return np.linalg.solve(a, conf @ x)

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        u = self._user_index.get(_key(user_id))
        if u is None:
            return []
        seen = None
        if exclude_seen:
            seen = self._seen_items[self._seen_ptr[u] : self._seen_ptr[u + 1]]
        return self._top_n(self.item_factors @ self.user_factors[u], n, seen)

    def recommend_for_new_user(self, ratings, n=10) -> list[Recommendation]:
        """Recommendations from a few (item_id, rating) pairs, with no retraining."""
        rated = [(self._item_index[_key(item)], r)
                 for item, r in ratings if _key(item) in self._item_index]
        if not rated:
            return []
        idx = np.array([k for k, _ in rated])
        conf = 1.0 + self.alpha * np.array([r for _, r in rated], dtype=float) / 5.0
        return self._top_n(self.item_factors @ self._fold_in(idx, conf), n, idx)

    _top_n = MatrixFactorization._top_n


class M5(Recommender):
    """The M5 model for the team: two trained parts behind one interface.

    * predict()        -> explicit matrix factorization (accurate star ratings)
    * recommend()      -> implicit ALS (good ranked lists)
    * recommend_for_new_user() -> implicit ALS fold-in
    """

    def __init__(self, n_factors=100, reg=0.1, explicit_factors=100, explicit_reg=0.1,
                 alpha=10.0, n_iterations=5, seed=0, min_item_ratings=5, verbose=False):
        # bias_reg=None: bias penalty grows with the rating count (best RMSE)
        self.explicit = MatrixFactorization(explicit_factors, explicit_reg, n_iterations,
                                            seed, bias_reg=None, min_item_ratings=0,
                                            verbose=verbose)
        self.implicit = ImplicitALS(n_factors, reg, alpha, n_iterations, seed,
                                    min_item_ratings, verbose)

    @property
    def min_item_ratings(self):
        return self.implicit.min_item_ratings

    @min_item_ratings.setter
    def min_item_ratings(self, value):
        self.implicit.min_item_ratings = value

    def fit(self, train_data) -> None:
        self.explicit.fit(train_data)
        self.implicit.fit(train_data)

    def predict(self, user_id, item_id) -> float:
        return self.explicit.predict(user_id, item_id)

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        return self.implicit.recommend(user_id, n, exclude_seen)

    def recommend_for_new_user(self, ratings, n=10) -> list[Recommendation]:
        return self.implicit.recommend_for_new_user(ratings, n)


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

def _ranking_ndcg(model, val, k=10, max_users=5000, liked_threshold=4):
    """NDCG@k on (up to) max_users validation users. A quick stand-in for E1."""
    from recommender.evaluation import ndcg_at_k

    liked = val[val["rating"] >= liked_threshold].groupby("user_id")["item_id"].apply(set)
    users = list(liked.index)
    rng = np.random.default_rng(0)
    if len(users) > max_users:
        users = list(rng.choice(users, size=max_users, replace=False))
    total = 0.0
    for user in users:
        recommended = [r.item_id for r in model.recommend(user, n=k)]
        total += ndcg_at_k(recommended, liked[user], k)
    return total / len(users) if users else float("nan")


def tune(train, val, factors=(50, 100), regs=(0.1,), bias_regs=(10.0, 25.0),
         min_item_ratings=(5, 20), n_iterations=10, seed=0):
    """Try every combination on the validation set.

    Returns rows sorted by NDCG@10, best first. The model is for ranking ("Picked
    for you"), so ranking quality decides. RMSE is reported too.
    min_item_ratings only affects recommendations, so it is tried on the same
    trained model without training again.
    Ratings in `val` for users or items not seen in training get the global
    average (the same rule the models follow in predict()).
    """
    rows = []
    actual = val["rating"].to_numpy(dtype=float)
    for k in factors:
        for reg in regs:
            for bias_reg in bias_regs:
                model = MatrixFactorization(k, reg, n_iterations, seed, bias_reg)
                model.fit(train)
                predicted = np.array(
                    [model.predict(u, i) for u, i in zip(val["user_id"], val["item_id"])]
                )
                rmse = float(np.sqrt(np.mean((actual - predicted) ** 2)))
                for minimum in min_item_ratings:
                    model.min_item_ratings = minimum
                    rows.append({
                        "n_factors": k, "reg": reg, "bias_reg": bias_reg,
                        "min_item_ratings": minimum, "rmse": rmse,
                        "ndcg@10": _ranking_ndcg(model, val),
                    })
    return sorted(rows, key=lambda r: -r["ndcg@10"])


def tune_implicit(train, val, factors=(50, 100), alphas=(10.0, 40.0), regs=(0.1, 1.0),
                  min_item_ratings=(0, 5), n_iterations=5, seed=0):
    """Try every ImplicitALS setting. Returns rows sorted by NDCG@10, best first.

    min_item_ratings only affects recommendations, so it is tried on the same
    trained model without training again.
    """
    rows = []
    for k in factors:
        for alpha in alphas:
            for reg in regs:
                model = ImplicitALS(k, reg, alpha, n_iterations, seed)
                model.fit(train)
                for minimum in min_item_ratings:
                    model.min_item_ratings = minimum
                    rows.append({"n_factors": k, "alpha": alpha, "reg": reg,
                                 "min_item_ratings": minimum,
                                 "ndcg@10": _ranking_ndcg(model, val)})
    return sorted(rows, key=lambda r: -r["ndcg@10"])


def main(argv=None):
    from recommender.evaluation import evaluate_model, format_results, read_table

    parser = argparse.ArgumentParser(
        description="Tune the ranking part of M5, or score one setting of M5 with E1.")
    parser.add_argument("--train", required=True, help="training ratings (.parquet or .csv)")
    parser.add_argument("--val", required=True, help="validation ratings (.parquet or .csv)")
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--factors", type=int,
                        help="give this to skip the search and score ONE setting")
    parser.add_argument("--alpha", type=float, default=10.0)
    parser.add_argument("--reg", type=float, default=0.1, help="regularization of the ranking part")
    parser.add_argument("--min-item-ratings", type=int, default=5)
    parser.add_argument("--explicit-factors", type=int, default=100,
                        help="factors of the part that predicts ratings")
    args = parser.parse_args(argv)

    train, val = read_table(args.train), read_table(args.val)

    if args.factors is not None:
        settings = {"n_factors": args.factors, "alpha": args.alpha, "reg": args.reg,
                    "min_item_ratings": args.min_item_ratings}
    else:
        results = tune_implicit(train, val, n_iterations=args.iterations)
        print("Ranking part, best NDCG@10 first (NDCG on up to 5000 users):")
        for r in results:
            print(f"  factors={r['n_factors']:<4} alpha={r['alpha']:<5} reg={r['reg']:<4} "
                  f"min_item_ratings={r['min_item_ratings']:<3} ndcg@10={r['ndcg@10']:.4f}")
        settings = results[0]

    print(f"\nSetting: ranking factors={settings['n_factors']}, alpha={settings['alpha']}, "
          f"reg={settings['reg']}, min_item_ratings={settings['min_item_ratings']}; "
          f"rating part: {args.explicit_factors} factors. Training, then scoring M5 with E1:")
    model = M5(n_factors=settings["n_factors"], reg=settings["reg"],
               explicit_factors=args.explicit_factors, alpha=settings["alpha"],
               n_iterations=args.iterations, min_item_ratings=settings["min_item_ratings"],
               verbose=True)
    print(format_results(evaluate_model(model, train, val)))


if __name__ == "__main__":
    main()
