## NBD-48 — Content-based model (M3) validation results

Evaluated with E1 using 438,943 training ratings and
74,881 validation ratings. Ranking metrics cover 49,174 users.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Content-based (TF-IDF) | 0.0037 | 0.0172 | 0.0113 | 0.0029 | 0.0268 | 0.0144 | — | — |

The content-based model does not predict star ratings, so RMSE and MAE do not apply.
For comparison, the popularity baseline is in the NBD-46 table below.

## NBD-46 — Baseline validation results

Evaluated with E1 from PR #9 using 438,943 training ratings and
74,881 validation ratings. Ranking metrics cover 49,174 users.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0013 | 0.0057 | 0.0036 | 0.0011 | 0.0102 | 0.0050 | — | — |
| Global average rating | 0.0013 | 0.0057 | 0.0036 | 0.0011 | 0.0102 | 0.0050 | 1.2903 | 0.9822 |
| Smoothed item average (additional experiment) | 0.0013 | 0.0057 | 0.0036 | 0.0011 | 0.0102 | 0.0050 | 1.2717 | 0.9503 |

All three use the same popularity ranking. Only the rating baselines
predict stars, so RMSE and MAE do not apply to the popularity baseline.

## NBD-50 - M5 matrix factorization validation results

Evaluated with E1 using the same 438,943 training ratings and
74,881 validation ratings. Ranking metrics cover 49,174 users.
M5 has two parts: a rating part (100 factors) for predict() and a ranking part
(implicit ALS, 100 factors, alpha 10, items with fewer than 5 training ratings
are not recommended) for recommend(). 5 iterations each.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M5 matrix factorization | 0.0033 | 0.0148 | 0.0104 | 0.0024 | 0.0214 | 0.0126 | 1.2167 | 0.8543 |

M5 ranks above the popularity baseline (NDCG@10 0.0050) and has a lower RMSE
than the best baseline (smoothed item average, 1.2717).
See docs/m5-matrix-factorization-note.md.

## NBD-49 — M4 collaborative filtering validation results

Evaluated with E1 using the same 438,943 training ratings and 74,881 validation ratings. Ranking metrics cover 49,174 users. M4 is item-based collaborative filtering (cosine similarity), tested with 10, 20 and 50 neighbours.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M4 collaborative filtering (k=10) | 0.0021 | 0.0094 | 0.0068 | 0.0014 | 0.0129 | 0.0080 | 1.2671 | 0.9244 |
| M4 collaborative filtering (k=20) | 0.0021 | 0.0095 | 0.0069 | 0.0015 | 0.0132 | 0.0081 | 1.2673 | 0.9223 |
| M4 collaborative filtering (k=50) | 0.0021 | 0.0097 | 0.0071 | 0.0015 | 0.0135 | 0.0083 | 1.2711 | 0.9203 |

k=50 is the best setting. It is best or tied on every metric except RMSE, where k=10 is slightly lower. The differences between the three settings are small. M4 ranks above the popularity baseline (NDCG@10 0.0050) but below M3 (0.0144) and M5 (0.0126). Its RMSE (1.2711) is slightly lower than the best baseline (smoothed item average, 1.2717) but higher than M5 (1.2167). See docs/collaborative-filtering.md.
