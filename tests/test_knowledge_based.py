import unittest

import pandas as pd

from recommender.base import Recommendation
from recommender.knowledge_based import KnowledgeBasedRecommender


class KnowledgeBasedRecommenderTests(unittest.TestCase):
    def setUp(self):
        self.items = pd.DataFrame(
            {
                "item_id": [1, 2, 3, 4, 5, 6],
                "category": [
                    "Grocery & Gourmet Food > Snacks > Chips",
                    "Grocery & Gourmet Food > Snacks > Crackers",
                    "Grocery & Gourmet Food > Snack Bars",
                    "Grocery & Gourmet Food > Snacks > Nuts",
                    None,
                    "",
                ],
                "brand": ["Acme", "Acme", "Acme Foods", "Other", None, ""],
                "price": [5.0, 8.0, 3.0, None, 10.0, 20.0],
            }
        )
        self.ratings = pd.DataFrame(
            [(1, 5)] + [(2, 5)] * 70 + [(2, 4)] * 30
            + [(3, 4)] * 10 + [(4, 3)] * 5 + [(5, 4)],
            columns=["item_id", "rating"],
        )
        self.model = KnowledgeBasedRecommender()
        self.model.fit(self.ratings, items=self.items)

    def ids(self, **filters):
        return [rec.item_id for rec in self.model.recommend_by_filters(filters)]

    def test_category_matches_a_whole_level_or_full_path(self):
        self.assertEqual(set(self.ids(category="  SNACKS  ")), {1, 2, 4})
        self.assertEqual(self.ids(category="Chips"), [1])
        self.assertEqual(
            self.ids(category="Grocery & Gourmet Food > Snacks > Chips"), [1]
        )
        self.assertEqual(self.ids(category="Snack"), [])
        self.assertEqual(self.ids(category=" "), [])

    def test_brand_is_an_exact_normalized_match(self):
        self.assertEqual(set(self.ids(brand="  ACME ")), {1, 2})
        self.assertEqual(self.ids(brand=" "), [])

    def test_price_bounds_are_inclusive_and_exclude_missing_prices(self):
        self.assertEqual(set(self.ids(max_price=10)), {1, 2, 3, 5})
        self.assertEqual(set(self.ids(min_price=5, max_price=8)), {1, 2})

    def test_combined_filters_return_smoothed_scores_best_first(self):
        filters = {"category": "Snacks", "brand": "Acme", "max_price": 8}
        results = self.model.recommend_by_filters(filters, n=2)
        self.assertEqual([rec.item_id for rec in results], [2, 1])
        self.assertIsInstance(results[0], Recommendation)
        self.assertEqual(results[0].reason, "Matches your choices")
        expected_score = (470 + 10 * self.ratings["rating"].mean()) / 110
        self.assertAlmostEqual(results[0].score, expected_score)
        self.assertEqual(self.model.recommend_by_filters(filters, n=1), results[:1])

    def test_fit_accepts_legacy_mapping_and_ratings_only(self):
        self.model.fit({"ratings": self.ratings, "items": self.items})
        self.assertEqual(set(self.ids(category="Snacks")), {1, 2, 4})
        self.model.fit(self.ratings)
        self.assertEqual(len(self.model.recommend_by_filters({}, n=2)), 2)
        self.assertEqual(self.ids(category="Snacks"), [])
        self.assertEqual(self.ids(max_price=10), [])


if __name__ == "__main__":
    unittest.main()
