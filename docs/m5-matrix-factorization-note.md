# M5: Matrix factorization, "Picked for you"

**Idea.** Every user and every item gets a short list of hidden "taste numbers". If a user's and an item's numbers match well, the item is a good pick for that user. We train two parts of the model, one for each job:

* **Rating part** (explicit matrix factorization): predicts the stars a user would give. Predicted rating = global average + user bias (some people rate high) + item bias (some items are liked by everyone) + how well the taste numbers match. Used by `predict()`.
* **Ranking part** (implicit ALS): learns which items users interacted with, not the star values. Every rating counts as "this user interacted with this item", and higher ratings count more. Used by `recommend()` and for new users.

Both are trained with alternating least squares (ALS) using NumPy only: the user numbers are solved with the item numbers fixed, then the other way round, repeated 5 times. Each step is an exact solve, so there is no learning rate to tune.

**Why two parts.** Our first version used one rating model for both jobs. Its rating error was good (RMSE 1.2167), but its ranked lists were useless (NDCG@10 0.0000), because items with one or two high ratings got a huge bias and filled the top-10 lists. Fixing this with a stronger bias penalty and by dropping rarely-rated items helped the ranking a little (NDCG@10 0.0017) but made the rating error worse (RMSE 1.2773). The two jobs pull the settings in opposite directions, so we split them. The ranking part does not use the star values to rank, only to weight the interactions.

**Settings.** Rating part: 100 factors, regularization 0.1 (growing with the number of ratings), 5 iterations. Ranking part: 100 factors, regularization 0.1, confidence weight alpha 10, 5 iterations, and items with fewer than 5 training ratings are not recommended.

**Search for the ranking part.** We tried 50 and 100 factors, alpha 10 and 40, regularization 0.1 and 1.0, and minimum item ratings 0 and 5 (16 combinations), and compared them by NDCG@10 on up to 5,000 validation users. Results:
- The best setting (100 factors, alpha 10, regularization 1.0) scored 0.0135. Our setting scored 0.0134, and scoring the best setting on all 49,174 users gave the same NDCG@10 as ours (0.0126). The difference is too small to matter, so we kept our setting.
- 100 factors were slightly better than 50, and alpha 10 clearly better than alpha 40 (0.0114 to 0.0126 for alpha 40 with 50 factors, 0.0125 to 0.0126 with 100).
- Regularization made almost no difference, and the minimum number of item ratings made none (0 and 5 gave identical scores).

An earlier search, for the single rating model of the first version, tried 50 and 100 factors, bias penalty 10 and 25, and minimum item ratings 5 and 20. Its best result was NDCG@10 0.0020 with RMSE 1.2773.

**Results on the validation set** (E1, 49,174 users, 438,943 training ratings):

| Model | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
|---|---:|---:|---:|---:|---:|
| M5 (rating part + ranking part) | 0.0024 | 0.0214 | 0.0126 | 1.2167 | 0.8543 |
| First version, one model for both jobs | 0.0004 | 0.0034 | 0.0017 | 1.2773 | 0.9520 |
| Popularity baseline | 0.0011 | 0.0102 | 0.0050 | - | - |
| Smoothed item average baseline | 0.0011 | 0.0102 | 0.0050 | 1.2717 | 0.9503 |
| Global average baseline | 0.0011 | 0.0102 | 0.0050 | 1.2903 | 0.9822 |

M5 now beats the popularity baseline on ranking (NDCG@10 0.0126 against 0.0050, about 2.5 times higher) and beats all the baselines on rating error (RMSE 1.2167 against 1.2717 for the best baseline). The test set has not been used. It is only used once, in R1.

**New users (fold-in).** A user who is not in the training data gets their taste numbers from their first few ratings alone. We solve one small least-squares problem against the item numbers we already have. No retraining is needed. It takes milliseconds, and a user with 5 ratings gets recommendations right away.

**Limits.**
- Items with fewer than 5 training ratings, and items never seen in training, are not recommended. A cold-start step (H2) handles new items.
- The model only uses ratings. It does not use item text or user demographics.
- The numbers are still very small in absolute terms (the data has about 5 ratings per item). The search over the ranking settings found nothing better, so the remaining gains probably need other ideas, such as using item text or demographics.
