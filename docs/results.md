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

## NBD-47 — M1 demographic model validation results

Evaluated with E1 on the team split (438,943 training ratings and 74,881
validation ratings). D4 demographics are synthetic, generated with seed 42.
Group rankings use in-group rating count, then mean rating, then item ID.

| Grouping | precision@5 | recall@5 | ndcg@5 | precision@10 | recall@10 | ndcg@10 | Users evaluated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity baseline | 0.001285 | 0.005703 | 0.003567 | 0.001135 | 0.010202 | 0.005049 | 49174 |
| age_group | 0.001269 | 0.005632 | 0.003474 | 0.001133 | 0.010171 | 0.004948 | 49174 |
| gender | 0.001314 | 0.005864 | 0.003586 | 0.001159 | 0.010391 | 0.005072 | 49174 |
| city | 0.001188 | 0.005285 | 0.003368 | 0.001082 | 0.009638 | 0.004782 | 49174 |
| age_group + gender | 0.001240 | 0.005547 | 0.003517 | 0.001110 | 0.009902 | 0.004938 | 49174 |
| age_group + city | 0.001098 | 0.004795 | 0.003085 | 0.001011 | 0.009004 | 0.004451 | 49174 |
| gender + city | 0.001155 | 0.005078 | 0.003228 | 0.001039 | 0.009233 | 0.004578 | 49174 |
| age_group + gender + city | 0.001098 | 0.004974 | 0.003180 | 0.000927 | 0.008328 | 0.004275 | 49174 |

Gender alone was selected by validation NDCG@10. Its score of 0.005072 is
effectively level with the popularity baseline (0.005049), as expected for
randomly assigned demographics. These results do not establish real demographic
preferences. M1 ranks products and does not predict star ratings.
