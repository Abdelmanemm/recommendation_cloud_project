import unittest

import numpy as np
import pandas as pd

from recommender.base import Recommendation
from recommender.content_based import ContentBasedRecommender, build_item_text, clean_text


def make_items():
    return pd.DataFrame(
        {
            "item_id": [1, 2, 3, 4, 5, 6, 7, 8],
            "title": [
                "Salted Potato Chips 10 oz",
                "Salted Potato Chips Family Size",
                "BBQ Potato Chips!",
                "Green Tea Bags 40 count",
                "Organic Green Tea Leaves",
                "Jasmine Green Tea",
                "Ground Coffee Dark Roast",
                "Ground Coffee Medium Roast",
            ],
            "category": [
                "Grocery > Snacks > Chips",
                "Grocery > Snacks > Chips",
                "Grocery > Snacks > Chips",
                "Grocery > Tea",
                "Grocery > Tea",
                "Grocery > Tea",
                "Grocery > Coffee",
                "Grocery > Coffee",
            ],
            "brand": ["Acme", "Acme", "Crunch", "Leaf", "Leaf", None, "Bean", "Bean"],
            "price": [3.0, 5.0, 4.0, 6.0, None, 7.0, 9.0, 9.5],
            "description": [
                "Crispy potato chips with sea salt.",
                None,
                "Smoky barbecue flavour chips.",
                "Soft green tea in paper bags.",
                "",
                "Floral jasmine green tea.",
                "Bold dark roast ground coffee.",
                "Smooth medium roast ground coffee.",
            ],
        }
    )


def make_ratings():
    # Item 3 and item 6 are never rated: they are "new" items with text only.
    rows = [
        (1, 1, 5), (1, 2, 4),          # user 1 likes chips
        (2, 4, 5), (2, 5, 5),          # user 2 likes tea
        (3, 4, 2), (3, 5, 3),          # user 3 liked nothing (rated two tea items low)
        (4, 1, 5), (4, 7, 4),          # user 4 likes chips and coffee
    ]
    return pd.DataFrame(
        [{"user_id": u, "item_id": i, "rating": r, "time": 1_000 + k} for k, (u, i, r) in enumerate(rows)]
    )


class CleanTextTests(unittest.TestCase):
    def test_lowercase_and_symbols_removed(self):
        self.assertEqual(clean_text("BBQ Potato Chips!!  (10-oz)"), "bbq potato chips 10 oz")

    def test_empty_values_become_empty_text(self):
        for value in (None, np.nan, pd.NA, "", "   ", "!!!"):
            self.assertEqual(clean_text(value), "")

    def test_item_text_survives_missing_fields(self):
        text = build_item_text(make_items())
        self.assertEqual(len(text), 8)
        self.assertIn("potato", text.iloc[1])


class ContentBasedRecommenderTests(unittest.TestCase):
    def setUp(self):
        self.model = ContentBasedRecommender()
        self.model.fit(make_ratings(), items=make_items())

    def test_follows_the_interface(self):
        self.assertTrue(self.model.supports("recommend"))
        self.assertTrue(self.model.supports("similar_items"))
        self.assertFalse(self.model.supports("predict"))
        self.assertFalse(self.model.supports("recommend_by_filters"))

    def test_similar_items_are_from_the_same_group(self):
        recs = self.model.similar_items(1, n=2)
        self.assertEqual({r.item_id for r in recs}, {2, 3})
        self.assertTrue(all(isinstance(r, Recommendation) for r in recs))

    def test_similar_items_never_contain_the_item_itself(self):
        for item_id in range(1, 9):
            ids = [r.item_id for r in self.model.similar_items(item_id, n=10)]
            self.assertNotIn(item_id, ids)

    def test_results_are_sorted_unique_and_not_longer_than_n(self):
        recs = self.model.similar_items(4, n=3)
        self.assertLessEqual(len(recs), 3)
        scores = [r.score for r in recs]
        self.assertEqual(scores, sorted(scores, reverse=True))
        ids = [r.item_id for r in recs]
        self.assertEqual(len(ids), len(set(ids)))

    def test_new_items_without_ratings_can_be_recommended(self):
        # item 3 (chips) and item 6 (tea) have no ratings at all
        self.assertIn(3, [r.item_id for r in self.model.similar_items(1, n=5)])
        self.assertIn(6, [r.item_id for r in self.model.recommend(2, n=5)])

    def test_recommend_matches_the_users_taste(self):
        self.assertEqual(self.model.recommend(1, n=1)[0].item_id, 3)   # chips fan, saw 1 and 2
        self.assertEqual(self.model.recommend(2, n=1)[0].item_id, 6)   # tea fan, saw 4 and 5

    def test_exclude_seen(self):
        seen = {1, 2}
        self.assertTrue(seen.isdisjoint(r.item_id for r in self.model.recommend(1, n=8)))
        with_seen = {r.item_id for r in self.model.recommend(1, n=8, exclude_seen=False)}
        self.assertTrue(seen & with_seen)

    def test_user_with_no_liked_item_still_gets_results(self):
        # falls back to the user's highest-rated item (tea, 3 stars)
        recs = self.model.recommend(3, n=3)
        self.assertEqual(recs[0].item_id, 6)
        self.assertTrue({4, 5}.isdisjoint(r.item_id for r in recs))

    def test_unknown_user_or_item_gives_empty_list(self):
        self.assertEqual(self.model.recommend(999), [])
        self.assertEqual(self.model.similar_items(999), [])

    def test_n_zero_or_negative_gives_empty_list(self):
        self.assertEqual(self.model.recommend(1, n=0), [])
        self.assertEqual(self.model.similar_items(1, n=-1), [])

    def test_reasons_are_short(self):
        recs = self.model.recommend(4, n=5) + self.model.similar_items(1, n=5)
        self.assertTrue(recs)
        self.assertTrue(all(0 < len(r.reason) < 80 for r in recs))

    def test_results_are_deterministic(self):
        other = ContentBasedRecommender()
        other.fit(make_ratings(), items=make_items())
        self.assertEqual(self.model.recommend(4, n=5), other.recommend(4, n=5))
        self.assertEqual(self.model.similar_items(7, n=5), other.similar_items(7, n=5))

    def test_accepts_a_mapping_with_ratings_and_items(self):
        model = ContentBasedRecommender()
        model.fit({"ratings": make_ratings(), "items": make_items()})
        self.assertEqual(model.recommend(1, n=3), self.model.recommend(1, n=3))

    def test_reads_items_from_a_file_when_not_given(self):
        import tempfile, os

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "items.parquet")
            make_items().to_parquet(path, index=False)
            model = ContentBasedRecommender(items_path=path)
            model.fit(make_ratings())
            self.assertEqual(model.recommend(1, n=3), self.model.recommend(1, n=3))


if __name__ == "__main__":
    unittest.main()
