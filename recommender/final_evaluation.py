"""R1: the final evaluation on the test set (NBD-59).

The rule (decided on 10 Dec):
* Refit every model on TRAIN + VALIDATION together.
* Score ONCE on TEST. Nothing is tuned on test: the settings are the ones chosen
  on the validation set: the defaults of each model and of the hybrid, except M4,
  which uses 50 neighbours (see VALIDATION_SETTINGS).
* Each user's train and validation items are left out of their recommendations
  (the models are fitted on train + validation, so exclude_seen does this).

Run from the repo root:

    python -m recommender.final_evaluation \
        --train data/clean/ratings_train.parquet --val data/clean/ratings_val.parquet \
        --test data/clean/ratings_test.parquet --items data/clean/items.parquet \
        --users data/clean/users_demographics.parquet

It trains each model once, scores it with E1, and writes a markdown table to
`--out` (default r1_table.md). The table is saved again after every model, so
a crash does not lose what is done. For a quick check use --max-users 2000.
M2 (knowledge-based) has no per-user recommendations and is not scored here.
"""

import argparse
import time

import pandas as pd

from recommender import registry
from recommender.baselines import AverageRatingBaseline, SmoothedItemAverageBaseline
from recommender.evaluation import evaluate_model, read_table
from recommender.hybrid import DEFAULT_TIERS, Hybrid

COMPONENTS = ("demographic", "content", "collaborative", "mf")

# (row label, registry name or special name). The order of the table.
ROWS = [
    ("Popularity", "popular"),
    ("Global average rating", "global_average"),
    ("Smoothed item average", "smoothed_average"),
    ("M1 demographic", "demographic"),
    ("M3 content-based", "content"),
    ("M4 collaborative filtering", "collaborative"),
    ("M5 matrix factorization", "mf"),
    ("H1 hybrid", "hybrid"),
]

# Settings chosen on validation that differ from the model's default in the registry.
# M4: 50 neighbours (NBD-49, docs/results.md). M4 has weight 0 in the hybrid, so the
# hybrid row does not depend on it.
VALIDATION_SETTINGS = {"collaborative": {"n_neighbors": 50}}


class AlreadyFitted:
    """Lets E1 score a model that is already trained: fit() does nothing."""

    def __init__(self, model):
        self.model = model

    def fit(self, *args, **kwargs):
        pass

    def supports(self, name):
        return self.model.supports(name)

    def recommend(self, *args, **kwargs):
        return self.model.recommend(*args, **kwargs)

    def predict(self, *args, **kwargs):
        return self.model.predict(*args, **kwargs)


def build_and_fit(name, tables):
    """A model trained on tables["ratings"]. Returns None if it is not available."""
    if name == "global_average":
        model = AverageRatingBaseline()
        model.fit(tables["ratings"])
        return model
    if name == "smoothed_average":
        model = SmoothedItemAverageBaseline()
        model.fit(tables["ratings"])
        return model
    spec = registry.get_spec(name)
    missing = [t for t in spec.fit_inputs if tables.get(t) is None]
    if missing:
        print(f"  skipped {name}: needs the {', '.join(missing)} table", flush=True)
        return None
    settings = {**spec.kwargs, **VALIDATION_SETTINGS.get(name, {})}
    try:
        model = registry.model_class(spec)(**settings)
    except registry.ModelNotAvailable as error:
        print(f"  skipped {name}: {error}", flush=True)
        return None
    if name in VALIDATION_SETTINGS:
        print("  settings: " + ", ".join(f"{key}={getattr(model, key)}"
                                         for key in VALIDATION_SETTINGS[name]), flush=True)
    registry.fit(spec, model, tables)
    return model


def format_row(label, results):
    def cell(key, digits=4):
        return f"{results[key]:.{digits}f}" if key in results else "-"

    values = [cell(k) for k in ("precision@5", "recall@5", "ndcg@5",
                                "precision@10", "recall@10", "ndcg@10", "rmse", "mae")]
    return f"| {label} | " + " | ".join(values) + " |"


def format_table(rows, users_evaluated=None):
    head = ("| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 "
            "| RMSE | MAE |\n| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    lines = [head] + [format_row(label, res) for label, res in rows]
    lines.append("| M2 knowledge-based | not scored: it answers filter questions, "
                 "not \"what for this user\" | | | | | | | |")
    return "\n".join(lines)


def run(train, val, test, items=None, users=None, only=None, max_users=None, out=None):
    """Fit on train + validation, score on test. Returns [(label, results)]."""
    trainval = pd.concat([train, val], ignore_index=True)
    if max_users:
        keep = test["user_id"].drop_duplicates().sample(
            n=min(max_users, test["user_id"].nunique()), random_state=0)
        test = test[test["user_id"].isin(keep)]
    tables = {"ratings": trainval, "items": items, "users": users}

    fitted, results = {}, []
    wanted = [(label, name) for label, name in ROWS if only is None or name in only]
    # the hybrid reuses the already trained components, so they are trained once
    needed = {name for _, name in wanted if name != "hybrid"}
    if any(name == "hybrid" for _, name in wanted):
        needed |= set(COMPONENTS)

    for label, name in ROWS:
        if name == "hybrid" or name not in needed:
            continue
        started = time.time()
        print(f"Training {label} ...", flush=True)
        model = build_and_fit(name, tables)
        if model is None:
            continue
        fitted[name] = model
        print(f"  trained in {time.time() - started:.0f} s", flush=True)

    for label, name in wanted:
        if name == "hybrid":
            # components with weight 0 in every tier would only slow it down, so leave them out
            parts = {n: fitted[n] for n in COMPONENTS
                     if n in fitted and any(tier.get(n, 0) > 0 for tier in DEFAULT_TIERS.values())}
            model = Hybrid(parts, fit_models=False)  # the settings chosen on validation
        elif name in fitted:
            model = fitted[name]
        else:
            continue
        started = time.time()
        print(f"Scoring {label} on test ...", flush=True)
        res = evaluate_model(AlreadyFitted(model) if name != "hybrid" else _fit_counts(model, trainval),
                             trainval, test)
        print(f"  scored in {time.time() - started:.0f} s "
              f"(NDCG@10 {res['ndcg@10']:.4f}, {res['users_evaluated']} users)", flush=True)
        results.append((label, res))
        if out:
            with open(out, "w", encoding="utf-8") as handle:
                handle.write(format_table(results) + "\n")
    return results


def _fit_counts(hybrid, trainval):
    """The hybrid learns rating counts and popularity from train + validation, nothing else."""
    hybrid.fit(trainval)
    return AlreadyFitted(hybrid)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Final evaluation on the test set (R1).")
    parser.add_argument("--train", required=True)
    parser.add_argument("--val", required=True)
    parser.add_argument("--test", required=True)
    parser.add_argument("--items", required=True)
    parser.add_argument("--users", default=None, help="users table with demographics (M1)")
    parser.add_argument("--only", nargs="*", help="score only these models (registry names)")
    parser.add_argument("--max-users", type=int, default=None, help="quick check on fewer users")
    parser.add_argument("--out", default="r1_table.md")
    args = parser.parse_args(argv)

    users = read_table(args.users) if args.users else None
    results = run(read_table(args.train), read_table(args.val), read_table(args.test),
                  items=read_table(args.items), users=users, only=args.only,
                  max_users=args.max_users, out=args.out)
    print("\n" + format_table(results))
    if results:
        print(f"\nUsers scored on test: {results[0][1]['users_evaluated']}")
    print(f"Saved to {args.out}")


if __name__ == "__main__":
    main()
