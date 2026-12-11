# H1: Hybrid model

**What it does.** The hybrid combines the approaches M1 to M5 into one recommender. Which approaches it uses depends on how many ratings the user has in the training data:

| Ratings of the user | Approaches used |
|---|---|
| 0 | demographic (M1) and popular items |
| 1 to 4 | content-based (M3), demographic (M1) and popular items |
| 5 or more | weighted mix of matrix factorization (M5), collaborative filtering (M4) and content-based (M3) |

**How the mix works.** Each approach returns its own ranked list of 100 items. The lists use different scores, so they cannot be added directly. We scale each list by position (the item at position 1 gets 1/11, position 2 gets 1/12, and so on), multiply by the weight of the approach and add the results. The items with the highest total win. Each recommended item keeps the reason of the approach that contributed most to it (for example "Picked for you based on your taste" or "Similar to items you rated highly"), so the app can show why it was recommended. An approach that is missing or returns nothing is skipped, so the hybrid works with the models that exist and grows as M1 and M4 are merged.

**Tuning.** We searched the weights of the "5 or more ratings" tier on the validation set, using 3,000 users, and compared two ways of scaling (by position and min-max). Scaling by position gave the better score (NDCG@10 0.0145 against 0.0134 on the sample). The best weights are M5 and M3 equal (only the ratio between the weights matters). M4 and M1 are not included yet, because their code was not merged when we ran the search. The weights of the "0 ratings" and "1 to 4 ratings" tiers cannot be tuned on the validation set, because every validation user has at least 5 training ratings. They are starting values, and the cold-start evaluation (H2) checks them. The test set was not used.

**Results on the validation set** (E1, 49,174 users):

| Model | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
|---|---:|---:|---:|---:|---:|
| **Hybrid (M5 + M3)** | **0.0033** | **0.0300** | **0.0165** | 1.2167 | 0.8543 |
| M3 content-based | 0.0029 | 0.0268 | 0.0144 | - | - |
| M5 matrix factorization | 0.0024 | 0.0214 | 0.0126 | 1.2167 | 0.8543 |
| Popularity baseline | 0.0011 | 0.0102 | 0.0050 | - | - |

The hybrid is better than the best single model (M3) on every ranking metric, about 15% higher on NDCG@10, and about 3.3 times the popularity baseline. Its rating prediction comes from M5, so RMSE and MAE are the same as M5's. The weight search used a sample, and the differences between nearby weights there are small compared with the noise (each user has about one liked item), so the full-set score above is the one to trust.

**Limits.**
- M4 (collaborative filtering) and M1 (demographic) are not part of these numbers. When they are merged, the search must be run again with `python -m recommender.run_hybrid`. M4 alone scored lower than M3 and M5 (NDCG@10 0.0083), so it may get a small weight.
- The two cold tiers use starting weights that were not tuned.
- The M3 and popularity numbers come from the teammates' notes and `docs/results.md`, on the same validation set and with the same E1 tool.
