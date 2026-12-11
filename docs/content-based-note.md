# NBD-48: Content-based model (M3), "Similar items"

**What it does.** The model describes every item by its text (title, category, brand and description) and recommends items that look like the ones a user liked. Because it only needs text, it also works for items that have no ratings yet.

**How it works.** The text is lowercased and cleaned of symbols, then turned into numbers with TF-IDF (single words and word pairs; the title counts twice; common English words are ignored). Two items are similar when their TF-IDF vectors point in the same direction (cosine similarity). `similar_items(item_id, n)` returns the closest items. `recommend(user_id, n)` averages the items the user rated 4 or 5 stars and returns the closest items the user has not seen. It uses only the training ratings and follows the T3 interface. The code is in `recommender/content_based.py`.

**Manual check (10 random items, 5 similar items each).** In 9 of 10 cases the similar items made sense. Examples: *Tessemae's Organic Creamy Caesar* gives other Tessemae's organic dressings; *Birds Eye Crispy Cauliflower Florets* gives Birds Eye crispy broccoli and cauliflower wings; *Matteo's Irish Cream coffee syrup* gives other Irish cream coffee syrups from different brands. The weaker case was *Russell Stover Sugar Free Cinnamon Bun Snack Bars*, which returned sugar-free Russell Stover candies: same brand and "sugar free", but not snack bars. We also saw that the model leans on brand names and often returns the same product in another pack size (for example Bob's Red Mill Oat Bran in 18 oz, 40 oz and multi-packs), and that one item's top match had an identical title (similarity 1.00), most likely a duplicate listing. This is fine for a "similar items" box on a product page, but it gives little variety in personal recommendations.

**Results** (validation set, scored with E1, 49,174 users):

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Content-based (TF-IDF) | 0.0037 | 0.0172 | 0.0113 | 0.0029 | 0.0268 | 0.0144 |
| Popularity (baseline, NBD-46) | 0.0013 | 0.0057 | 0.0036 | 0.0011 | 0.0102 | 0.0050 |

The content-based model scores about 2.6 to 3.1 times the popularity baseline on every metric. The absolute numbers are low, as they are for the baselines: the catalogue has 108,733 items, and each user has only about one liked item in the validation file. RMSE and MAE do not apply, because the model does not predict star ratings.

**Strengths and weaknesses.** It handles new items, it can explain itself ("Similar to items you rated highly"), and it is fast (one similar-items call takes about a millisecond). It ignores popularity and what other users liked, so it tends to repeat what the user already has. Ideas for later: group near-duplicate listings, reduce the weight of brand and size words, and combine it with collaborative filtering in the hybrid (H1).
