"""E1: the scoring tool for every model (NBD-45).

Takes any model that follows the interface in recommender/base.py and a
validation or test file, and returns Precision@K, Recall@K, NDCG@K and, for
models that predict ratings, RMSE and MAE.

Run it with one command (from the repo root):

    python -m recommender.evaluation --model my_module:MyModel \
        --train data/clean/ratings_train.parquet --eval data/clean/ratings_val.parquet

The files can be Parquet (the format of the NBD-41 split in data/clean) or CSV.
They need the columns user_id, item_id, rating, time. Reading Parquet needs
the pyarrow package (pip install pyarrow).

Rules used (decided for NBD-45, change them here in one place):

* LIKED_THRESHOLD = 4: an item counts as "liked" when the user rated it 4 or 5.
* K = 5 and K = 10.
* Precision@K = hits in the top K divided by K. If a model returns fewer than
  K items, the missing slots count as misses.
* Recall@K = hits in the top K divided by the number of liked items of the user.
* NDCG@K uses 1 for a liked item and 0 otherwise. The ideal list puts all liked
  items first (at most K of them).
* Ranking metrics are averaged over users who have at least one liked item in
  the evaluation file. Other users are skipped.
* Models are called with exclude_seen=True, so items from the training data
  are never recommended.
* RMSE and MAE use every row of the evaluation file. They are skipped for
  models without predict().
"""

import argparse
import importlib
import math

LIKED_THRESHOLD = 4
KS = (5, 10)


# ---------------------------------------------------------------------------
# Metric functions. They work on plain Python lists, so they are easy to test.
# ---------------------------------------------------------------------------

def precision_at_k(recommended, relevant, k):
    """Share of the top k recommended items that the user liked."""
    if k <= 0:
        raise ValueError("k must be positive")
    relevant = set(relevant)
    hits = sum(1 for item in recommended[:k] if item in relevant)
    return hits / k


def recall_at_k(recommended, relevant, k):
    """Share of the user's liked items found in the top k."""
    relevant = set(relevant)
    if not relevant:
        raise ValueError("relevant must not be empty")
    hits = sum(1 for item in recommended[:k] if item in relevant)
    return hits / len(relevant)


def ndcg_at_k(recommended, relevant, k):
    """Like precision, but hits near the top of the list count more."""
    relevant = set(relevant)
    if not relevant:
        raise ValueError("relevant must not be empty")
    dcg = sum(
        1.0 / math.log2(rank + 2)
        for rank, item in enumerate(recommended[:k])
        if item in relevant
    )
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(rank + 2) for rank in range(ideal_hits))
    return dcg / idcg


def rmse(actual, predicted):
    """Root mean squared error between real and predicted ratings."""
    if len(actual) != len(predicted) or not actual:
        raise ValueError("actual and predicted must be the same non-zero length")
    return math.sqrt(sum((a - p) ** 2 for a, p in zip(actual, predicted)) / len(actual))


def mae(actual, predicted):
    """Mean absolute error between real and predicted ratings."""
    if len(actual) != len(predicted) or not actual:
        raise ValueError("actual and predicted must be the same non-zero length")
    return sum(abs(a - p) for a, p in zip(actual, predicted)) / len(actual)


# ---------------------------------------------------------------------------
# Evaluating a model
# ---------------------------------------------------------------------------

def _supports(model, method_name, *args, **kwargs):
    """True if the model implements the optional method (no NotImplementedError)."""
    try:
        getattr(model, method_name)(*args, **kwargs)
    except NotImplementedError:
        return False
    except Exception:
        # The method exists but failed on this sample call. Let the real run
        # show the error instead of hiding it here.
        return True
    return True


def evaluate_model(model, train_data, eval_data, ks=KS, liked_threshold=LIKED_THRESHOLD):
    """Fit the model on train_data and score it on eval_data.

    train_data and eval_data are pandas DataFrames with the ratings columns
    user_id, item_id, rating, time (see docs/model-interface-spec.md).

    Returns a dict, for example:
        {"precision@5": 0.12, "recall@5": 0.2, "ndcg@5": 0.15,
         "precision@10": ..., "recall@10": ..., "ndcg@10": ...,
         "rmse": 0.98, "mae": 0.75, "users_evaluated": 1234}
    RMSE and MAE are left out for models without predict().
    """
    model.fit(train_data)

    liked = {}
    for row in eval_data.itertuples(index=False):
        if row.rating >= liked_threshold:
            liked.setdefault(row.user_id, set()).add(row.item_id)

    max_k = max(ks)
    sums = {f"{name}@{k}": 0.0 for k in ks for name in ("precision", "recall", "ndcg")}
    users_evaluated = 0

    for user_id, relevant in liked.items():
        recs = model.recommend(user_id, n=max_k, exclude_seen=True)
        recommended = [r.item_id for r in recs]
        for k in ks:
            sums[f"precision@{k}"] += precision_at_k(recommended, relevant, k)
            sums[f"recall@{k}"] += recall_at_k(recommended, relevant, k)
            sums[f"ndcg@{k}"] += ndcg_at_k(recommended, relevant, k)
        users_evaluated += 1

    results = {
        name: (total / users_evaluated if users_evaluated else float("nan"))
        for name, total in sums.items()
    }
    results["users_evaluated"] = users_evaluated

    first = next(eval_data.itertuples(index=False), None)
    if first is not None and _supports(model, "predict", first.user_id, first.item_id):
        actual = [row.rating for row in eval_data.itertuples(index=False)]
        predicted = [
            model.predict(row.user_id, row.item_id)
            for row in eval_data.itertuples(index=False)
        ]
        results["rmse"] = rmse(actual, predicted)
        results["mae"] = mae(actual, predicted)

    return results


def format_results(results):
    """Return the results as a small readable table."""
    lines = [f"{name:<16}{value:.4f}" if isinstance(value, float) else f"{name:<16}{value}"
             for name, value in results.items()]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Command line: one command for every model owner
# ---------------------------------------------------------------------------

def _load_model(spec):
    """Load a model class from 'package.module:ClassName' and create it."""
    module_name, _, class_name = spec.partition(":")
    if not class_name:
        raise SystemExit("--model must look like package.module:ClassName")
    return getattr(importlib.import_module(module_name), class_name)()


def read_table(path):
    """Read a ratings file. Parquet or CSV, chosen by the file extension."""
    import pandas as pd

    if str(path).lower().endswith(".parquet"):
        return pd.read_parquet(path)
    return pd.read_csv(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Score a recommender model (E1).")
    parser.add_argument("--model", required=True, help="package.module:ClassName")
    parser.add_argument("--train", required=True, help="training ratings (.parquet or .csv)")
    parser.add_argument("--eval", required=True, help="validation or test ratings (.parquet or .csv)")
    args = parser.parse_args(argv)

    train = read_table(args.train)
    eval_data = read_table(args.eval)
    results = evaluate_model(_load_model(args.model), train, eval_data)
    print(format_results(results))


if __name__ == "__main__":
    main()
