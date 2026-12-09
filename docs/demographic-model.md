# NBD-47 — Demographic recommendations

“Popular with people like you” uses a customer's age group, gender, and city to
find products rated highly by customers in a similar group. The app can show
these recommendations to a registered customer whose profile is available,
including someone who has never rated a product. An unknown user returns an
empty list so the project's cold-start layer can handle the request.

Within each group, the model ranks products by mean training rating, breaking
ties by rating count and then item ID. The starting thresholds are 20 distinct
training users per group and five ratings per group–product pair. If a group
is too small or supplies too few eligible products, the model tries broader
groups using fewer fields, then fills any remaining slots using overall
popularity. Training items the user already rated are excluded by default.
The app receives the group explanation for group recommendations and
“Popular overall” for the fallback.

D4 provides synthetic demographics. Validation can verify the pipeline and
compare it with the NBD-46 popularity baseline, but it cannot establish real
age, gender, or city preferences. Missing profiles and sparsely populated
groups also reduce the degree of personalization.

Evaluate every one-, two-, and three-field combination on the same validation
split with the project's E1 evaluator. Select by validation NDCG@10, breaking
ties in favor of fewer fields, and record the scores in docs/results.md.

```bash
python -m recommender.evaluate_demographic \
  --users path/to/d4_users.parquet \
  --train data/clean/ratings_train.parquet \
  --eval data/clean/ratings_val.parquet
```
