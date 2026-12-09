# M5: Matrix factorization, "Picked for you"

**Idea.** The model gives every user and every item a short list of hidden "taste numbers" and one bias number. The predicted rating is the global average, plus the user's bias (some people rate high), plus the item's bias (some items are liked by everyone), plus how well the user's and the item's taste numbers match. A high match means a high predicted rating. Recommendations are the unseen items with the highest predicted rating.

**Training.** We use alternating least squares (ALS) with NumPy only. The user numbers are solved with the item numbers fixed, then the item numbers with the user numbers fixed, and this is repeated 5 times. Each step is a small, exact solve, so there is no learning rate to tune. The taste numbers are penalized in proportion to the number of ratings of each user or item. The bias numbers get a fixed penalty (`bias_reg`).

**A problem we found and fixed.** Our first version used one penalty that grew with the number of ratings, also for the biases. An item with a single 5-star rating then got almost the full bonus, and such rarely-rated items filled the top-10 lists. Rating accuracy was fine (RMSE 1.2167), but the ranking scores were almost zero (NDCG@10 0.0000). We fixed it in two ways: a fixed penalty on the biases, and items with fewer than `min_item_ratings` training ratings are never recommended.

**Tuning.** We tried 50 and 100 factors, bias penalty 10 and 25, and minimum item ratings 5 and 20, with regularization 0.1 and 5 iterations. The settings were compared on the validation set by NDCG@10 (on up to 5,000 users), because the model is meant for ranking. The test set is only used once, in R1.

| Factors | Bias penalty | Min. item ratings | NDCG@10 | RMSE |
|---|---|---|---|---|
| 100 | 25 | 20 | 0.0020 | 1.2773 |
| 50 | 25 | 20 | 0.0014 | 1.2850 |
| 100 | 10 | 20 | 0.0012 | 1.2630 |
| 50 | 10 | 20 | 0.0010 | 1.2705 |
| 100 | 25 | 5 | 0.0005 | 1.2773 |
| 100 | 10 | 5 | 0.0005 | 1.2630 |
| 50 | 10 | 5 | 0.0005 | 1.2705 |
| 50 | 25 | 5 | 0.0003 | 1.2850 |

Best setting: 100 factors, regularization 0.1, bias penalty 25, minimum item ratings 20. Scores from E1 on the full validation set (49,174 users):

| Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.0004 | 0.0019 | 0.0012 | 0.0004 | 0.0034 | 0.0017 | 1.2773 | 0.9520 |

**How it compares.** On ranking, M5 is below the popularity baseline (NDCG@10 0.0017 against 0.0050). On rating error, M5 (RMSE 1.2773) beats the global average (1.2903) but not the smoothed item average (1.2717). The data is very sparse: about 5 ratings per item and 7 per user in the training set. With so few ratings, the hidden taste numbers cannot be learned well, and a model that predicts ratings does not learn which items people pick next. Two settings show a trade-off. A bias penalty of 10 gives a better RMSE (1.2630), and a penalty of 25 gives better ranking. The first version without the fix had the best RMSE we saw (1.2167).

**New users (fold-in).** A user who is not in the training data gets their taste numbers from their first few ratings alone. We solve one small least-squares problem against the item numbers we already have. No retraining is needed. It takes milliseconds, and a user with 5 ratings gets recommendations right away.

**Limits.**
- Items that never appear in the training data, and items with fewer than 20 ratings, are not recommended. A cold-start step (H2) handles new items.
- The model only uses ratings. It does not use item text or user demographics.
- For the hybrid (H1), M5 is more useful as a rating predictor combined with popularity than as a stand-alone ranker.
