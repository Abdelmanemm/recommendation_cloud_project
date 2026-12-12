# NBD-47 — Demographic recommendations

“Popular with people like you” uses demographic fields to find products rated
by customers in a similar group. The evaluation tried age group, gender, city,
and their combinations. The selected model uses gender alone. The app can show
these recommendations to a registered customer whose profile is available,
including someone who has never rated a product. An unknown user returns an
empty list so the project's cold-start layer can handle the request.

Within each group, the model ranks products by the number of training ratings,
breaking ties by higher mean rating and then lower item ID. The starting thresholds are 20 distinct
training users per group and five ratings per group–product pair. If a group
is too small or supplies too few eligible products, the model tries broader
groups using fewer fields, then fills any remaining slots using overall
popularity. Training items the user already rated are excluded by default.
The app receives the group explanation for group recommendations and
“Popular overall” for the fallback.

D4 provides synthetic demographics. Validation can verify the pipeline and
compare it with the NBD-46 popularity baseline, but it cannot establish real
age, gender, or city preferences. Because D4 assigns profiles independently
of user ratings, matching overall popularity is a reasonable expectation.
Missing profiles and small groups trigger the fallback more often.

Evaluate every one-, two-, and three-field combination on the same validation
split with the project's E1 evaluator. Gender alone had the highest validation
NDCG@10 among the seven M1 groupings (0.005072 versus 0.005049 for overall
popularity). Those results are effectively level on this split. See the full
comparison in [results.md](results.md).

```bash
python -m recommender.evaluate_demographic \
  --users data/clean/users_demographics.parquet \
  --train data/clean/ratings_train.parquet \
  --eval data/clean/ratings_val.parquet
```
