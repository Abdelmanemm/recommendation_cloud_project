import unittest

import numpy as np
import pandas as pd

from recommender.base import Recommendation
from recommender.collaborative_filtering import (
    CollaborativeFiltering10,
    CollaborativeFiltering20,
    CollaborativeFiltering50,
    CollaborativeFilteringRecommender,
)


def make_ratings():
    # Two groups of items. Group A = items 1, 2, 3 (liked by users 1, 2, 3).
    # Group B = items 4, 5, 6 (liked by users 4, 5, 6). Item 7 is rated by nobody.
    rows = [
        (1, 1, 5), (1, 2, 5),
        (2, 1, 5), (2, 2, 4), (2, 3, 5),
        (3, 2, 5), (3, 3, 4),
        (4, 4, 5), (4, 5, 5),
        (5, 4, 4), (5, 5, 5), (5, 6, 5),
        (6, 5, 4), (6, 6, 5),
        (7, 1, 5),                      # likes item 1 only
        (8, 4, 2),                      # liked nothing (one low rating)
    ]
    return pd.DataFrame(
        [{"user_id": u, "item_id": i, "rating": r, "time": 1_000 + k} for k, (u, i, r) in enumerate(rows)]
    )


class CollaborativeFilteringTests(unittest.TestCase):
    def setUp(self):
        self.model = CollaborativeFilteringRecommender()
        self.model.fit(make_ratings())

    def test_follows_the_interface(self):
        self.assertTrue(self.model.supports("recommend"))
        self.assertTrue(self.model.supports("predict"))
        self.assertTrue(self.model.supports("similar_items"))
        self.assertFalse(self.model.supports("recommend_by_filters"))

    def test_neighbours_come_from_the_same_group(self):
        recs = self.model.similar_items(1, n=10)
        self.assertEqual({r.item_id for r in recs}, {2, 3})
        self.assertTrue(all(isinstance(r, Recommendation) for r in recs))
        recs = self.model.similar_items(5, n=10)
        self.assertEqual({r.item_id for r in recs}, {4, 6})

    def test_similar_items_never_contain_the_item_itself(self):
        for item_id in range(1, 7):
            ids = [r.item_id for r in self.model.similar_items(item_id, n=10)]
            self.assertNotIn(item_id, ids)

    def test_results_are_sorted_unique_and_not_longer_than_n(self):
        recs = self.model.similar_items(2, n=1)
        self.assertLessEqual(len(recs), 1)
        recs = self.model.recommend(7, n=5)
        scores = [r.score for r in recs]
        self.assertEqual(scores, sorted(scores, reverse=True))
        ids = [r.item_id for r in recs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual(len(ids), 5)

    def test_recommend_follows_the_users_taste(self):
        recs = self.model.recommend(7, n=5)  # liked item 1
        self.assertEqual({r.item_id for r in recs}, {2, 3})
        self.assertTrue(all(r.score > 0 for r in recs))

    def test_exclude_seen(self):
        # user 1 rated items 1 and 2; each one is a neighbour of the other
        seen = {1, 2}
        self.assertTrue(seen.isdisjoint(r.item_id for r in self.model.recommend(1, n=8)))
        with_seen = {r.item_id for r in self.model.recommend(1, n=8, exclude_seen=False)}
        self.assertTrue(seen & with_seen)

    def test_user_with_no_liked_item_still_gets_results(self):
        # falls back to the user's highest-rated item (item 4, 2 stars)
        recs = self.model.recommend(8, n=5)
        self.assertEqual({r.item_id for r in recs}, {5, 6})

    def test_unknown_user_or_item_gives_empty_list(self):
        self.assertEqual(self.model.recommend(999), [])
        self.assertEqual(self.model.similar_items(999), [])

    def test_n_zero_or_negative_gives_empty_list(self):
        self.assertEqual(self.model.recommend(7, n=0), [])
        self.assertEqual(self.model.similar_items(1, n=-1), [])

    def test_reasons_are_short(self):
        recs = self.model.recommend(7, n=5) + self.model.similar_items(1, n=5)
        self.assertTrue(recs)
        self.assertTrue(all(0 < len(r.reason) < 80 for r in recs))

    def test_predict_uses_the_neighbours_ratings(self):
        # without smoothing: user 7 rated item 1 with 5 (item 1 average is 5),
        # item 3 average is 4.5, so the deviation is 0
        model = CollaborativeFilteringRecommender(mean_shrinkage=0)
        model.fit(make_ratings())
        self.assertAlmostEqual(model.predict(7, 3), 4.5, places=5)
        # user 1 rated items 1 and 2 with 5, both above their averages or equal
        prediction = self.model.predict(1, 3)
        self.assertGreaterEqual(prediction, 1.0)
        self.assertLessEqual(prediction, 5.0)

    def test_predict_is_always_a_valid_rating(self):
        for user_id in list(range(1, 9)) + [999]:
            for item_id in list(range(1, 8)) + [999]:
                value = self.model.predict(user_id, item_id)
                self.assertTrue(1.0 <= value <= 5.0, (user_id, item_id, value))

    def test_predict_fall_backs(self):
        model = CollaborativeFilteringRecommender(mean_shrinkage=0)
        model.fit(make_ratings())
        mean_item_4 = np.mean([5, 4, 2])
        self.assertAlmostEqual(model.predict(999, 4), mean_item_4, places=5)  # unknown user
        self.assertAlmostEqual(model.predict(7, 4), mean_item_4, places=5)    # no rated neighbour
        self.assertAlmostEqual(model.predict(999, 999), model.global_mean, places=5)
        self.assertAlmostEqual(model.predict(7, 999), 5.0, places=5)          # user 7's average

    def test_item_averages_are_pulled_towards_the_global_average(self):
        # item 6 has two ratings (5, 5). With smoothing its average moves towards the global average.
        raw = CollaborativeFilteringRecommender(mean_shrinkage=0)
        raw.fit(make_ratings())
        smooth = CollaborativeFilteringRecommender(mean_shrinkage=5)
        smooth.fit(make_ratings())
        self.assertAlmostEqual(raw.predict(999, 6), 5.0, places=5)
        expected = (2 * 5.0 + 5 * smooth.global_mean) / (2 + 5)
        self.assertAlmostEqual(smooth.predict(999, 6), expected, places=5)
        self.assertLess(smooth.predict(999, 6), raw.predict(999, 6))

    def test_item_without_ratings_cannot_be_recommended(self):
        # item 7 does not appear in the training ratings (the cold-start problem)
        ids = {r.item_id for u in range(1, 9) for r in self.model.recommend(u, n=10)}
        self.assertNotIn(7, ids)
        self.assertEqual(self.model.similar_items(7), [])

    def test_fewer_neighbours_gives_a_shorter_list(self):
        self.model.n_neighbors = 1
        self.assertEqual(len(self.model.similar_items(1, n=10)), 1)
        self.model.n_neighbors = 50
        self.assertEqual(len(self.model.similar_items(1, n=10)), 2)

    def test_neighbour_count_classes(self):
        self.assertEqual(CollaborativeFiltering10().n_neighbors, 10)
        self.assertEqual(CollaborativeFiltering20().n_neighbors, 20)
        self.assertEqual(CollaborativeFiltering50().n_neighbors, 50)

    def test_adjusted_cosine_works(self):
        model = CollaborativeFilteringRecommender(similarity="adjusted_cosine")
        model.fit(make_ratings())
        self.assertIn(3, [r.item_id for r in model.similar_items(1, n=5)])
        self.assertTrue(1.0 <= model.predict(2, 3) <= 5.0)

    def test_bad_similarity_name_is_rejected(self):
        with self.assertRaises(ValueError):
            CollaborativeFilteringRecommender(similarity="pearson")

    def test_results_are_deterministic(self):
        other = CollaborativeFilteringRecommender()
        other.fit(make_ratings())
        self.assertEqual(self.model.recommend(7, n=5), other.recommend(7, n=5))
        self.assertEqual(self.model.similar_items(5, n=5), other.similar_items(5, n=5))
        self.assertEqual(self.model.predict(1, 3), other.predict(1, 3))

    def test_accepts_a_mapping_with_ratings(self):
        model = CollaborativeFilteringRecommender()
        model.fit({"ratings": make_ratings(), "items": None})
        self.assertEqual(model.recommend(7, n=3), self.model.recommend(7, n=3))

    def test_duplicate_ratings_do_not_break_fit(self):
        doubled = pd.concat([make_ratings(), make_ratings().head(3)], ignore_index=True)
        model = CollaborativeFilteringRecommender()
        model.fit(doubled)
        self.assertEqual(model.recommend(7, n=3), self.model.recommend(7, n=3))


if __name__ == "__main__":
    unittest.main()
