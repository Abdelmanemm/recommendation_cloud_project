"""H2: cold start. Does the hybrid work for new users and new items? (NBD-57)

New users are simulated, because the split (D3) did not keep a group of them:
1. Take a sample of validation users who have enough training ratings.
2. Take ALL their ratings out of the training data and train the hybrid without them.
   (Otherwise the model would have seen them, and they would not be new.)
3. Give the hybrid only the user's first k training ratings (by time), k = 0, 1, 3,
   through recommend_for_new_user().
4. Score the recommendations on the user's validation ratings.

Rule for the note: k = 0 is the popularity list, the starting point. Everything above it
is what the first ratings buy.

New items are items with no training ratings. M3 (content-based) only needs the item
text, so it can still describe them. We report how many such items exist and how many
of the validation ratings are for them.

Run from the repo root:

    python -m recommender.cold_start \
        --train data/clean/ratings_train.parquet --val data/clean/ratings_val.parquet \
        --items data/clean/items.parquet

Takes about 5 to 10 minutes (it trains the hybrid once). The test set is never used.
"""

import argparse
import os
import time

import numpy as np

from recommender.evaluation import (LIKED_THRESHOLD, ndcg_at_k, precision_at_k,
                                    read_table, recall_at_k)


def pick_cold_users(train, val, max_users=3000, min_train_ratings=3, seed=0):
    """Validation users with at least one liked validation item and enough training ratings."""
    counts = train.groupby("user_id").size()
    liked = val[val["rating"] >= LIKED_THRESHOLD].groupby("user_id")["item_id"].apply(set)
    users = [u for u in liked.index if counts.get(u, 0) >= min_train_ratings]
    users.sort()
    if len(users) > max_users:
        users = sorted(np.random.default_rng(seed).choice(users, size=max_users, replace=False))
    return [int(u) for u in users], liked


def first_ratings(train, users, k):
    """The first k training ratings (by time) of every user, as {user: [(item, rating)]}."""
    ordered = train[train["user_id"].isin(users)].sort_values(["user_id", "time", "item_id"])
    first = {}
    for user, group in ordered.groupby("user_id"):
        first[int(user)] = list(zip(group["item_id"].head(k).tolist(),
                                    group["rating"].head(k).tolist()))
    return first


def simulate_cold_start(hybrid, train, val, users, liked, ks=(0, 1, 3), top=10,
                        give_user_id=False):
    """Score recommend_for_new_user() for every k. The hybrid must be trained WITHOUT `users`.

    give_user_id=True also passes the user id, so the demographic model (M1) can add
    "popular with people like you" from the user's profile.
    Returns {k: {"precision@10": ..., "recall@10": ..., "ndcg@10": ...}}.
    """
    results = {}
    for k in ks:
        given = first_ratings(train, users, k)
        total = {"precision": 0.0, "recall": 0.0, "ndcg": 0.0}
        for user in users:
            extra = {"user_id": user} if give_user_id else {}
            recs = hybrid.recommend_for_new_user(given.get(user, []), n=top, **extra)
            ids = [r.item_id for r in recs]
            total["precision"] += precision_at_k(ids, liked[user], top)
            total["recall"] += recall_at_k(ids, liked[user], top)
            total["ndcg"] += ndcg_at_k(ids, liked[user], top)
        results[k] = {f"{name}@{top}": value / len(users) for name, value in total.items()}
    return results


def pick_demographic_weight(hybrid, train, val, users, liked, weights=(0.0, 0.25, 0.5, 1.0),
                            ks=(0, 1, 3)):
    """Try weights for the demographic list. Returns (best weight, {weight: mean NDCG@10}).

    The mean is taken over the values of k. Use users that are NOT used for the final
    scores, so the weight is not tuned on the data it is reported on.
    """
    scores = {}
    for weight in weights:
        hybrid.new_user_weights["demographic"] = weight
        res = simulate_cold_start(hybrid, train, val, users, liked, ks=ks, give_user_id=True)
        scores[weight] = float(np.mean([res[k]["ndcg@10"] for k in ks]))
    best = max(scores, key=lambda w: (scores[w], -w))  # ties: the smaller weight
    return best, scores


def split_users(users, seed=0):
    """Two halves: one to choose the weight, one to report on."""
    shuffled = list(np.random.default_rng(seed).permutation(users))
    half = len(shuffled) // 2
    return sorted(int(u) for u in shuffled[:half]), sorted(int(u) for u in shuffled[half:])


def new_item_report(train, val, items, content_model=None, sample=200, seed=0):
    """How many items have no training ratings, and can the content model still describe them?"""
    seen = set(train["item_id"].unique())
    new_items = [i for i in items["item_id"].unique() if i not in seen]
    val_new = int((~val["item_id"].isin(seen)).sum())
    report = {"items_total": int(items["item_id"].nunique()), "new_items": len(new_items),
              "val_ratings": int(len(val)), "val_ratings_on_new_items": val_new}
    if content_model is not None and new_items:
        picks = np.random.default_rng(seed).choice(new_items, size=min(sample, len(new_items)),
                                                   replace=False)
        report["content_describes_new_items"] = float(np.mean(
            [len(content_model.similar_items(int(i), n=5)) > 0 for i in picks]))
    return report


def format_cold_start(results):
    lines = [f"{'known ratings':<15}{'Precision@10':>14}{'Recall@10':>12}{'NDCG@10':>10}"]
    for k, m in results.items():
        label = "0 (no ratings)" if k == 0 else str(k)
        lines.append(f"{label:<15}{m['precision@10']:>14.4f}{m['recall@10']:>12.4f}"
                     f"{m['ndcg@10']:>10.4f}")
    return "\n".join(lines)


def main(argv=None):
    from recommender.hybrid import HybridRecommender

    parser = argparse.ArgumentParser(description="Cold-start evaluation of the hybrid (H2).")
    parser.add_argument("--train", required=True)
    parser.add_argument("--val", required=True)
    parser.add_argument("--items", required=True)
    parser.add_argument("--users", default="data/clean/users_demographics.parquet")
    parser.add_argument("--max-users", type=int, default=3000)
    args = parser.parse_args(argv)

    train, val, items = read_table(args.train), read_table(args.val), read_table(args.items)
    users_table = read_table(args.users) if os.path.exists(args.users) else None
    if users_table is None:
        print(f"No users table at {args.users}: M1 (the demographic list) is skipped.", flush=True)

    users, liked = pick_cold_users(train, val, max_users=args.max_users)
    print(f"{len(users)} simulated new users. Training the hybrid without their ratings ...",
          flush=True)
    started = time.time()
    remaining = train[~train["user_id"].isin(users)].reset_index(drop=True)
    hybrid = HybridRecommender()
    hybrid.fit(remaining, items=items, users=users_table)
    print(f"Trained: {', '.join(hybrid.models)} ({time.time() - started:.0f} s)\n", flush=True)

    if "demographic" in hybrid.models:
        tune_users, report_users = split_users(users)
        best, scores = pick_demographic_weight(hybrid, train, val, tune_users, liked)
        print("Weight of the demographic list (M1), chosen on a separate half of the users")
        print("(mean NDCG@10 over k = 0, 1, 3):")
        for weight, score in scores.items():
            print(f"  weight={weight:<5} {score:.4f}")
        print(f"Best weight: {best}\n")
        hybrid.new_user_weights["demographic"] = 0.0
        without = simulate_cold_start(hybrid, train, val, report_users, liked)
        hybrid.new_user_weights["demographic"] = best
        with_m1 = simulate_cold_start(hybrid, train, val, report_users, liked, give_user_id=True)
        print(f"New users, scored on the other {len(report_users)} users:")
        print("Without M1 (the hybrid of H1):")
        print(format_cold_start(without))
        print("With M1 (demographic list added):")
        print(format_cold_start(with_m1))
    else:
        results = simulate_cold_start(hybrid, train, val, users, liked)
        print("New users (only the first k ratings are known):")
        print(format_cold_start(results))
        print("(M1 is not available: the demographic list is not used.)")

    report = new_item_report(remaining, val, items, hybrid.models.get("content"))
    print("\nNew items (no ratings in the training data of this run):")
    for key, value in report.items():
        print(f"  {key}: {value:.2f}" if isinstance(value, float) else f"  {key}: {value}")


if __name__ == "__main__":
    main()
