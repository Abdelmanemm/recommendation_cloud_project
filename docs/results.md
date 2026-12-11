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

## NBD-54 - H1 hybrid validation results

Evaluated with E1 using the same 438,943 training ratings and
74,881 validation ratings. Ranking metrics cover 49,174 users.
The hybrid mixes M5 and M3 for users with 5 or more ratings (equal weights,
scaling by position). M1 and M4 are not merged yet and are not included.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hybrid (M5 + M3) | 0.0042 | 0.0194 | 0.0130 | 0.0033 | 0.0300 | 0.0165 | 1.2167 | 0.8543 |

The hybrid is better than the best single model (M3, NDCG@10 0.0144) and than M5
(0.0126). RMSE and MAE come from M5. See docs/hybrid-note.md.

## NBD-57 - H2 cold-start results (simulated new users)

3,000 validation users with at least 3 training ratings and a liked validation
item. Their training ratings were removed before training. The hybrid (M5 + M3,
no M1 or M4 yet) gets only the first k training ratings (by time) through
recommend_for_new_user(). Scored on their validation ratings.

| Known ratings | Precision@10 | Recall@10 | NDCG@10 |
| --- | ---: | ---: | ---: |
| 0 (popular items) | 0.0010 | 0.0092 | 0.0046 |
| 1 | 0.0013 | 0.0119 | 0.0060 |
| 3 | 0.0020 | 0.0188 | 0.0105 |

New items: 12,864 of 108,733 items (11.8%) have no ratings in this run, and
M3 found similar items for all 200 sampled ones. See docs/cold-start-note.md.
