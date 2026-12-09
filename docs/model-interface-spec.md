# Model Interface and Data Tables Spec (NBD-35)

**Status:** Updated after review on PR #5
**Applies to:** all five models (M1–M5), the hybrid (H1), the cold-start layer (H2), the evaluation tool (E1) and the web app.

All models follow the same rules so the app and the evaluation tool can use any of them without special cases. The interface exists as real code in `recommender/base.py`. Every model imports it from there and does not make its own copy.

## 1. Model interface

Every model is a class that extends `Recommender` from `recommender/base.py`.

### Required methods

```python
def fit(self, train_data) -> None
def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]
```

### Optional methods

A model implements only the optional methods it supports.

```python
def predict(self, user_id, item_id) -> float
def recommend_by_filters(self, filters: dict, n=10) -> list[Recommendation]
def similar_items(self, item_id, n=10) -> list[Recommendation]
```

| Method | Who implements it | Used by |
|---|---|---|
| `predict` | Models that predict a star rating (for example M4, M5) | E1 for RMSE and MAE |
| `recommend_by_filters` | Knowledge-based model M2 (NBD-43) | "Browse with filters" in the app |
| `similar_items` | Content-based model M3 (NBD-48) | "Similar items" on a product page |

Check what a model supports with `model.supports("method_name")`. It returns True when the model defines that method, so there is nothing to maintain. E1 uses it to skip RMSE and MAE for models without `predict`.

### The `Recommendation` type

Defined in `recommender/base.py` as a dataclass:

| Field | Type | Meaning |
|---|---|---|
| `item_id` | int | The recommended item |
| `score` | float | Higher means better. Only compared within one model |
| `reason` | str | Short plain-language reason (see section 3) |

### Rules

1. `fit` receives the **ratings** table (and may also receive **users** and **items**). Models never read the validation or test files.
2. `recommend` returns an empty list for an unknown user. The cold-start layer (H2) handles that case.
3. `exclude_seen=True` means: never return items the user rated in the **training** data.
4. Results contain no duplicate items and never more than `n` items.
5. Results are deterministic for the same data (set a random seed).
6. `predict` returns a value between 1.0 and 5.0. For an unknown user or item it returns the **global average rating of the training data**, so RMSE and MAE in E1 never crash.

### The knowledge-based model (M2)

M2 is called with filters and no user id:

```python
model.recommend_by_filters(
    {"category": "Snacks", "min_price": 5.0, "max_price": 20.0, "brand": "Acme"},
    n=10,
)
```

All keys are optional. A missing key means no filter on that field. Items with an empty value in a filtered field are left out. It returns a list of `Recommendation`, best first, like every other model. M2 may leave `recommend(user_id, ...)` unimplemented. Callers check with `model.supports("recommend")` or `model.supports("recommend_by_filters")`.

## 2. Data tables

This section defines the **columns** the models see. The file format is not part of this spec: the data is prepared by D2 (CSV or Parquet) and loaded into PostgreSQL by D5 (NBD-44), where the user demographics live in a separate `user_demographics` table with an `is_synthetic` flag. The loader gives the models the columns below.

**users**

| Column | Type | Can be empty? | Notes |
|---|---|---|---|
| `user_id` | int | No | Unique |
| `age_group` | str | Yes | For example `18-24`, `25-34`. Synthetic (see `is_synthetic`) |
| `gender` | str | Yes | Synthetic |
| `city` | str | Yes | Synthetic |
| `is_synthetic` | bool | No | True when the demographics were generated, not real |

**items**

| Column | Type | Can be empty? | Notes |
|---|---|---|---|
| `item_id` | int | No | Unique |
| `title` | str | No | |
| `category` | str | Yes | M2 filters on this |
| `price` | float | Yes | Many items have no price. M2 filters on this |
| `brand` | str | Yes | Comes from the dataset's `store` field. M2 filters on this |
| `description` | str | Yes | Used by the content-based model. Treat empty as an empty string |

**ratings**

| Column | Type | Can be empty? | Notes |
|---|---|---|---|
| `user_id` | int | No | Refers to users |
| `item_id` | int | No | Refers to items |
| `rating` | int | No | 1 to 5 |
| `time` | int | No | Unix time in **milliseconds**, as in the raw data. Not converted |

One row per user and item pair. Train, validation and test files use the same columns. Missing values are left empty. They are never replaced with zero or a placeholder.

## 3. Reasons

Every recommendation carries a short reason the app can show to the user. Keep it under 80 characters and use the same style across models. Examples:

* "Popular with people like you"
* "Similar to items you rated highly"
* "Picked for you based on your taste"
* "Matches your budget and category"
* "Trending right now"

The hybrid keeps the reason of the model that contributed most to the final score.

## 4. Done when

* This spec and `recommender/base.py` are merged into the repo.
* Each model owner (M1 to M5) has read it and approved the pull request.
* Changes after that go through a pull request and are announced to all owners.
