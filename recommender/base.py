"""Shared interface for all recommender models (see docs/model-interface-spec.md, NBD-35).

Every model (M1 to M5), the hybrid (H1) and the cold-start layer (H2) import
`Recommender` and `Recommendation` from this file. Do not make your own copies.
"""

from dataclasses import dataclass


@dataclass
class Recommendation:
    """One recommended item."""

    item_id: int
    score: float  # higher is better; only compared within one model
    reason: str   # short plain-language reason, under 80 characters


class Recommender:
    """Base class. Models override the methods they support."""

    def supports(self, method_name: str) -> bool:
        """True if this model implements the method (it overrides the base class).

        Use it before calling a method that may not exist on a model, for example:
            if model.supports("predict"): ...
            if model.supports("recommend_by_filters"): ...
        Nothing to maintain: a model supports a method simply by defining it.
        """
        own = getattr(type(self), method_name, None)
        base = getattr(Recommender, method_name, None)
        return own is not None and own is not base

    def fit(self, train_data) -> None:
        """Learn from the training data. Called once before any recommendation.

        Models must not read the validation or test files.
        """
        raise NotImplementedError

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        """Return the top n items for the user, best first.

        - exclude_seen=True: never return items the user rated in the training data.
        - Unknown user: return an empty list (the cold-start layer H2 handles it).
        - No duplicate items, never more than n items, deterministic results.
        """
        raise NotImplementedError

    # ---- Optional methods: only implement the ones the model supports ----

    def predict(self, user_id, item_id) -> float:
        """Predicted rating from 1.0 to 5.0 (rating models only).

        For an unknown user or item, return the global average rating of the
        training data, kept between 1.0 and 5.0, so RMSE and MAE never crash.
        """
        raise NotImplementedError

    def recommend_by_filters(self, filters: dict, n=10) -> list[Recommendation]:
        """Knowledge-based model (M2): recommend from filters, with no user id.

        Supported keys in `filters` (all optional):
            category (str), min_price (float), max_price (float), brand (str)
        """
        raise NotImplementedError

    def similar_items(self, item_id, n=10) -> list[Recommendation]:
        """Content-based model (M3): items similar to the given item.

        Used for the "Similar items" section on a product page.
        """
        raise NotImplementedError
