"""Tests for recommender/final_evaluation.py (NBD-59).

Run with:  python -m unittest discover tests
"""

import unittest

import numpy as np
import pandas as pd

from recommender.base import Recommendation, Recommender
from recommender.final_evaluation import AlreadyFitted, format_table, run


class Counting(Recommender):
    def __init__(self):
        self.fits = 0

    def fit(self, train_data):
        self.fits += 1

    def recommend(self, user_id, n=10, exclude_seen=True):
        return [Recommendation(5, 1.0, "x")]

    def predict(self, user_id, item_id):
        return 4.0


def tables():
    rng = np.random.default_rng(0)
    rows = [(u, int(i), int(rng.integers(3, 6)), t)
            for u in range(40) for t, i in enumerate(rng.choice(30, 10, replace=False))]
    df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
    test = df.groupby("user_id").tail(2)
    rest = df.drop(test.index)
    val = rest.groupby("user_id").tail(2)
    return rest.drop(val.index), val, test


class FinalEvaluationTests(unittest.TestCase):
    def test_already_fitted_does_not_refit_and_delegates(self):
        model = Counting()
        wrapper = AlreadyFitted(model)
        wrapper.fit(pd.DataFrame())
        self.assertEqual(model.fits, 0)
        self.assertTrue(wrapper.supports("predict"))
        self.assertFalse(wrapper.supports("recommend_by_filters"))
        self.assertEqual(wrapper.predict(1, 1), 4.0)

    def test_run_fits_on_train_plus_validation_and_scores_on_test(self):
        train, val, test = tables()
        results = run(train, val, test, only=["popular", "global_average"])
        labels = [label for label, _ in results]
        self.assertEqual(labels, ["Popularity", "Global average rating"])
        res = dict(results)
        self.assertGreater(res["Popularity"]["users_evaluated"], 0)
        self.assertNotIn("rmse", res["Popularity"])
        self.assertIn("rmse", res["Global average rating"])

    def test_items_seen_in_train_and_validation_are_never_recommended(self):
        from recommender.baselines import PopularityBaseline

        train, val, test = tables()
        trainval = pd.concat([train, val], ignore_index=True)
        model = PopularityBaseline()
        model.fit(trainval)
        user = int(test["user_id"].iloc[0])
        seen = set(trainval[trainval.user_id == user].item_id)
        recs = {r.item_id for r in model.recommend(user, n=30)}
        self.assertFalse(seen & recs)

    def test_m4_uses_the_neighbour_count_chosen_on_validation(self):
        from recommender.final_evaluation import build_and_fit

        train, val, _ = tables()
        model = build_and_fit("collaborative", {"ratings": pd.concat([train, val])})
        self.assertEqual(model.n_neighbors, 50)

    def test_table_has_every_row_and_the_m2_note(self):
        text = format_table([("Popularity", {"precision@5": 0.1, "recall@5": 0.2, "ndcg@5": 0.3,
                                             "precision@10": 0.1, "recall@10": 0.2,
                                             "ndcg@10": 0.3})])
        self.assertIn("| Popularity | 0.1000 | 0.2000 | 0.3000 | 0.1000 | 0.2000 | 0.3000 | - | - |", text)
        self.assertIn("M2 knowledge-based", text)


if __name__ == "__main__":
    unittest.main()
