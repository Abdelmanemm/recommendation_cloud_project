"""M1 recommendations from the training ratings of demographic groups."""

from itertools import combinations

from recommender.base import Recommendation, Recommender
from recommender.baselines import PopularityBaseline

DEMOGRAPHIC_FIELDS = ("age_group", "gender", "city")
DEFAULT_GROUP_FIELDS = ("gender",)


class DemographicRecommender(Recommender):
    def __init__(
        self,
        users=None,
        group_fields=DEFAULT_GROUP_FIELDS,
        min_group_users=20,
        min_item_ratings=5,
    ):
        self.users = users
        self.group_fields = tuple(group_fields)
        if (
            not self.group_fields
            or len(set(self.group_fields)) != len(self.group_fields)
            or not set(self.group_fields).issubset(DEMOGRAPHIC_FIELDS)
        ):
            raise ValueError("Choose distinct demographic fields from age_group, gender, and city.")
        if min_group_users < 1 or min_item_ratings < 1:
            raise ValueError("Group and item thresholds must be positive.")
        self.min_group_users = min_group_users
        self.min_item_ratings = min_item_ratings

    def fit(self, train_data, *, users=None):
        """Fit on training ratings. Supply a users table separately from the ratings."""
        if users is not None:
            self.users = users

        self.popularity = PopularityBaseline()
        self.popularity.fit(train_data)
        self.profiles = {}
        self.group_rankings = {}

        if self.users is None:
            return

        profiles = self.users[["user_id", *self.group_fields]].copy()
        for field in self.group_fields:
            profiles[field] = (
                profiles[field].astype("string").str.strip().str.casefold().replace("", None)
            )
        self.profiles = profiles.set_index("user_id").to_dict(orient="index")
        ratings = train_data.merge(profiles, on="user_id", how="inner", validate="many_to_one")

        for size in range(len(self.group_fields), 0, -1):
            for fields in combinations(self.group_fields, size):
                self.group_rankings[fields] = self._rank_groups(ratings, fields)

    def _rank_groups(self, ratings, fields):
        by_group = list(fields)
        support = ratings.groupby(by_group, as_index=False)["user_id"].nunique()
        eligible = support.loc[support["user_id"] >= self.min_group_users, by_group]
        group_ratings = ratings.merge(eligible, on=by_group, how="inner")

        ranked = (
            group_ratings.groupby([*by_group, "item_id"], as_index=False)
            .agg(avg_rating=("rating", "mean"), rating_count=("rating", "count"))
        )
        ranked = ranked.loc[ranked["rating_count"] >= self.min_item_ratings].sort_values(
            ["rating_count", "avg_rating", "item_id"], ascending=[False, False, True]
        )

        grouper = by_group[0] if len(by_group) == 1 else by_group
        return {
            key if isinstance(key, tuple) else (key,): tuple(group["item_id"])
            for key, group in ranked.groupby(grouper, sort=False)
        }

    def recommend(self, user_id, n=10, exclude_seen=True) -> list[Recommendation]:
        profile = self.profiles.get(user_id)
        seen_by_user = self.popularity.seen_by_user
        if n <= 0 or (profile is None and user_id not in seen_by_user):
            return []

        excluded = set(seen_by_user.get(user_id, ())) if exclude_seen else set()
        recommendations = []

        def add_items(item_ids, reason):
            for item_id in item_ids:
                if item_id in excluded:
                    continue
                score = 1.0 / (len(recommendations) + 1)
                recommendations.append(Recommendation(int(item_id), score, reason))
                excluded.add(item_id)
                if len(recommendations) == n:
                    return

        if profile is not None:
            for fields, ranked_groups in self.group_rankings.items():
                group = tuple(profile[field] for field in fields)
                add_items(ranked_groups.get(group, ()), "Popular with people like you")
                if len(recommendations) == n:
                    return recommendations

        add_items((item_id for item_id, _ in self.popularity.ranked_items), "Popular overall")
        return recommendations
