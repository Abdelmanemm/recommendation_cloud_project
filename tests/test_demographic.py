import unittest

import pandas as pd

from recommender.demographic import DEMOGRAPHIC_FIELDS, DemographicRecommender


class DemographicRecommenderTests(unittest.TestCase):
    def setUp(self):
        self.users = pd.DataFrame(
            [
                (1, "18-24", "Female", "Cairo"),
                (2, "18-24", "female", "Cairo"),
                (3, "18-24", "female", "Giza"),
                (4, "25-34", "male", "Alexandria"),
                (5, " 18-24 ", " FEMALE ", "CAIRO"),
                (6, "18-24", "female", "Aswan"),
                (7, None, "", None),
            ],
            columns=["user_id", "age_group", "gender", "city"],
        )
        self.ratings = pd.DataFrame(
            [
                (1, 10, 5), (2, 10, 5), (1, 11, 4), (2, 11, 4),
                (1, 13, 5), (3, 10, 5), (3, 11, 4), (4, 20, 5),
            ],
            columns=["user_id", "item_id", "rating"],
        )
        self.model = DemographicRecommender(
            users=self.users, group_fields=DEMOGRAPHIC_FIELDS,
            min_group_users=2, min_item_ratings=2,
        )
        self.model.fit(self.ratings)

    def test_new_user_with_a_profile_gets_group_recommendations(self):
        recs = self.model.recommend(5, n=2)
        self.assertEqual([10, 11], [rec.item_id for rec in recs])
        self.assertEqual("Popular with people like you", recs[0].reason)

    def test_group_ranks_by_rating_count_then_average_then_item_id(self):
        users = pd.DataFrame({"user_id": range(1, 12), "age_group": "18-24"})
        ratings = pd.DataFrame(
            [(user_id, 10, 4) for user_id in range(1, 11)]
            + [(user_id, item_id, score) for user_id in range(1, 6)
               for item_id, score in [(11, 5), (12, 5), (13, 4)]],
            columns=["user_id", "item_id", "rating"],
        )
        model = DemographicRecommender(
            users=users,
            group_fields=("age_group",),
            min_group_users=2,
        )
        model.fit(ratings)

        recommendations = model.recommend(11, n=4)
        self.assertEqual([10, 11, 12, 13], [rec.item_id for rec in recommendations])
        self.assertTrue(
            all(rec.reason == "Popular with people like you" for rec in recommendations)
        )

    def test_small_group_falls_back_to_a_broader_group(self):
        recs = self.model.recommend(6, n=3)
        self.assertEqual([10, 11, 13], [rec.item_id for rec in recs])
        self.assertEqual("Popular overall", recs[-1].reason)

    def test_excludes_seen_products_and_removes_duplicates(self):
        recs = self.model.recommend(1, n=10)
        self.assertEqual([20], [rec.item_id for rec in recs])
        recs = self.model.recommend(1, n=4, exclude_seen=False)
        self.assertEqual([10, 11, 13, 20], [rec.item_id for rec in recs])
        self.assertEqual([1.0, 0.5, 1 / 3, 0.25], [rec.score for rec in recs])

    def test_missing_profile_fields_fall_back_and_unknown_user_is_empty(self):
        self.assertEqual("Popular overall", self.model.recommend(7, n=1)[0].reason)
        self.assertEqual([], self.model.recommend(99))
        self.assertEqual([], self.model.recommend(5, n=0))

    def test_fit_accepts_training_ratings_alone_or_with_users(self):
        model = DemographicRecommender(min_group_users=2)
        self.assertEqual(("gender",), model.group_fields)
        model.fit(self.ratings)
        self.assertTrue(model.supports("recommend"))
        self.assertFalse(model.supports("predict"))
        self.assertEqual("Popular overall", model.recommend(1, n=1)[0].reason)
        model.fit(self.ratings, users=self.users)
        self.assertTrue(model.recommend(5, n=1))


if __name__ == "__main__":
    unittest.main()
