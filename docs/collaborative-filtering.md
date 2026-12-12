# NBD-49 — M4 collaborative filtering note

This model is item-based. From the training ratings it builds a sparse user-item matrix, then measures how similar items are using cosine similarity, based on how users rated them. To predict a user's rating for an item, it looks at the most similar items that the user has already rated and combines those ratings, giving more weight to closer items. Recommendations are the unseen items that rank highest for that user.

## Strengths

It needs only ratings, with no item descriptions or categories. Its recommendations are easy to explain ("because you liked X"), and it can find links between items that text would miss.

## Cold start

A new item with no ratings has no similarity to other items, so it cannot be recommended this way. A new user with no ratings gives the model nothing to compare. Items with very few ratings also have unreliable similarities. A popularity or content-based model, or a hybrid, can cover these cases.

## Results

We tested 10, 20 and 50 neighbours on the validation set (49,174 users). We chose k=50, with precision@10 of 0.0015, recall@10 of 0.0135, NDCG@10 of 0.0083, RMSE of 1.2711 and MAE of 0.9203. The differences between the three settings were small.
