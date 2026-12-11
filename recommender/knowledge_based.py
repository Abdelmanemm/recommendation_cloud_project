from collections.abc import Mapping

import pandas as pd

from recommender.base import Recommendation, Recommender


class KnowledgeBasedRecommender(Recommender):
    def fit(self, train_data, items=None) -> None:
        """Fit on training ratings and optional catalog metadata.

        Accepts a ratings table and items=..., or the existing mapping with
        "ratings" and "items" keys. Ratings alone support unfiltered results.
        """
        if isinstance(train_data, Mapping):
            ratings = train_data["ratings"]
            if items is None:
                items = train_data.get("items")
        else:
            ratings = train_data

        if items is None:
            items = ratings[["item_id"]].drop_duplicates().assign(
                category=pd.NA, brand=pd.NA, price=float("nan")
            )

        global_average = ratings["rating"].mean()
        if pd.isna(global_average):
            global_average = 0.0

        stats = (
            ratings.groupby("item_id")["rating"]
            .agg(rating_sum="sum", rating_count="count")
            .reset_index()
        )
        products = items.merge(stats, on="item_id", how="left")
        products["rating_count"] = products["rating_count"].fillna(0)
        weight = 10
        products["score"] = (
            products["rating_sum"].fillna(0) + weight * global_average
        ) / (products["rating_count"] + weight)

        self.products = products.sort_values(
            ["score", "rating_count", "item_id"],
            ascending=[False, False, True],
        )

    def recommend_by_filters(self, filters: dict, n=10) -> list[Recommendation]:
        if n <= 0:
            return []

        matches = self.products
        category = filters.get("category")
        if category is not None:
            target = category.strip().casefold()
            paths = matches["category"].fillna("").str.strip().str.casefold()
            matches = matches[
                paths.map(
                    lambda path: bool(target and path)
                    and (target == path or target in [level.strip() for level in path.split(">")])
                )
            ]

        brand = filters.get("brand")
        if brand is not None:
            target = brand.strip().casefold()
            brands = matches["brand"].fillna("").str.strip().str.casefold()
            matches = matches[brands.ne("") & brands.eq(target)]

        min_price = filters.get("min_price")
        if min_price is not None:
            matches = matches[matches["price"] >= min_price]

        max_price = filters.get("max_price")
        if max_price is not None:
            matches = matches[matches["price"] <= max_price]

        return [
            Recommendation(int(item_id), float(score), "Matches your choices")
            for item_id, score in matches[["item_id", "score"]]
            .head(n)
            .itertuples(index=False, name=None)
        ]
