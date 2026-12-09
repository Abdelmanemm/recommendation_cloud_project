from recommender.base import Recommendation, Recommender


class KnowledgeBasedRecommender(Recommender):
    def fit(self, train_data):
        items = train_data["items"]
        ratings = train_data["ratings"]

        rating_stats = (
            ratings.groupby("item_id")["rating"]
            .agg(avg_rating="mean", rating_count="count")
            .reset_index()
        )

        self.products = items.merge(rating_stats, on="item_id", how="left")
        self.products["rating_count"] = self.products["rating_count"].fillna(0)

    def recommend_by_filters(self, filters: dict, n=10) -> list[Recommendation]:
        if n <= 0:
            return []

        matches = self.products

        for field in ("category", "brand"):
            value = filters.get(field)
            if value is not None:
                values = matches[field].astype("string").str.strip().str.casefold()
                matches = matches[values.eq(value.strip().casefold()).fillna(False)]

        min_price = filters.get("min_price")
        if min_price is not None:
            matches = matches[matches["price"] >= min_price]

        max_price = filters.get("max_price")
        if max_price is not None:
            matches = matches[matches["price"] <= max_price]

        ranked = matches.sort_values(
            ["avg_rating", "rating_count", "item_id"],
            ascending=[False, False, True],
        ).head(n)

        return [
            Recommendation(
                item_id=int(item_id),
                score=float(score),
                reason="Matches your choices",
            )
            for item_id, score in zip(
                ranked["item_id"], ranked["avg_rating"].fillna(0)
            )
        ]
