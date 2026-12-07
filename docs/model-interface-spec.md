# Model Interface and Data Tables Spec (NBD-35)

**Status:** Draft for team review
**Applies to:** all five models (M1–M5), the hybrid (H1), the cold-start layer (H2), the evaluation tool (E1) and the web app.

All models follow the same rules so the app and the evaluation tool can use any of them without special cases.

## 1. Model interface

Every model is a Python class with these methods.

```python
class Recommender:
    def fit(self, train_data) -> None:
        """Learn from the train data. Called once before any recommendation."""

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        """Return the top n items for the user, best first.
        If exclude_seen is True, never return items the user already rated."""
```

Models that predict a star rating also provide:

```python
    def predict(self, user_id, item_id) -> float:
        """Predicted rating from 1.0 to 5.0."""
```

Models that cannot predict ratings (for example popularity or knowledge-based) skip `predict`. E1 skips RMSE and MAE for them.

### What `recommend` returns

A list of `Recommendation` objects, best first:

| Field | Type | Meaning |
|---|---|---|
| `item_id` | int | The recommended item |
| `score` | float | Higher means better. Only compared within one model |
| `reason` | str | Short plain-language reason (see section 3) |

### Rules

1. `fit` receives the **ratings** table (and may also receive **users** and **items**). Models never read the validation or test files.
2. `recommend` must not crash for an unknown user. Return an empty list and let the hybrid (H2) handle cold start.
3. Results contain no duplicate items and never more than `n` items.
4. Results are deterministic for the same data (set a random seed).

## 2. Data tables

Three tables, stored as CSV files.

**users**

| Column | Type | Notes |
|---|---|---|
| `user_id` | int | Unique |
| `age_group` | str | For example `18-24`, `25-34` |
| `gender` | str | |
| `city` | str | |

**items**

| Column | Type | Notes |
|---|---|---|
| `item_id` | int | Unique |
| `title` | str | |
| `category` | str | |
| `price` | float | |
| `brand` | str | |
| `description` | str | Used by content-based model |

**ratings**

| Column | Type | Notes |
|---|---|---|
| `user_id` | int | Refers to users |
| `item_id` | int | Refers to items |
| `rating` | int | 1 to 5 |
| `time` | timestamp | When the rating was made |

One row per user and item pair. Train, validation and test files use the same columns.

## 3. Reasons

Every recommendation carries a short reason the app can show to the user. Keep it under 80 characters and use the same style across models. Examples:

* "Popular with people like you"
* "Similar to items you rated highly"
* "Picked for you based on your taste"
* "Matches your budget and category"
* "Trending right now"

The hybrid keeps the reason of the model that contributed most to the final score.

## 4. Done when

* This spec is merged into the `docs` folder.
* Each model owner has read it and agreed (reply or approve in the pull request).
* Changes after that go through a pull request and are announced to all owners.
