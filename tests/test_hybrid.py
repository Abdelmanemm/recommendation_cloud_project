"""Tests for recommender/hybrid.py (NBD-54).

Run with:  python -m unittest discover tests
"""

import unittest

import pandas as pd

from recommender.base import Recommendation, Recommender
from recommender.hybrid import Hybrid, HybridRecommender, tune_weights


class ListModel(Recommender):
    """Returns a fixed ranked list of (item_id, score) for every user."""

    def __init__(self, items, reason, fit_calls=None):
        self.items, self.reason, self.fit_calls = items, reason, fit_calls

    def fit(self, train_data):
        if self.fit_calls is not None:
            self.fit_calls.append(self.reason)

    def recommend(self, user_id, n=10, exclude_seen=True):
        return [Recommendation(i, s, self.reason) for i, s in self.items][:n]


class EmptyModel(ListModel):
    def __init__(self):
        super().__init__([], "empty")


class RatingModel(ListModel):
    def predict(self, user_id, item_id):
        return 3.5


class SimilarModel(Recommender):
    """Content-based: only similar_items, no recommend()."""

    def fit(self, train_data):
        pass

    def similar_items(self, item_id, n=10):
        return [Recommendation(item_id + 100, 0.9, "Similar to items you rated highly")]


class ProductPageModel(Recommender):
    """Like the real M3: similar_items() carries the product-page reason."""

    def fit(self, train_data):
        pass

    def similar_items(self, item_id, n=10):
        return [Recommendation(item_id + 100, 0.9, "Similar to this item")]


class AskedForUser(ListModel):
    """Remembers which user id it was asked about."""

    def recommend(self, user_id, n=10, exclude_seen=True):
        self.asked = (user_id, exclude_seen)
        return super().recommend(user_id, n, exclude_seen)


class FoldInModel(ListModel):
    def recommend_for_new_user(self, ratings, n=10):
        return [Recommendation(7, 1.0, "fold-in")]


def train_table():
    # user 1: 6 ratings (many). user 2: 2 ratings (few). user 3 does not exist (cold).
    rows = [(1, i, 5, 0) for i in (1, 2, 3, 4, 5, 6)] + [(2, 1, 5, 0), (2, 2, 4, 0)]
    rows += [(9, 50, 4, 0), (9, 51, 4, 0), (9, 50 + 100, 4, 0)]  # popularity of 50, 51
    return pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.train = train_table()

    def make(self, models, **kwargs):
        h = Hybrid(models, fit_models=False, **kwargs)
        h.fit(self.train)
        return h

    def test_tier_by_number_of_ratings(self):
        h = self.make({})
        self.assertEqual(h.tier_of(1), "many")
        self.assertEqual(h.tier_of(2), "few")
        self.assertEqual(h.tier_of(12345), "cold")

    def test_weighted_mix_and_scaling(self):
        # mf likes 10 > 11 > 12; cf likes 12 > 11 > 10. Equal weights, same scale.
        mf = ListModel([(10, 5.0), (11, 4.0), (12, 3.0)], "mf reason")
        cf = ListModel([(12, 90.0), (11, 50.0), (10, 10.0)], "cf reason")
        h = self.make({"mf": mf, "collaborative": cf}, tiers={"many": {"mf": 1.0, "collaborative": 1.0}},
                      scaling="minmax")
        recs = h.recommend(1, n=3)
        self.assertEqual(sorted(r.item_id for r in recs), [10, 11, 12])
        # all three get the same total (1.0 + 0.0, 0.5 + 0.5, 0.0 + 1.0), tie -> item id
        self.assertEqual([r.item_id for r in recs], [10, 11, 12])
        self.assertAlmostEqual(recs[0].score, 1.0)

    def test_weights_change_the_winner_and_the_reason(self):
        mf = ListModel([(10, 5.0), (11, 4.0)], "mf reason")
        cf = ListModel([(11, 9.0), (10, 1.0)], "cf reason")
        h = self.make({"mf": mf, "collaborative": cf}, tiers={"many": {"mf": 3.0, "collaborative": 1.0}})
        top = h.recommend(1, n=1)[0]
        self.assertEqual(top.item_id, 10)
        self.assertEqual(top.reason, "mf reason")  # reason of the strongest approach
        h.tiers["many"] = {"mf": 1.0, "collaborative": 3.0}
        top = h.recommend(1, n=1)[0]
        self.assertEqual(top.item_id, 11)
        self.assertEqual(top.reason, "cf reason")

    def test_rank_scaling_only_looks_at_the_order(self):
        # mf has huge score gaps, cf has tiny ones. With rank scaling only positions count.
        mf = ListModel([(10, 1000.0), (11, 1.0)], "mf")
        cf = ListModel([(11, 0.002), (10, 0.001)], "collaborative")
        tiers = {"many": {"mf": 1.0, "collaborative": 1.0}}
        h = self.make({"mf": mf, "collaborative": cf}, tiers=tiers, scaling="rank")
        recs = h.recommend(1, n=2)
        # symmetric positions: equal totals, tie goes to the lower item id
        self.assertEqual([r.item_id for r in recs], [10, 11])
        self.assertAlmostEqual(recs[0].score, recs[1].score)
        with self.assertRaises(ValueError):
            Hybrid({}, scaling="other")

    def test_missing_and_empty_models_are_skipped(self):
        mf = ListModel([(10, 5.0), (11, 4.0)], "mf reason")
        h = self.make({"mf": mf, "collaborative": EmptyModel()})  # no content model at all
        recs = h.recommend(1, n=5)
        self.assertEqual([r.item_id for r in recs], [10, 11])

    def test_never_returns_seen_items_or_more_than_n(self):
        mf = ListModel([(1, 9.0), (10, 5.0), (11, 4.0), (12, 3.0)], "mf")  # 1 was rated
        h = self.make({"mf": mf})
        ids = [r.item_id for r in h.recommend(1, n=2)]
        self.assertEqual(len(ids), 2)
        self.assertNotIn(1, ids)
        self.assertEqual(len(set(ids)), len(ids))

    def test_exclude_seen_false_keeps_seen_items(self):
        mf = ListModel([(1, 9.0), (10, 5.0)], "mf")
        h = self.make({"mf": mf})
        self.assertIn(1, [r.item_id for r in h.recommend(1, n=5, exclude_seen=False)])

    def test_cold_user_gets_popular_items(self):
        h = self.make({})
        recs = h.recommend(12345, n=3)
        self.assertEqual(len(recs), 3)
        self.assertTrue(all(r.reason == "Trending right now" for r in recs))

    def test_few_tier_uses_content_from_similar_items(self):
        h = self.make({"content": SimilarModel()})
        recs = h.recommend(2, n=5)  # user 2 liked items 1 and 2
        self.assertIn(101, [r.item_id for r in recs])
        self.assertIn("Similar to items you rated highly", [r.reason for r in recs])

    def test_items_from_similar_items_carry_the_user_reason(self):
        from recommender.hybrid import REASON_USER

        self.assertEqual(REASON_USER, "Similar to items you rated highly")
        h = self.make({"content": ProductPageModel(), "mf": FoldInModel([], "x")})
        # new user path (what the home page uses)
        recs = h.recommend_for_new_user([(3, 5), (4, 5)], n=10)
        by_id = {r.item_id: r.reason for r in recs}
        self.assertEqual(by_id[103], REASON_USER)
        self.assertEqual(by_id[104], REASON_USER)
        self.assertNotIn("Similar to this item", by_id.values())
        # known user whose content model has no recommend(): same reason
        recs = h.recommend(2, n=10)  # user 2 liked items 1 and 2
        self.assertIn(101, [r.item_id for r in recs])
        self.assertNotIn("Similar to this item", [r.reason for r in recs])

    def test_new_user_gets_the_demographic_list_only_with_a_user_id(self):
        demographic = AskedForUser([(70, 3.0), (71, 2.0)], "Popular with people like you")
        h = self.make({"demographic": demographic})
        without = [r.item_id for r in h.recommend_for_new_user([], n=5)]
        self.assertNotIn(70, without)  # no user_id: M1 is not asked
        self.assertFalse(hasattr(demographic, "asked"))
        recs = h.recommend_for_new_user([], n=5, user_id=500)
        self.assertIn(70, [r.item_id for r in recs])
        self.assertEqual(demographic.asked, (500, False))
        self.assertIn("Popular with people like you", [r.reason for r in recs])
        h.new_user_weights["demographic"] = 0.0  # weight 0: the list adds nothing
        recs = h.recommend_for_new_user([], n=5, user_id=500)
        self.assertEqual([r.item_id for r in recs], [r.item_id for r in h.recommend_for_new_user([], n=5)])

    def test_new_user_path(self):
        h = self.make({"mf": FoldInModel([], "x"), "content": SimilarModel()})
        recs = h.recommend_for_new_user([(3, 5), (4, 2)], n=5)
        ids = [r.item_id for r in recs]
        self.assertIn(7, ids)  # from the fold-in
        self.assertIn(103, ids)  # similar to item 3 (liked), not to item 4 (rated 2)
        self.assertNotIn(104, ids)
        self.assertNotIn(3, ids)  # items the user rated are left out
        # no ratings at all: popular items
        recs = h.recommend_for_new_user([], n=2)
        self.assertEqual(len(recs), 2)

    def test_predict_uses_a_component_that_can_predict(self):
        h = self.make({"mf": RatingModel([], "x")})
        self.assertEqual(h.predict(1, 1), 3.5)
        with self.assertRaises(NotImplementedError):
            self.make({"mf": ListModel([], "x")}).predict(1, 1)

    def test_fit_models_flag(self):
        calls = []
        models = {"mf": ListModel([(10, 1.0)], "mf", calls)}
        Hybrid(models, fit_models=False).fit(self.train)
        self.assertEqual(calls, [])
        Hybrid(models, fit_models=True).fit(self.train)
        self.assertEqual(calls, ["mf"])

    def test_supports(self):
        h = self.make({})
        self.assertTrue(h.supports("recommend"))
        self.assertTrue(h.supports("predict"))
        self.assertFalse(h.supports("recommend_by_filters"))

    def test_tune_weights_prefers_the_model_that_is_right(self):
        # every validation user liked item 10. mf ranks 10 first, cf ranks it last.
        mf = ListModel([(10, 5.0), (11, 4.0), (12, 3.0), (13, 2.0)], "mf")
        cf = ListModel([(13, 5.0), (12, 4.0), (11, 3.0), (10, 2.0)], "collaborative")
        h = self.make({"mf": mf, "collaborative": cf}, tiers={"many": {"mf": 1.0, "collaborative": 1.0}})
        val = pd.DataFrame([(1, 10, 5, 0)], columns=["user_id", "item_id", "rating", "time"])
        rows = tune_weights(h, val, tier="many", grid=(0.0, 1.0), k=1)
        self.assertEqual(rows[0]["weights"], {"mf": 1.0, "collaborative": 0.0})
        self.assertEqual(rows[0]["ndcg@1"], 1.0)
        with self.assertRaises(ValueError):
            tune_weights(h, val, tier="cold", grid=(0.0, 1.0))

    def test_works_with_the_real_m5_and_the_evaluation_tool(self):
        import numpy as np
        from recommender.evaluation import evaluate_model
        from recommender.matrix_factorization import M5

        rng = np.random.default_rng(0)
        rows = []
        for u in range(80):
            own = np.arange(0, 40, 2) if u < 40 else np.arange(1, 40, 2)
            for i in rng.choice(own, size=12, replace=False):
                rows.append((u, int(i), int(rng.integers(3, 6)), 0))
        df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
        val = df.groupby("user_id").tail(3)
        train = df.drop(val.index).reset_index(drop=True)
        hybrid = Hybrid({"mf": M5(n_factors=4, explicit_factors=4, n_iterations=4,
                                  min_item_ratings=0)})
        res = evaluate_model(hybrid, train, val, ks=(5,))
        self.assertGreater(res["users_evaluated"], 0)
        self.assertGreater(res["ndcg@5"], 0.0)
        self.assertIn("rmse", res)


class HybridRecommenderTests(unittest.TestCase):
    """The zero-argument version that the trainer registry builds."""

    def specs(self):
        from recommender.registry import ModelSpec

        small = {"n_factors": 4, "explicit_factors": 4, "n_iterations": 3, "min_item_ratings": 0}
        return [
            ModelSpec("mf", "recommender.matrix_factorization:M5", "NBD-50", kwargs=small),
            ModelSpec("content", "recommender.not_written_yet:Nothing", "NBD-48", ("items",)),
            ModelSpec("demographic", "recommender.matrix_factorization:M5", "NBD-47",
                      ("users",), kwargs=small),
            ModelSpec("knowledge", "recommender.matrix_factorization:M5", "NBD-43", kwargs=small),
        ]

    def test_builds_only_the_components_that_exist(self):
        h = HybridRecommender(specs=self.specs())
        self.assertEqual(sorted(h.models), ["demographic", "mf"])  # content missing, knowledge unused

    def test_skips_components_whose_table_is_missing_and_trains_the_rest(self):
        import numpy as np

        rng = np.random.default_rng(0)
        rows = [(u, int(i), int(rng.integers(3, 6)), 0)
                for u in range(30) for i in rng.choice(20, 8, replace=False)]
        train = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "time"])
        h = HybridRecommender(specs=self.specs())
        h.fit(train, items=None, users=None)  # no users table: demographic is skipped
        self.assertEqual(sorted(h.models), ["mf"])
        recs = h.recommend(0, n=5)
        self.assertEqual(len(recs), 5)
        self.assertIn(h.tier_of(0), ("many", "few"))

    def test_fit_models_false_does_not_retrain(self):
        h = HybridRecommender(specs=self.specs())
        calls = []
        for model in h.models.values():
            model.fit = lambda *a, **k: calls.append(1)
        h.fit_models = False
        h.fit(train_table())
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
