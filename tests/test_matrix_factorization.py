"""Tests for recommender/matrix_factorization.py (NBD-50).

Run with:  python -m unittest discover tests
"""

import unittest

import numpy as np
import pandas as pd

from recommender.matrix_factorization import ImplicitALS, M5, MatrixFactorization


def make_data(n_users=120, n_items=60, seed=1):
    """Two taste groups: users 0-59 like even items, users 60-119 like odd items."""
    rng = np.random.default_rng(seed)
    rows = []
    for u in range(n_users):
        likes_even = u < n_users // 2
        items = rng.choice(n_items, size=25, replace=False)
        for i in items:
            match = (i % 2 == 0) == likes_even
            rating = int(np.clip(round(rng.normal(4.6 if match else 1.8, 0.4)), 1, 5))
            rows.append((u, int(i), rating, 0))
    df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
    # hold out the last 5 ratings of each user for checking
    test = df.groupby("user_id").tail(5)
    train = df.drop(test.index)
    return train.reset_index(drop=True), test.reset_index(drop=True)


def make_interaction_data(n_users=120, n_items=60, seed=2):
    """Taste shows in WHICH items users interact with (ratings are all alike).

    Users 0-59 mostly interact with even items, users 60-119 mostly with odd items.
    """
    rng = np.random.default_rng(seed)
    even, odd = np.arange(0, n_items, 2), np.arange(1, n_items, 2)
    rows = []
    for uid in range(n_users):
        own, other = (even, odd) if uid < n_users // 2 else (odd, even)
        items = list(rng.choice(own, size=18, replace=False)) + list(
            rng.choice(other, size=2, replace=False))
        for i in items:
            rows.append((uid, int(i), int(rng.integers(3, 6)), 0))
    df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
    test = df.groupby("user_id").tail(4)
    return df.drop(test.index).reset_index(drop=True), test.reset_index(drop=True)


class MatrixFactorizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.test = make_data()
        cls.model = MatrixFactorization(n_factors=5, reg=0.1, n_iterations=8, seed=0)
        cls.model.fit(cls.train)

    def test_beats_the_global_average(self):
        actual = self.test["rating"].to_numpy(dtype=float)
        predicted = np.array(
            [self.model.predict(u, i) for u, i in zip(self.test["user_id"], self.test["item_id"])]
        )
        model_rmse = np.sqrt(np.mean((actual - predicted) ** 2))
        baseline_rmse = np.sqrt(np.mean((actual - self.train["rating"].mean()) ** 2))
        self.assertLess(model_rmse, 0.6 * baseline_rmse)

    def test_predictions_stay_between_1_and_5(self):
        values = [self.model.predict(u, i) for u in range(0, 120, 7) for i in range(60)]
        self.assertTrue(all(1.0 <= v <= 5.0 for v in values))

    def test_unknown_user_or_item_gets_global_average(self):
        mean = self.train["rating"].mean()
        self.assertAlmostEqual(self.model.predict(9999, 0), mean)
        self.assertAlmostEqual(self.model.predict(0, 9999), mean)

    def test_recommend_follows_the_interface_rules(self):
        recs = self.model.recommend(0, n=10)
        ids = [r.item_id for r in recs]
        self.assertEqual(len(ids), 10)
        self.assertEqual(len(set(ids)), 10)  # no duplicates
        seen = set(self.train[self.train.user_id == 0].item_id)
        self.assertFalse(seen & set(ids))  # no items from the training data
        scores = [r.score for r in recs]
        self.assertEqual(scores, sorted(scores, reverse=True))  # best first
        self.assertTrue(all(r.reason for r in recs))

    def test_exclude_seen_false_can_return_seen_items(self):
        seen = set(self.train[self.train.user_id == 0].item_id)
        ids = {r.item_id for r in self.model.recommend(0, n=60, exclude_seen=False)}
        self.assertTrue(seen & ids)

    def test_unknown_user_gets_empty_list(self):
        self.assertEqual(self.model.recommend(9999), [])

    def test_recommends_the_liked_group(self):
        # user 0 is in the even-items group
        top = [r.item_id for r in self.model.recommend(0, n=5)]
        self.assertGreaterEqual(sum(i % 2 == 0 for i in top), 4)
        # user 100 is in the odd-items group
        top = [r.item_id for r in self.model.recommend(100, n=5)]
        self.assertGreaterEqual(sum(i % 2 == 1 for i in top), 4)

    def test_same_seed_gives_same_results(self):
        other = MatrixFactorization(n_factors=5, reg=0.1, n_iterations=8, seed=0)
        other.fit(self.train)
        a = [(r.item_id, round(r.score, 9)) for r in self.model.recommend(3, n=10)]
        b = [(r.item_id, round(r.score, 9)) for r in other.recommend(3, n=10)]
        self.assertEqual(a, b)

    def test_new_user_with_five_ratings_gets_recommendations(self):
        # a brand-new user who likes even items, 5 ratings, no retraining
        ratings = [(0, 5), (2, 5), (4, 5), (1, 1), (3, 2)]
        recs = self.model.recommend_for_new_user(ratings, n=5)
        ids = [r.item_id for r in recs]
        self.assertEqual(len(ids), 5)
        self.assertFalse({0, 1, 2, 3, 4} & set(ids))  # rated items left out
        self.assertGreaterEqual(sum(i % 2 == 0 for i in ids), 4)

    def test_new_user_with_only_unknown_items_gets_empty_list(self):
        self.assertEqual(self.model.recommend_for_new_user([(9999, 5)]), [])

    def test_item_with_one_rating_gets_a_small_bias(self):
        # 100 users rate items 0-4 with 3 or 4 stars. Item 99 gets one 5-star rating.
        rng = np.random.default_rng(5)
        rows = [(uid, i, int(rng.integers(3, 5)), 0) for uid in range(100) for i in range(5)]
        rows.append((0, 99, 5, 0))
        df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
        careful = MatrixFactorization(n_factors=3, n_iterations=6, bias_reg=10.0)
        careful.fit(df)
        naive = MatrixFactorization(n_factors=3, n_iterations=6, bias_reg=0.05)
        naive.fit(df)
        idx = careful._item_index[99]
        self.assertLess(abs(careful.item_bias[idx]), 0.3)
        self.assertGreater(abs(naive.item_bias[naive._item_index[99]]), 0.8)

    def test_rarely_rated_items_are_not_recommended(self):
        rng = np.random.default_rng(6)
        rows = [(uid, i, int(rng.integers(3, 5)), 0) for uid in range(50) for i in range(8)]
        rows += [(0, 99, 5, 0)]  # item 99 has one rating
        df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
        model = MatrixFactorization(n_factors=3, n_iterations=4, min_item_ratings=5)
        model.fit(df)
        recs = model.recommend(5, n=20)  # user 5 has not rated item 99
        self.assertNotIn(99, [r.item_id for r in recs])
        model.min_item_ratings = 1
        self.assertIn(99, [r.item_id for r in model.recommend(5, n=20)])

    def test_supports(self):
        self.assertTrue(self.model.supports("recommend"))
        self.assertTrue(self.model.supports("predict"))
        self.assertFalse(self.model.supports("recommend_by_filters"))

    def test_works_with_evaluation_tool(self):
        from recommender.base import Recommendation, Recommender
        from recommender.evaluation import evaluate_model

        class RandomModel(Recommender):
            """Recommends unseen items in random order. The thing to beat."""

            def fit(self, train_data):
                self.items = sorted(train_data["item_id"].unique())
                self.seen = train_data.groupby("user_id")["item_id"].apply(set).to_dict()
                self.rng = np.random.default_rng(0)

            def recommend(self, user_id, n=10, exclude_seen=True):
                pool = [i for i in self.items if i not in self.seen.get(user_id, set())]
                picks = self.rng.permutation(pool)[:n]
                return [Recommendation(int(i), 0.0, "random") for i in picks]

        mf = evaluate_model(
            MatrixFactorization(n_factors=5, reg=0.1, n_iterations=5),
            self.train, self.test, ks=(5,),
        )
        random = evaluate_model(RandomModel(), self.train, self.test, ks=(5,))
        self.assertIn("rmse", mf)
        self.assertNotIn("rmse", random)
        self.assertGreater(mf["ndcg@5"], 2 * random["ndcg@5"])


class ImplicitALSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.test = make_interaction_data()
        cls.model = ImplicitALS(n_factors=5, reg=0.1, alpha=10.0, n_iterations=8,
                                seed=0, min_item_ratings=0)
        cls.model.fit(cls.train)

    def test_recommend_follows_the_interface_rules(self):
        recs = self.model.recommend(0, n=10)
        ids = [r.item_id for r in recs]
        self.assertEqual(len(ids), 10)
        self.assertEqual(len(set(ids)), 10)
        seen = set(self.train[self.train.user_id == 0].item_id)
        self.assertFalse(seen & set(ids))
        scores = [r.score for r in recs]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(r.reason for r in recs))

    def test_unknown_user_gets_empty_list(self):
        self.assertEqual(self.model.recommend(9999), [])

    def test_recommends_the_group_the_user_interacts_with(self):
        # users interact mostly with the items of their own group
        top = [r.item_id for r in self.model.recommend(0, n=5)]
        self.assertGreaterEqual(sum(i % 2 == 0 for i in top), 4)
        top = [r.item_id for r in self.model.recommend(100, n=5)]
        self.assertGreaterEqual(sum(i % 2 == 1 for i in top), 4)

    def test_same_seed_gives_same_results(self):
        other = ImplicitALS(n_factors=5, reg=0.1, alpha=10.0, n_iterations=8,
                            seed=0, min_item_ratings=0)
        other.fit(self.train)
        a = [(r.item_id, round(r.score, 9)) for r in self.model.recommend(3, n=10)]
        b = [(r.item_id, round(r.score, 9)) for r in other.recommend(3, n=10)]
        self.assertEqual(a, b)

    def test_new_user_fold_in(self):
        recs = self.model.recommend_for_new_user([(0, 5), (2, 5), (4, 5)], n=5)
        ids = [r.item_id for r in recs]
        self.assertEqual(len(ids), 5)
        self.assertFalse({0, 2, 4} & set(ids))
        self.assertGreaterEqual(sum(i % 2 == 0 for i in ids), 4)
        self.assertEqual(self.model.recommend_for_new_user([(9999, 5)]), [])


class M5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.test = make_interaction_data()
        cls.model = M5(n_factors=5, explicit_factors=5, n_iterations=6, min_item_ratings=0)
        cls.model.fit(cls.train)

    def test_supports_both_jobs(self):
        self.assertTrue(self.model.supports("recommend"))
        self.assertTrue(self.model.supports("predict"))
        self.assertFalse(self.model.supports("recommend_by_filters"))

    def test_predict_comes_from_the_rating_model(self):
        value = self.model.predict(0, 0)
        self.assertEqual(value, self.model.explicit.predict(0, 0))
        self.assertTrue(1.0 <= value <= 5.0)
        mean = self.train["rating"].mean()
        self.assertAlmostEqual(self.model.predict(9999, 0), mean)

    def test_recommend_comes_from_the_ranking_model(self):
        a = [r.item_id for r in self.model.recommend(0, n=10)]
        b = [r.item_id for r in self.model.implicit.recommend(0, n=10)]
        self.assertEqual(a, b)

    def test_min_item_ratings_can_be_changed_after_fit(self):
        self.model.min_item_ratings = 10 ** 6
        self.assertEqual(self.model.recommend(0, n=10), [])
        self.model.min_item_ratings = 0
        self.assertEqual(len(self.model.recommend(0, n=10)), 10)

    def test_works_with_evaluation_tool(self):
        from recommender.evaluation import evaluate_model

        res = evaluate_model(
            M5(n_factors=5, explicit_factors=5, n_iterations=4, min_item_ratings=0),
            self.train, self.test, ks=(5,),
        )
        self.assertIn("rmse", res)
        self.assertGreater(res["users_evaluated"], 0)


if __name__ == "__main__":
    unittest.main()
