# Final results on the test set (R1, NBD-59)

**Rule.** Every model was refitted on train + validation together (438,943 + 74,881 = 513,824 ratings) and scored once on the test set (47,655 users with at least one liked item, 4 or 5 stars). Nothing was tuned on test: each model and the hybrid use the settings chosen on the validation set. Each user's train and validation items are left out of their recommendations. All models are scored with the same tool (E1). The command is `python -m recommender.final_evaluation`.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0011 | 0.0050 | 0.0033 | 0.0011 | 0.0100 | 0.0050 | - | - |
| Global average rating | 0.0011 | 0.0050 | 0.0033 | 0.0011 | 0.0100 | 0.0050 | 1.3801 | 1.0521 |
| Smoothed item average | 0.0011 | 0.0050 | 0.0033 | 0.0011 | 0.0100 | 0.0050 | 1.3587 | 1.0190 |
| M1 demographic | 0.0012 | 0.0054 | 0.0034 | 0.0011 | 0.0100 | 0.0049 | - | - |
| M3 content-based | 0.0032 | 0.0150 | 0.0098 | 0.0025 | 0.0237 | 0.0127 | - | - |
| M4 collaborative filtering | 0.0022 | 0.0097 | 0.0072 | 0.0015 | 0.0138 | 0.0085 | 1.3563 | 0.9886 |
| M5 matrix factorization | 0.0031 | 0.0140 | 0.0098 | 0.0023 | 0.0207 | 0.0120 | 1.2919 | 0.9141 |
| **H1 hybrid** | **0.0038** | **0.0176** | **0.0118** | **0.0030** | **0.0269** | **0.0148** | 1.2919 | 0.9141 |
| M2 knowledge-based | not scored: it answers filter questions, not "what for this user" | | | | | | | |

**What the table shows**
- **The hybrid is the best model on every ranking metric.** Its NDCG@10 (0.0148) is about 16% higher than the best single model (M3, 0.0127), 23% higher than M5 (0.0120) and about 3 times the popularity baseline (0.0050). This confirms the result on the validation set (0.0165 against 0.0144 for M3).
- **M5 is the best rating predictor** (RMSE 1.2919, MAE 0.9141, against 1.3587 and 1.0190 for the best baseline). The hybrid takes its rating predictions from M5, so the two share these numbers.
- **M1 does not beat popularity** (NDCG@10 0.0049 against 0.0050). The demographics are artificial, so they do not follow people's taste.
- **M4 is the weakest of the learned models** on ranking (0.0085, with the 50 neighbours chosen on validation). Its rating error is only slightly better than the baselines. It has weight 0 in the hybrid.
- **Test ratings are harder than validation ratings:** the RMSE of the global average is 1.3801 on test and 1.2903 on validation. Compare the models inside this table, not with the validation numbers.

**Settings used (chosen on validation):** M4 with 50 neighbours (cosine similarity). M5 with 100 factors for both parts, 5 iterations, ranking part with alpha 10, regularization 0.1 and a minimum of 5 ratings per item. The hybrid mixes M5 and M3 with equal weights and scaling by position, and M4 has weight 0. If the weights of the hybrid change after a new search that includes M1 and M4, this table is run again.

# Validation results by task (used to choose the settings)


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

## NBD-49 — M4 collaborative filtering validation results

Evaluated with E1 using the same 438,943 training ratings and 74,881 validation ratings. Ranking metrics cover 49,174 users. M4 is item-based collaborative filtering (cosine similarity), tested with 10, 20 and 50 neighbours.

| Model | Precision@5 | Recall@5 | NDCG@5 | Precision@10 | Recall@10 | NDCG@10 | RMSE | MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M4 collaborative filtering (k=10) | 0.0021 | 0.0094 | 0.0068 | 0.0014 | 0.0129 | 0.0080 | 1.2671 | 0.9244 |
| M4 collaborative filtering (k=20) | 0.0021 | 0.0095 | 0.0069 | 0.0015 | 0.0132 | 0.0081 | 1.2673 | 0.9223 |
| M4 collaborative filtering (k=50) | 0.0021 | 0.0097 | 0.0071 | 0.0015 | 0.0135 | 0.0083 | 1.2711 | 0.9203 |

k=50 is the best setting. It is best or tied on every metric except RMSE, where k=10 is slightly lower. The differences between the three settings are small. M4 ranks above the popularity baseline (NDCG@10 0.0050) but below M3 (0.0144) and M5 (0.0126). Its RMSE (1.2711) is slightly lower than the best baseline (smoothed item average, 1.2717) but higher than M5 (1.2167). See docs/collaborative-filtering.md.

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

The hybrid's weights were tuned and scored on the same validation set, so this number
is a little optimistic. The R1 test table at the top of this file is the unbiased result.

## NBD-57 - H2 cold-start results (simulated new users)

3,000 validation users with at least 3 training ratings and a liked validation
item. Their training ratings were removed before training. The hybrid (M5, M3 and
M4 trained; M1 used only through the demographic list) gets only the first k
training ratings (by time) through recommend_for_new_user(). The demographic weight
was chosen on one half of the users: 0.25 and 0.5 tied (0.0072), and a tie picks the
smaller weight, so the "With M1" columns use 0.25. The hybrid's default stays 0.5.
Scored on the other 1,500 users, on their validation ratings.

| Known ratings | Precision@10 | Recall@10 | NDCG@10 | With M1: Precision@10 | Recall@10 | NDCG@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 (no ratings) | 0.0010 | 0.0086 | 0.0043 | 0.0009 | 0.0079 | 0.0041 |
| 1 | 0.0013 | 0.0126 | 0.0067 | 0.0015 | 0.0139 | 0.0068 |
| 3 | 0.0019 | 0.0187 | 0.0102 | 0.0021 | 0.0197 | 0.0100 |

The first columns are the hybrid without the demographic list, the last three with it.
M1 adds nothing measurable (the demographics are artificial).

New items: 12,864 of 108,733 items (11.8%) have no ratings in this run, and
M3 found similar items for all 200 sampled ones. See docs/cold-start-note.md.
