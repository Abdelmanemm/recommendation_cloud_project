"""Build the hybrid (H1) from the models that exist, tune its weights, score it with E1.

Run from the repo root:

    python -m recommender.run_hybrid \
        --train data/clean/ratings_train.parquet --val data/clean/ratings_val.parquet \
        --items data/clean/items.parquet

Steps: train M5 and M3 once, search the weights of the "5 or more ratings" tier on
the validation set, then score the hybrid with E1 on every validation user.
The components come from recommender/registry.py. M1 and M4 are used as soon as
their code is merged, with no other change. Give --users to include M1.
Takes about 15 to 25 minutes on the clean sample. The test set is never used.
"""

import argparse
import os
import time

from recommender.evaluation import evaluate_model, format_results, read_table
from recommender.hybrid import HybridRecommender, tune_weights


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tune and score the hybrid (H1).")
    parser.add_argument("--train", required=True)
    parser.add_argument("--val", required=True)
    parser.add_argument("--items", required=True, help="items table (.parquet or .csv)")
    parser.add_argument("--users", default="data/clean/users.parquet",
                        help="users table, needed by the demographic model (M1)")
    parser.add_argument("--max-users", type=int, default=3000,
                        help="validation users used for the weight search")
    args = parser.parse_args(argv)

    train, val, items = read_table(args.train), read_table(args.val), read_table(args.items)
    users = read_table(args.users) if os.path.exists(args.users) else None

    hybrid = HybridRecommender()
    print(f"Components found: {', '.join(hybrid.models)}", flush=True)
    started = time.time()
    print("Training the components ...", flush=True)
    hybrid.fit(train, items=items, users=users)
    print(f"Trained: {', '.join(hybrid.models)} ({time.time() - started:.0f} s)", flush=True)
    models = hybrid.models
    hybrid.fit_models = False  # E1 calls fit() again: do not retrain the components

    names = ", ".join(n for n in hybrid.tiers["many"] if n in models)
    results = {}
    for scaling in ("minmax", "rank"):
        hybrid.scaling = scaling
        print(f"\nSearching the weights of the '5 or more ratings' tier ({names}), "
              f"scaling={scaling} ...", flush=True)
        results[scaling] = tune_weights(hybrid, val, tier="many", max_users=args.max_users)
        print(f"Best NDCG@10 first (on up to {args.max_users} validation users). "
              "Rows with one non-zero weight are single models:")
        for row in results[scaling][:8]:
            weights = "  ".join(f"{k}={v:<4}" for k, v in row["weights"].items())
            print(f"  {weights}  ndcg@10={row['ndcg@10']:.4f}")

    scaling = max(results, key=lambda s: results[s][0]["ndcg@10"])
    rows = results[scaling]
    single = [r for r in rows if sum(1 for v in r["weights"].values() if v) == 1]
    best = rows[0]
    best_single = max(single, key=lambda r: r["ndcg@10"])
    print(f"\nBest: scaling={scaling}, weights={best['weights']}, ndcg@10={best['ndcg@10']:.4f}")
    print(f"Best single model on the same users: {best_single['weights']}, "
          f"ndcg@10={best_single['ndcg@10']:.4f}")
    hybrid.scaling = scaling

    hybrid.tiers["many"] = best["weights"]
    print("\nScoring the hybrid with E1 on every validation user ...", flush=True)
    print(format_results(evaluate_model(hybrid, train, val)))


if __name__ == "__main__":
    main()
