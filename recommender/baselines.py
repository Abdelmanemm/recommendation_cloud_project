from recommender.base import Recommendation, Recommender


class PopularityBaseline(Recommender):
    def fit(self, train_data):
        ranking = (
            train_data.groupby("item_id", as_index=False)
            .agg(rating_count=("rating", "size"), avg_rating=("rating", "mean"))
            .sort_values(
                ["rating_count", "avg_rating", "item_id"],
                ascending=[False, False, True],
            )
        )
        self.ranked_items = list(
            ranking[["item_id", "rating_count"]].itertuples(index=False, name=None)
        )
        self.seen_by_user = train_data.groupby("user_id")["item_id"].agg(set).to_dict()

    def recommend(self, user_id, n=10, exclude_seen=True):
        if n <= 0 or user_id not in self.seen_by_user:
            return []

        seen = self.seen_by_user[user_id] if exclude_seen else set()
        results = []
        for item_id, count in self.ranked_items:
            if item_id in seen:
                continue
            results.append(Recommendation(int(item_id), float(count), "Popular overall"))
            if len(results) == n:
                break
        return results


class AverageRatingBaseline(PopularityBaseline):
    def fit(self, train_data):
        super().fit(train_data)
        self.global_average = float(train_data["rating"].mean())

    def predict(self, user_id, item_id):
        return self.global_average

class SmoothedItemAverageBaseline(AverageRatingBaseline):
    def fit(self, train_data):
        super().fit(train_data)

        stats = train_data.groupby("item_id")["rating"].agg(["sum", "count"])
        weight = 10

        self.item_predictions = (
            (stats["sum"] + weight * self.global_average)
            / (stats["count"] + weight)
        ).to_dict()

    def predict(self, user_id, item_id):
        return float(self.item_predictions.get(item_id, self.global_average))
