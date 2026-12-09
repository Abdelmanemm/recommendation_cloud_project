# M5: Matrix factorization, "Picked for you"

**Idea.** The model gives every user and every item a short list of hidden "taste numbers" and one bias number. The predicted rating is the global average, plus the user's bias (some people rate high), plus the item's bias (some items are liked by everyone), plus how well the user's and the item's taste numbers match. A high match means a high predicted rating. Recommendations are the unseen items with the highest predicted rating.

**Training.** We use alternating least squares (ALS) with NumPy only. The user numbers are solved with the item numbers fixed, then the item numbers with the user numbers fixed, and this is repeated 10 times. Each step is a small, exact solve, so there is no learning rate to tune. Regularization is multiplied by the number of ratings of each user or item, which keeps users and items with few ratings from overfitting.

**Tuning.** We tried 20, 50 and 100 factors and regularization 0.05, 0.1 and 0.2, and picked the combination with the lowest RMSE on the validation set. The test set is only used once, in R1.

| Factors | Regularization | Validation RMSE |
|---|---|---|
| _fill in from the tuning run_ | | |

Best setting: _fill in_. Scores from E1 on the validation set: _fill in Precision@10, Recall@10, NDCG@10, RMSE, MAE_.

**New users (fold-in).** A user who is not in the training data gets their taste numbers from their first few ratings alone. We solve one small least-squares problem against the item numbers we already have. No retraining is needed. It takes milliseconds, and a user with 5 ratings gets recommendations right away.

**Limits.**
- Items that never appear in the training data have no taste numbers, so the model cannot recommend them. A cold-start step (H2) handles these.
- Like every ratings-based model, it only knows what people rated. It does not use item text or user demographics.
