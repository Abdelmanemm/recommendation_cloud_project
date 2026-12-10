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
