import unittest

from data.generate_demographics import (
    AGE_GROUPS,
    CITIES,
    COLUMNS,
    GENDERS,
    make_demographics,
)


class DemographicsTests(unittest.TestCase):
    def test_one_row_per_user_with_spec_columns(self):
        df = make_demographics([1, 2, 3, 3, 2])
        self.assertEqual(list(df.columns), COLUMNS)
        self.assertEqual(df["user_id"].tolist(), [1, 2, 3])

    def test_all_rows_are_synthetic(self):
        df = make_demographics(range(1, 200))
        self.assertTrue(df["is_synthetic"].all())

    def test_values_come_from_the_allowed_lists(self):
        df = make_demographics(range(1, 500))
        self.assertTrue(df["age_group"].isin(AGE_GROUPS).all())
        self.assertTrue(df["gender"].isin(GENDERS).all())
        self.assertTrue(df["city"].isin(CITIES).all())
        self.assertFalse(df.isna().any().any())

    def test_same_seed_gives_same_result(self):
        a = make_demographics(range(1, 300), seed=42)
        b = make_demographics(range(1, 300), seed=42)
        self.assertTrue(a.equals(b))

    def test_different_seed_changes_result(self):
        a = make_demographics(range(1, 300), seed=1)
        b = make_demographics(range(1, 300), seed=2)
        self.assertFalse(a.equals(b))

    def test_row_does_not_depend_on_user_order(self):
        forward = make_demographics([10, 20, 30]).set_index("user_id")
        backward = make_demographics([30, 20, 10]).set_index("user_id")
        self.assertTrue(forward.sort_index().equals(backward.sort_index()))


if __name__ == "__main__":
    unittest.main()
