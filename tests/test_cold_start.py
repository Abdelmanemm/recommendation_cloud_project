"""Tests for recommender/cold_start.py (NBD-57).

Run with:  python -m unittest discover tests
"""

import unittest

import pandas as pd

from recommender.base import Recommendation, Recommender
from recommender.cold_start import (first_ratings, format_cold_start, new_item_report,
                                    pick_cold_users, pick_demographic_weight,
                                    simulate_cold_start, split_users)


def make_tables():
    rows = []
    for u in (1, 2, 3):  # three users, five training ratings each, one per time step
        for t, item in enumerate((10, 11, 12, 13, 14)):
            rows.append((u, item, 5, t))
    rows.append((4, 10, 5, 0))  # user 4 has only one training rating
    train = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
    val = pd.DataFrame(
        [(1, 20, 5, 9), (2, 21, 4, 9), (3, 22, 2, 9), (4, 20, 5, 9)],
        columns=["user_id", "item_id", "rating", "time"],
    )
    return train, val


class FakeHybridWithM1(Recommender):
    """With the user id and a weight above 0, the liked item 20 is recommended."""

    def __init__(self):
        self.new_user_weights = {"demographic": 0.5}

    def recommend_for_new_user(self, ratings, n=10, user_id=None):
        helped = user_id is not None and self.new_user_weights["demographic"] > 0
        return [Recommendation(20 if helped else 99, 1.0, "x")]


class FakeHybrid(Recommender):
    """Recommends 20, 21 first when it was given 3 ratings, 20 only after 1, popular else."""

    def recommend_for_new_user(self, ratings, n=10):
        if len(ratings) >= 3:
            ids = [20, 21]
        elif len(ratings) == 1:
            ids = [20]
        else:
            ids = [99]
        return [Recommendation(i, 1.0, "x") for i in ids][:n]


class ColdStartTests(unittest.TestCase):
    def test_pick_cold_users_needs_enough_training_ratings_and_a_liked_item(self):
        train, val = make_tables()
        users, liked = pick_cold_users(train, val)
        # user 3 liked nothing in validation (rating 2), user 4 has too few training ratings
        self.assertEqual(users, [1, 2])
        self.assertEqual(liked[1], {20})

    def test_first_ratings_are_the_earliest_ones(self):
        train, _ = make_tables()
        first = first_ratings(train, [1, 2], 3)
        self.assertEqual(first[1], [(10, 5), (11, 5), (12, 5)])
        self.assertEqual(first_ratings(train, [1], 0)[1], [])

    def test_simulation_scores_every_k(self):
        train, val = make_tables()
        users, liked = pick_cold_users(train, val)
        res = simulate_cold_start(FakeHybrid(), train, val, users, liked, ks=(0, 1, 3))
        self.assertEqual(res[0]["ndcg@10"], 0.0)  # recommends only item 99
        self.assertGreater(res[1]["recall@10"], 0.0)  # item 20 is liked by user 1
        self.assertGreater(res[3]["recall@10"], res[1]["recall@10"])  # 20 and 21 together
        self.assertIn("0 (no ratings)", format_cold_start(res))

    def test_demographic_weight_and_split(self):
        train, val = make_tables()
        users, liked = pick_cold_users(train, val)
        best, scores = pick_demographic_weight(FakeHybridWithM1(), train, val, users, liked,
                                               weights=(0.0, 0.5, 1.0))
        self.assertEqual(scores[0.0], 0.0)
        self.assertGreater(scores[0.5], 0.0)
        self.assertEqual(best, 0.5)  # equal to weight 1.0, so the smaller one is chosen
        first, second = split_users(list(range(10)))
        self.assertEqual(sorted(first + second), list(range(10)))
        self.assertEqual(len(first), 5)

    def test_new_item_report(self):
        train, val = make_tables()
        items = pd.DataFrame({"item_id": [10, 11, 12, 13, 14, 20, 21, 22]})

        class Content:
            def similar_items(self, item_id, n=10):
                return [Recommendation(10, 0.5, "x")] if item_id != 22 else []

        report = new_item_report(train, val, items, Content(), sample=10)
        self.assertEqual(report["new_items"], 3)  # 20, 21, 22
        self.assertEqual(report["val_ratings_on_new_items"], 4)
        self.assertAlmostEqual(report["content_describes_new_items"], 2 / 3)


if __name__ == "__main__":
    unittest.main()
