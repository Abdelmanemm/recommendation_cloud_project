"""Unit tests for recommender/evaluation.py (NBD-45).

Run with:  python -m unittest discover tests
"""

import math
import os
import tempfile
import unittest

import pandas as pd

from recommender.base import Recommendation, Recommender
from recommender.evaluation import (
    evaluate_model,
    mae,
    ndcg_at_k,
    precision_at_k,
    read_table,
    recall_at_k,
    rmse,
)

# Hand-made example with known answers.
# The model recommends [A, B, C, D, E]. The user liked {A, C, F}.
RECOMMENDED = ["A", "B", "C", "D", "E"]
RELEVANT = {"A", "C", "F"}


class MetricTests(unittest.TestCase):
    def test_precision(self):
        # 2 hits (A, C) in the top 5 -> 2/5
        self.assertAlmostEqual(precision_at_k(RECOMMENDED, RELEVANT, 5), 0.4)
        # top 3 is [A, B, C] -> 2 hits -> 2/3
        self.assertAlmostEqual(precision_at_k(RECOMMENDED, RELEVANT, 3), 2 / 3)

    def test_precision_counts_missing_slots_as_misses(self):
        self.assertAlmostEqual(precision_at_k(["A"], {"A"}, 5), 0.2)

    def test_recall(self):
        # 2 of the 3 liked items were found in the top 5
        self.assertAlmostEqual(recall_at_k(RECOMMENDED, RELEVANT, 5), 2 / 3)
        # only A in the top 1
        self.assertAlmostEqual(recall_at_k(RECOMMENDED, RELEVANT, 1), 1 / 3)

    def test_ndcg(self):
        # hits at ranks 1 and 3: DCG = 1/log2(2) + 1/log2(4) = 1.5
        # ideal puts 3 hits first: 1 + 1/log2(3) + 1/log2(4)
        ideal = 1 + 1 / math.log2(3) + 0.5
        self.assertAlmostEqual(ndcg_at_k(RECOMMENDED, RELEVANT, 5), 1.5 / ideal)

    def test_ndcg_perfect_and_empty(self):
        self.assertAlmostEqual(ndcg_at_k(["A", "C", "F"], RELEVANT, 3), 1.0)
        self.assertEqual(ndcg_at_k(["X", "Y"], RELEVANT, 2), 0.0)

    def test_ndcg_rewards_hits_near_the_top(self):
        high = ndcg_at_k(["A", "X", "Y"], {"A"}, 3)
        low = ndcg_at_k(["X", "Y", "A"], {"A"}, 3)
        self.assertGreater(high, low)

    def test_rmse_and_mae(self):
        actual = [5, 3, 4]
        predicted = [4, 3, 6]
        # errors: 1, 0, 2
        self.assertAlmostEqual(mae(actual, predicted), 1.0)
        self.assertAlmostEqual(rmse(actual, predicted), math.sqrt(5 / 3))

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            precision_at_k(RECOMMENDED, RELEVANT, 0)
        with self.assertRaises(ValueError):
            recall_at_k(RECOMMENDED, set(), 5)
        with self.assertRaises(ValueError):
            rmse([], [])


class FixedModel(Recommender):
    """Always recommends the same list. Has no predict()."""

    def __init__(self, items):
        self.items = items

    def fit(self, train_data):
        self.train_data = train_data

    def recommend(self, user_id, n=10, exclude_seen=True):
        return [Recommendation(i, 1.0, "test") for i in self.items[:n]]


class FixedRatingModel(FixedModel):
    """Same as FixedModel, but also predicts a fixed rating."""

    def __init__(self, items, rating):
        super().__init__(items)
        self.rating = rating

    def predict(self, user_id, item_id):
        return self.rating


class FilterOnlyModel(Recommender):
    """Like M2: only recommend_by_filters, no recommend(user_id)."""

    def fit(self, train_data):
        pass

    def recommend_by_filters(self, filters, n=10):
        return []


class EvaluateModelTests(unittest.TestCase):
    def setUp(self):
        self.train = pd.DataFrame(
            {"user_id": [1], "item_id": [99], "rating": [5], "time": [0]}
        )
        # User 1 liked A and C, rated B low. User 2 liked only Z.
        # User 3 liked nothing, so is skipped for ranking metrics.
        self.eval = pd.DataFrame(
            {
                "user_id": [1, 1, 1, 2, 3],
                "item_id": ["A", "B", "C", "Z", "A"],
                "rating": [5, 2, 4, 5, 3],
                "time": [1, 2, 3, 4, 5],
            }
        )

    def test_ranking_metrics_average_over_users(self):
        model = FixedModel(["A", "B", "C", "D", "E"])
        res = evaluate_model(model, self.train, self.eval, ks=(5,))
        self.assertEqual(res["users_evaluated"], 2)
        # user 1: precision 2/5, recall 2/2. user 2: precision 0, recall 0.
        self.assertAlmostEqual(res["precision@5"], 0.2)
        self.assertAlmostEqual(res["recall@5"], 0.5)

    def test_rmse_mae_skipped_without_predict(self):
        res = evaluate_model(FixedModel(["A"]), self.train, self.eval, ks=(5,))
        self.assertNotIn("rmse", res)
        self.assertNotIn("mae", res)

    def test_rmse_mae_present_with_predict(self):
        res = evaluate_model(FixedRatingModel(["A"], 4.0), self.train, self.eval, ks=(5,))
        # real ratings 5, 2, 4, 5, 3 against 4.0 -> errors 1, 2, 0, 1, 1
        self.assertAlmostEqual(res["mae"], 1.0)
        self.assertAlmostEqual(res["rmse"], math.sqrt(7 / 5))

    def test_model_without_recommend_gives_clear_error(self):
        with self.assertRaises(ValueError):
            evaluate_model(FilterOnlyModel(), self.train, self.eval)

    def test_model_is_fitted_on_train_data(self):
        model = FixedModel(["A"])
        evaluate_model(model, self.train, self.eval, ks=(5,))
        self.assertIs(model.train_data, self.train)


class SupportsTests(unittest.TestCase):
    def test_supports_only_overridden_methods(self):
        plain = FixedModel(["A"])
        rating = FixedRatingModel(["A"], 4.0)
        filters = FilterOnlyModel()
        self.assertTrue(plain.supports("recommend"))
        self.assertFalse(plain.supports("predict"))
        self.assertTrue(rating.supports("predict"))
        self.assertFalse(rating.supports("similar_items"))
        self.assertFalse(filters.supports("recommend"))
        self.assertTrue(filters.supports("recommend_by_filters"))


class ReadTableTests(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame(
            {"user_id": [1, 2], "item_id": [3, 4], "rating": [5, 4], "time": [10, 20]}
        )

    def test_reads_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "r.csv")
            self.df.to_csv(path, index=False)
            pd.testing.assert_frame_equal(read_table(path), self.df)

    def test_reads_parquet(self):
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            self.skipTest("pyarrow is not installed (pip install pyarrow)")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "r.parquet")
            self.df.to_parquet(path, index=False)
            pd.testing.assert_frame_equal(read_table(path), self.df)


if __name__ == "__main__":
    unittest.main()
