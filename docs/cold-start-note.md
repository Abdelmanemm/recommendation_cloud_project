# H2: Cold start, new users and new items

**The problem.** A new user has no ratings, so the models that learn from ratings (M5, M4) have nothing to work with. A new item has no ratings either, so it never shows up in lists built from ratings. The hybrid (H1) has a separate path for new users, `recommend_for_new_user(ratings, n, user_id=None)`. It mixes up to four lists: the fold-in of M5 (the user's taste numbers are worked out from the given ratings alone, with no retraining), similar items from M3 for the items the user liked, popular items, and, if the caller gives a `user_id`, the "popular with people like you" list of the demographic model (M1). Each list is scaled by position, and the weights are 1.0, 1.0, 0.25 and 0.5.

**How we tested new users.** The split (D3) did not keep a group of new users, so we simulated them:
1. We took a random sample of 3,000 validation users who have at least 3 training ratings and at least one liked item (4 or 5 stars) in the validation file.
2. We removed all of their training ratings and trained the hybrid without them, so they are truly new to the model. M1 still knows their profile (age group, gender, city), as it would for a registered user.
3. We gave the hybrid only the user's first k training ratings (by time), for k = 0, 1 and 3, and scored the top 10 recommendations on the user's validation ratings.
4. We split the 3,000 users in two halves. The first half was used to choose the weight of the M1 list, and the numbers below are from the other 1,500 users, so the weight was not tuned on the data it is reported on.

With k = 0 and no M1, the hybrid has nothing to go on and returns the popular items. That is the starting point. Everything above it is what the first ratings add.

**Results** (1,500 users, NDCG@10 and the other metrics at 10):

| Known ratings | Without M1: Precision | Recall | NDCG | With M1: Precision | Recall | NDCG |
|---|---:|---:|---:|---:|---:|---:|
| 0 (no ratings) | 0.0010 | 0.0086 | 0.0043 | 0.0009 | 0.0079 | 0.0041 |
| 1 | 0.0013 | 0.0126 | 0.0067 | 0.0015 | 0.0139 | 0.0068 |
| 3 | 0.0019 | 0.0187 | 0.0102 | 0.0021 | 0.0197 | 0.0100 |

**The first ratings help a lot.** In this run one rating raises NDCG@10 by about 55% over popular items, and three ratings by about 2.4 times. An earlier run on a different sample of 3,000 users, without M1, gave +30% and 2.3 times. For comparison, the hybrid scores NDCG@10 0.0165 for users with their full history, so three ratings already give about two thirds of that.

**The demographic model adds nothing measurable.** The weight search on the first half was almost flat (mean NDCG@10 0.0070 with weight 0, 0.0072 with 0.25 and 0.5, 0.0071 with 1.0), and on the other half the results with and without M1 differ by less than 0.0003, which is inside the noise (each user has about one liked item). The reason is probably in the data: the demographics come from D4 and are artificial, so they do not follow what people like. The "With M1" column was produced with the weight the search picked on the first half, 0.25: 0.25 and 0.5 tied at 0.0072, and on a tie the search picks the smaller weight. The default weight in the hybrid stays 0.5, so that the feature works in the app (a new user with a profile sees some "Popular with people like you" items), but we do not claim that it improves the recommendations. With real demographics the result could be different.

**How we tested new items.** In the training data of this run, 12,864 of the 108,733 items (11.8%) have no ratings, and 7,283 of the 74,881 validation ratings (9.7%) are for them. These items cannot appear in lists built from ratings. M3 only needs the item text, and for a random sample of 200 such items it found similar items every time (100%). So new items can enter the recommendations through the content part: a user who liked an item gets the new items that look like it. We did not measure how often new items actually appear in the top 10.

**Limits.**
- The new-user path does not use M4 (collaborative filtering), because it has no fold-in for users who are not in the training data.
- The test uses a sample of 3,000 users, and each has about one liked item, so the numbers are noisy. The size of the effect at k = 3 is much larger than the noise. The step from k = 0 to k = 1 is smaller and less certain, and the with-M1 differences are not significant.
- The new-item test shows that new items can be described and retrieved, not that users like them.
- The screenshots in the running app (new user and new item) are separate from this evaluation and are not part of it.
