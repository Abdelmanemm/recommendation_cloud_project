# H2: Cold start, new users and new items

**The problem.** A new user has no ratings, so the models that learn from ratings (M5, M4) have nothing to work with. A new item has no ratings either, so it never shows up in lists built from ratings. The hybrid (H1) has a separate path for new users, `recommend_for_new_user(ratings)`. It mixes three lists: the fold-in of M5 (the user's taste numbers are worked out from the given ratings alone, with no retraining), similar items from M3 for the items the user liked, and popular items. Each list is scaled by position, and the weights are 1.0, 1.0 and 0.25.

**How we tested new users.** The split (D3) did not keep a group of new users, so we simulated them:
1. We took a random sample of 3,000 validation users who have at least 3 training ratings and at least one liked item (4 or 5 stars) in the validation file.
2. We removed all of their training ratings and trained the hybrid without them, so they are truly new to the model.
3. We gave the hybrid only the user's first k training ratings (by time), for k = 0, 1 and 3, and scored the top 10 recommendations on the user's validation ratings.

With k = 0 the hybrid has nothing to go on and returns the popular items. That is the starting point. Everything above it is what the first ratings add.

| Known ratings | Precision@10 | Recall@10 | NDCG@10 |
|---|---:|---:|---:|
| 0 (popular items) | 0.0010 | 0.0092 | 0.0046 |
| 1 | 0.0013 | 0.0119 | 0.0060 |
| 3 | 0.0020 | 0.0188 | 0.0105 |

One rating raises NDCG@10 by about 30% over popular items, and three ratings by more than 2.3 times. For comparison, the hybrid scores NDCG@10 0.0165 for users with their full history. So three ratings already give about two thirds of that.

**How we tested new items.** In the training data of this run, 12,864 of the 108,733 items (11.8%) have no ratings, and 7,283 of the 74,881 validation ratings (9.7%) are for them. These items cannot appear in lists built from ratings. M3 only needs the item text, and for a random sample of 200 such items it found similar items every time (100%). So new items can enter the recommendations through the content part: a user who liked an item gets the new items that look like it. We did not measure how often new items actually appear in the top 10.

**Limits.**
- The demographic model (M1) is not merged yet. With it, the 0-ratings case would use demographics instead of only popular items, and the weights of that tier have not been tuned.
- The test uses a sample of 3,000 users, and each has about one liked item, so the numbers are noisy. The size of the effect (2.3 times at k = 3) is much larger than the noise. The differences between k = 0 and k = 1 are smaller and less certain.
- The new-item test shows that new items can be described and retrieved, not that users like them.
- The screenshots in the running app (new user and new item) need the API (B2), which was not ready when this was written.
