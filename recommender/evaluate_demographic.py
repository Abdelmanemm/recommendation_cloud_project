"""Compare M1 demographic groupings and the popularity baseline using E1."""

import argparse
from itertools import combinations

from recommender.baselines import PopularityBaseline
from recommender.demographic import DEMOGRAPHIC_FIELDS, DemographicRecommender
from recommender.evaluation import KS, evaluate_model, read_table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", required=True, help="D4 users table with demographic columns")
    parser.add_argument("--train", required=True, help="Training ratings")
    parser.add_argument("--eval", required=True, help="Validation ratings")
    args = parser.parse_args(argv)

    users = read_table(args.users)
    train = read_table(args.train)
    validation = read_table(args.eval)
    columns = ["user_id", *DEMOGRAPHIC_FIELDS]
    missing = set(columns).difference(users.columns)
    if missing:
        parser.error(f"D4 users table is missing: {', '.join(sorted(missing))}")

    training_profiles = users.loc[users["user_id"].isin(train["user_id"])]
    for field in DEMOGRAPHIC_FIELDS:
        populated = training_profiles[field].astype("string").fillna("").str.strip().ne("")
        if not populated.any():
            parser.error(f"No training users have a D4 value for {field}.")

    metrics = [f"{metric}@{k}" for k in KS for metric in ("precision", "recall", "ndcg")]
    print("| Grouping | " + " | ".join(metrics) + " | Users evaluated |")
    print("| --- |" + " ---: |" * (len(metrics) + 1))

    def show(name, model):
        scores = evaluate_model(model, train, validation)
        values = [f'{scores[metric]:.6f}' for metric in metrics]
        print("| " + " | ".join([name, *values, str(scores["users_evaluated"])]) + " |")
        return scores

    baseline = show("Popularity baseline", PopularityBaseline())
    candidates = []
    for size in range(1, len(DEMOGRAPHIC_FIELDS) + 1):
        for fields in combinations(DEMOGRAPHIC_FIELDS, size):
            model = DemographicRecommender(users=users, group_fields=fields)
            scores = show(" + ".join(fields), model)
            if any(model.group_rankings.values()):
                candidates.append((fields, scores))

    if not candidates:
        parser.error("None of the D4 groupings met the minimum user and item thresholds.")

    fields, best = max(candidates, key=lambda candidate: candidate[1]["ndcg@10"])
    delta = best["ndcg@10"] - baseline["ndcg@10"]
    print(f"\nBest M1 grouping by validation NDCG@10: {' + '.join(fields)}.")
    print(f"NDCG@10 difference from popularity: {delta:+.6f}.")


if __name__ == "__main__":
    main()
