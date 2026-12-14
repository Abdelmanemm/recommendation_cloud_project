# RecoMart: a hybrid recommender web app in the cloud

**Final report of the Recommendation & Cloud project** · 14 December 2026


**Courses:** Recommender Systems and Cloud Computing (one shared project)

**Live demo:** <https://recomart.azteac.com>

**Code:** <https://github.com/Abdelmanemm/recommendation_cloud_project>

**Dataset:** Amazon Reviews 2023, Grocery and Gourmet Food (Hou et al., 2024)

**Team:** see Appendix A for who did what.

**Summary.** RecoMart is an online grocery shop that recommends products. It
uses five recommendation approaches (demographic, knowledge-based,
content-based, collaborative filtering and matrix factorization), and one
hybrid that mixes them. It also handles new users and new items. The app runs
as five Docker containers (website, API, database and two jobs) on an Ubuntu
server on AWS. On the test set, the hybrid is the best model on every ranking
metric: its NDCG@10 is 0.0148, about 16% higher than the best single model
and about 3 times the popularity baseline. Matrix factorization gives the best
rating predictions (RMSE 1.2919).

# 1. The dataset

## What it is and why we chose it

We use the **Grocery and Gourmet Food** category of **Amazon Reviews 2023**,
published by the McAuley Lab at UC San Diego (Hou et al., 2024). We use two
files:

| File | What it holds | Size |
|---|---|---:|
| `Grocery_and_Gourmet_Food.5core.csv` | Ratings: `user_id, parent_asin, rating, timestamp`. "5-core" means every user and every item has at least 5 ratings. | 229 MB |
| `meta_Grocery_and_Gourmet_Food.jsonl` | Item details: title, description, features, categories, price, store (brand), and more. | 1.4 GB |

We chose it for four reasons:

- **It has both ratings and item text.** Collaborative models need ratings,
  and the content-based and knowledge-based models need titles, categories,
  brands and prices. One dataset serves all five approaches.
- **It is real shop data.** Groceries are bought again and again, so a shop
  that recommends them makes sense, and the results are easy to show.
- **It has the right size.** It is big enough to be realistic but can be
  sampled down to run on a laptop and a small server.
- **It is recent and well documented**, with a paper to cite and fixed
  download files.

## What the full data looks like

We first explored the full 5-core file (task D1):

| Question | Result |
|---|---|
| Size | 404,760 users, 132,865 items, 3,948,741 ratings |
| Data quality | No missing values, no duplicates, no repeated user-item pairs |
| Time range | August 2000 to September 2023 |
| Rating spread | 1★ 7.5%, 2★ 4.4%, 3★ 7.1%, 4★ 11.1%, 5★ 69.8% (average 4.31) |
| Sparsity | Only 0.0073% of the 53.8 billion possible user-item pairs have a rating |
| Ratings per user | Median 7, mean 9.8, maximum 1,369 |
| Ratings per item | Median 12, mean 29.7, maximum 7,080 |
| Popularity | The top 1% of items hold 21.9% of all ratings |
| Item details | Title 100%, brand 99.2%, category 99.7%, description 68.1%, price 49.9% |

These findings shaped the project. Ratings lean heavily to 5 stars, so a model
that always predicts about 4.3 already has a low rating error. We therefore
measure **ranking quality** (precision, recall and NDCG), not only rating
error, and always compare with a popularity baseline. The data is very sparse,
so models that use item text and hybrids should help. Price is missing for
half the items, so the models rely on text, not price.

## The sample we used

The full data is too big for our server, so we took a sample (task D2):

- A **random 15% of users** with a fixed seed (42), and all their ratings.
- The result: **60,714 users, 108,733 items and 588,705 ratings.**
- Rows with a missing user, item or rating, and duplicate ratings, were
  removed (none were found).
- 13 items without a title were removed, together with their ratings.
- Users and items were renumbered from 1. The old ids are kept in two id-map
  files.
- Item details (title, category, price, brand, description) were joined to the
  items table. Missing values stay empty; they are never replaced with zero.

Sampling users keeps each user's full history, but it breaks the 5-core
property for items: in the sample an item has only about 5.4 ratings on
average. This makes every model's job harder (see section 8).

**Fake demographics.** The dataset has no age, gender or city, but the
demographic model needs them. A script (task D4) gives every dataset user an
**artificial** age group (`18-24`, `25-34`, `35-44`, `45+`), gender and one of
ten Egyptian cities, with a fixed seed. Every such row has
`is_synthetic = TRUE`. People who sign up in the app give real values and are
stored with `is_synthetic = FALSE`. Results of the demographic model show that
the method works, not real-world behaviour.

## How we split it

For each user, ratings are sorted by time (task D3). The oldest go to
**train**, the next ~10% to **validation** and the newest ~10% to **test**.
Users with 3 or more ratings always get at least one rating in validation and
one in test.

| Set | Ratings | Share | Used for |
|---|---:|---:|---|
| Train | 438,943 | 74.6% | Fitting the models |
| Validation | 74,881 | 12.7% | Choosing settings and weights |
| Test | 74,881 | 12.7% | The final scores, used **once** (R1) |

Splitting by time means we always predict a user's future from their past,
as a real shop would. Every validation and test user also has train ratings.
About 10,950 items in validation or test never appear in train; these are
"new items" for the models.

## Licence and citation

The dataset pages give **no explicit licence**: the website says only
"Copyright © 2024, McAuley Lab", and the Hugging Face card has no licence
field. The paper is licensed CC BY 4.0, which covers the paper, not
necessarily the data. The reviews come from Amazon, and Amazon and the
reviewers keep their rights. Our rules were: use the data only for this
non-commercial college project, never share the files again (we share the
download script instead), show no personal reviewer details, and cite the
authors.

The data never enters Git. `data/download_data.py` downloads it from a fixed
Hugging Face revision (`2b6d039`) and checks each file against a fixed SHA-256
hash, so everyone gets the same files.

> Hou, Y., Li, J., He, Z., Yan, A., Chen, X., and McAuley, J. (2024).
> *Bridging Language and Items for Retrieval and Recommendation.*
> arXiv:2403.03952.

# 2. System design

## Architecture

![Architecture: browser, Cloudflare, then on the EC2 server the web, api and db containers, the models and pgdata volumes, and the trainer and loader jobs](figures/architecture.png)

*Figure 1. The parts of the system and how they talk to each other.*

The system has five parts, each in its own Docker container:

| Part | Technology | What it does |
|---|---|---|
| **web** | Nginx | The only way in from outside. Serves the website (React, built into the image) and passes `/api/...` on to the API. |
| **api** | Python, FastAPI | Accounts, items, ratings and recommendations. Loads the trained models from the `models` volume. |
| **db** | PostgreSQL 16 | Users, items, ratings, demographics and accounts. |
| **trainer** (job) | Python, NumPy, SciPy, scikit-learn | Reads the ratings from the database, trains every model and saves a new model version. |
| **loader** (job) | Python, pandas | Loads the clean Parquet files into the database, once. |

A request goes like this: the browser asks Nginx for a page; the page calls
`/api/recommendations`; Nginx passes it to the API; the API reads the user's
ratings from the database, asks the models in memory, and returns labelled
rows of items, each with a short reason.

**Models are trained offline and served online.** The trainer writes each
model version to its own folder and then switches a `CURRENT` pointer in one
step. A version goes live only when every model in it was trained and saved;
if training fails, the old version stays live. The API checks `CURRENT` every
30 seconds and loads a new version in the background, **without a restart**.
Running requests keep the models they started with.

**New ratings count straight away.** A new account's ratings are read from the
database on every request. Matrix factorization "folds in" a new user from
their ratings without retraining (section 4), so a new user's recommendations
change as soon as they rate an item.

## Model interface

All models follow one interface (task T3, `recommender/base.py`), so the API
and the evaluation tool can use any model without special cases:

```python
fit(train_data)                                  # required
recommend(user_id, n=10, exclude_seen=True)      # required
predict(user_id, item_id) -> float               # optional: rating models
recommend_by_filters(filters, n=10)              # optional: M2
similar_items(item_id, n=10)                     # optional: M3
```

Each result is a `Recommendation(item_id, score, reason)`. The **reason** is a
short sentence the website shows under the item, for example "Similar to
items you rated highly". Other rules: an unknown user gets an empty list (the
cold-start layer then takes over), results have no duplicates, they are
deterministic, and `predict` returns the global average for an unknown user
or item so the scores never crash.

## Data tables

| Table | Key | Columns |
|---|---|---|
| `users` | `user_id` | |
| `user_demographics` | `user_id` | `age_group`, `gender`, `city`, `is_synthetic` |
| `items` | `item_id` | `title`, `category`, `price`, `brand`, `description` |
| `ratings` | `(user_id, item_id)` | `rating` (1 to 5), `time` (Unix ms) |
| `app_accounts` | `user_id` | `email` (unique), `password_hash` (Argon2) |
| `item_stats` | `item_id` | `rating_count`, `rating_sum` |

- The first four tables hold the dataset and follow the interface spec. The
  view `users_with_demographics` joins `users` and `user_demographics` for the
  models.
- `app_accounts` is added for sign-up and login. A sign-up creates the user,
  the account and the demographics in one transaction. App user ids start at
  1,000,000,000, so they never clash with dataset ids. The same holds for
  items added by an admin.
- `item_stats` keeps each item's rating count and sum. Database triggers on
  `ratings` keep it up to date, so the item lists ("most rated", average
  stars) need no slow `GROUP BY` over 590,000 ratings.
- The schema is created by SQL files in `docker/postgres/init/` the first time
  the database starts.

## API

The website talks to one FastAPI app. The main endpoints:

| Endpoint | What it does |
|---|---|
| `POST /register`, `POST /login`, `GET /me` | Accounts. Login returns a signed token that lasts one hour. |
| `GET /items`, `GET /items/{id}`, `GET /filters` | Browse and search the catalogue, with filters, sorting and pages. |
| `PUT /items/{id}/rating` | Rate an item from 1 to 5. |
| `GET /recommendations` | The labelled rows of the home page (section 3). |
| `GET /similar/{id}` | Similar items for a product page (M3). |
| `POST /help-me-choose` | Best items for a category, brand and price range (M2). |
| `POST /admin/items` | Add a new product (admin accounts only). |
| `GET /health` | Database and model status, used by the Docker health check. |

If no models are trained yet, every endpoint still works and answers from the
database with the most-rated items.

# 3. The five approaches

Each approach has its own place in the app. The table gives the overview, and
the sections below explain how each one works and why it is used where it is.

| Approach | Where in the app | Shown as |
|---|---|---|
| M1 Demographic | Home page row; hybrid for new users | "Popular with people like you" |
| M2 Knowledge-based | "Help Me Choose" window | "Matches your choices" |
| M3 Content-based | "Similar items" on each product page; hybrid | "Similar to this item", "Similar to items you rated highly" |
| M4 Collaborative filtering | Home page row | "People with similar taste also liked" |
| M5 Matrix factorization | Home page row; hybrid; rating predictions | "Picked for you based on your taste" |
| Hybrid (H1) | First home page row | "Recommended for you" |
| Popularity baseline | Home page row for everyone, guests included | "Trending right now" |

All validation numbers below were measured with the same evaluation tool (E1,
section 6) on the same split: 438,943 training ratings and 74,881 validation
ratings, with ranking metrics over 49,174 users.

## M1 · Demographic: "Popular with people like you"

**How it works.** Users are put in groups by their profile (age group,
gender, city, or a mix). Within a group, items are ranked by how many group
members rated them, then by the group's mean rating. A group must have at
least 20 users, and an item at least 5 ratings in the group. If a group is too
small, the model tries a broader group with fewer fields, then fills any
remaining places with overall popularity. Items the user has already rated
are left out.

**Choosing the grouping.** We tried all seven combinations of age group,
gender and city on the validation set. Gender alone scored best (NDCG@10
0.005072), effectively level with the popularity baseline (0.005049). More
fields made the groups smaller and the scores lower (all three fields:
0.004275). This is what we expected: the demographics are random, so they
carry no taste signal.

**Where it is used and why.** It is the home page row "Popular with people
like you", and part of the hybrid for users with few or no ratings. It is the
only approach that needs **no ratings at all, only a profile**, so it gives a
newly registered user something personal-looking from the first second. With
real demographics it could also find real group tastes.

## M2 · Knowledge-based: "Help Me Choose"

**How it works.** The user states what they want: a category, a brand, and a
price range. All fields are optional. The model keeps the items that match
every given filter (the category may be any level of the category path, so
"Coffee" matches "Grocery & Gourmet Food > Beverages > Coffee") and ranks
them by a **smoothed average rating**:

$$\text{score} = \frac{\text{sum of ratings} + 10 \times \text{global mean}}{\text{number of ratings} + 10}$$

The smoothing stops an item with a single 5-star rating from beating an item
with hundreds of 4.6-star ratings.

**Where it is used and why.** It powers the "Help Me Choose" window. Here the
user tells us their needs directly, which matters most when we know nothing
about them: a guest, a new user, or someone shopping for something new. It
needs no history and is fully explainable ("Matches your choices").

**Why it has no score in section 6.** It answers "which items match these
filters", not "what should this user buy next", so the ranking metrics on the
test set do not apply to it.

## M3 · Content-based: "Similar items"

**How it works.** Each item is described by its text: title, category, brand
and description. The text is lowercased and cleaned, then turned into numbers
with **TF-IDF** (single words and word pairs, the title counted twice, common
English words ignored). Two items are similar when their vectors point the
same way (**cosine similarity**). `similar_items(item)` returns the closest
items. `recommend(user)` averages the vectors of the items the user rated 4 or
5 stars, and returns the closest items the user has not seen.

**Manual check.** For 10 random items, the 5 similar items made sense in 9
cases. For example, *Matteo's Irish Cream coffee syrup* returned other Irish
cream coffee syrups from other brands. The model leans on brand names and
often returns the same product in another pack size.

**Results (validation).** Precision@10 0.0029, Recall@10 0.0268, NDCG@10
0.0144: about 2.9 times the popularity baseline, and the best single model on
validation.

**Where it is used and why.** It is the "Similar items" box on every product
page, and half of the hybrid. It is the right tool there because it only needs
**item text**: it works for an item nobody has rated yet, including one an
admin added a minute ago. It is fast (about a millisecond per call) and easy
to explain.

## M4 · Collaborative filtering: "People with similar taste also liked"

**How it works.** This is **item-based** collaborative filtering. From the
training ratings we build a sparse user-item matrix and measure how similar
two items are by how the same users rated them (cosine similarity). To score
an item for a user, the model looks at the *k* most similar items the user has
already rated and combines those ratings, giving more weight to closer items.

**Choosing k.** We tried 10, 20 and 50 neighbours. k = 50 was best or tied on
every metric except RMSE; the differences were small.

**Results (validation, k = 50).** NDCG@10 0.0083 and RMSE 1.2711: better than
the baselines, but below M3 and M5.

**Where it is used and why.** It is its own home page row, "People with
similar taste also liked", for users the models were trained on. It finds
links between items that text cannot see (people who buy this coffee also buy
that creamer), and its reason is easy to understand. In the hybrid its weight
is 0, because it was the weakest learned model on validation; keeping it as a
separate row still gives the user more variety. (The weight search was done
before M4 was merged and not repeated with it; see section 8.) It cannot help a new user or a
new item, because both have no ratings to compare.

## M5 · Matrix factorization: "Picked for you"

**How it works.** Every user and every item gets 100 hidden "taste numbers".
When a user's and an item's numbers match well, the item is a good pick. The
model has two parts, because the two jobs pull the settings in opposite
directions:

- **Rating part** (explicit matrix factorization): predicted rating = global
  average + user bias + item bias + the match between the taste numbers. Used
  by `predict()`.
- **Ranking part** (implicit ALS): learns *which* items a user interacted
  with; higher ratings count more (confidence weight α = 10). Used by
  `recommend()`. Items with fewer than 5 training ratings are not recommended.

Both are trained with **alternating least squares** in NumPy: solve the user
numbers with the item numbers fixed, then the other way round, 5 times. Each
step is an exact solve, so there is no learning rate to tune.

**Why two parts.** Our first version used one model for both jobs. Its rating
error was good, but its top-10 lists were useless (NDCG@10 0.0000): items with
one or two 5-star ratings got a huge bias and filled every list. Fixing that
made the rating error worse. Splitting the jobs fixed both.

**Tuning.** We searched 16 settings for the ranking part (50 or 100 factors,
α 10 or 40, regularization 0.1 or 1.0, minimum item ratings 0 or 5). 100
factors and α = 10 were best; the best and our chosen setting scored the same
on all validation users.

**Results (validation).** NDCG@10 0.0126 (2.5 times the popularity baseline)
and RMSE 1.2167, the lowest rating error of all models.

**Where it is used and why.** It is the home page row "Picked for you based on
your taste", half of the hybrid, and the source of all rating predictions. It
learns each user's taste from all their ratings at once. It also has a
**fold-in**: for a user who was not in the training data, we solve one small
least-squares problem against the item numbers we already have. That takes
milliseconds and needs no retraining, so a new account that rates a few items
gets "Picked for you" immediately.

# 4. Hybrid strategy and cold start

## The hybrid (H1): "Recommended for you"

The hybrid combines the approaches into the first row of the home page. Which
approaches it uses depends on how many ratings the user has:

| Ratings of the user | Approaches mixed (weight) |
|---|---|
| 0 | M1 demographic (1.0), popularity (0.5) |
| 1 to 4 | M3 content-based (1.0), M1 demographic (0.5), popularity (0.5) |
| 5 or more | M5 matrix factorization (1.0), M3 content-based (1.0), M4 collaborative (0.0) |

**How the mix works.** Each approach returns its own ranked list of 100
items. Their scores are on different scales (a cosine similarity, a dot
product, a count), so they cannot be added directly. Instead each list is
scored **by position**: the item at position *r* gets 1 / (10 + *r*). Each
list is multiplied by its weight and the results are added. The items with
the highest total win. Each item keeps the **reason of the approach that
contributed most** to it, so the website can say why it is there.

**Tuning.** We searched the weights of the "5 or more" tier on 3,000
validation users and compared scaling by position with min-max scaling.
Position scaling won (NDCG@10 0.0145 against 0.0134). The best weights give
M5 and M3 the same weight. M4 was merged after this search and was the weakest
learned model on validation (NDCG@10 0.0083), so its weight was left at 0 and
the search was not run again with it. The two
cold tiers cannot be tuned on validation, because every validation user has at
least 5 training ratings; they are starting values that the cold-start test
checks.

**Why mixing helps.** M5 and M3 make different mistakes: M5 knows what people
like you rated, M3 knows what looks like what you liked. On validation, the
hybrid scored NDCG@10 0.0165, about 15% higher than the best single model
(M3, 0.0144). The test set confirms it (section 6).

## Cold start (H2)

**New users.** A new account has no ratings in the trained models, so the
hybrid has a separate path for them. It mixes up to four lists: the M5
fold-in from the user's ratings (weight 1.0), items similar to the ones they
liked from M3 (1.0), the "popular with people like you" list from M1 (0.5) and
popular items (0.25). This works the moment the user rates something, with
no retraining.

**How we tested it.** The split has no separate group of new users, so we
simulated them. We took 3,000 validation users with at least 3 training
ratings and one liked validation item, **removed all their training ratings,
and trained the models without them**. Then we gave the hybrid only each
user's first *k* ratings (by time), for *k* = 0, 1 and 3, and scored the top
10 on their validation ratings. The M1 weight was chosen on one half of the
users and the results are reported on the other 1,500.

![Line chart: NDCG@10 rises from 0.0043 with 0 ratings to 0.0067 with 1 rating and 0.0102 with 3 ratings; the line with M1 is almost the same](figures/h2-cold-start.png)

*Figure 2. Cold start: NDCG@10 for simulated new users by the number of ratings they gave (1,500 users).*

| Known ratings | Precision@10 | Recall@10 | NDCG@10 | With M1: NDCG@10 |
|---|---:|---:|---:|---:|
| 0 | 0.0010 | 0.0086 | 0.0043 | 0.0041 |
| 1 | 0.0013 | 0.0126 | 0.0067 | 0.0068 |
| 3 | 0.0019 | 0.0187 | 0.0102 | 0.0100 |

- **The first ratings help a lot.** One rating raises NDCG@10 by about 55%
  over popular items, and three ratings by about 2.4 times. Three ratings
  already give about two thirds of the score of a user with a full history
  (0.0165).
- **The demographic list adds nothing measurable** (differences under 0.0003,
  inside the noise), because the demographics are artificial. We keep it in
  the app with weight 0.5 so a new user sees the feature, but we do not claim
  it improves the results.

**New items.** In this run, 12,864 of the 108,733 items (11.8%) have no
training ratings, and 9.7% of the validation ratings are for them. M5 and M4
can never recommend such items. M3 only needs text: for a random sample of 200
of them it found similar items every time. So a new item reaches users through
the content part: someone who liked a similar item sees it. In the app, an
item an admin has just added shows similar items from its category until the
next retrain, after which M3 knows it.

**In the app.** A guest sees "Trending right now". A new account sees
"Recommended for you" (demographic group and popular items) and "Popular with
people like you". After rating a few items, "Recommended for you" changes and
"Picked for you based on your taste" appears at once (Figures 5 and 6).

# 5. Docker and deployment

## Containers

The whole app is described by one file, `docker-compose.yml`, which runs the
same way on a laptop and on the server.

| Service | Image | Notes |
|---|---|---|
| `db` | `postgres:16` | Data in the `pgdata` volume. Port open on `127.0.0.1` only. |
| `api` | `docker/Dockerfile.api` | Not published; reached only through `web`. Runs as a normal user, not root. One worker, because each worker loads its own copy of the models (several hundred MB). |
| `web` | `docker/Dockerfile.web` | Two stages: Node builds the React site, then Nginx serves it. Port 80. |
| `loader` | `docker/Dockerfile.loader` | Job: loads the Parquet files. Safe to run again. |
| `trainer` | `docker/Dockerfile.trainer` | Job: trains the models into the `models` volume. |

- **Health checks.** Every running service has one (the API uses `/health`),
  and `docker compose up --wait` returns only when all are healthy.
- **Restart policy** `unless-stopped`: the containers come back after a crash
  or a server reboot.
- **Volumes** keep the database and the models across restarts and rebuilds.
  Only `docker compose down -v` deletes them.
- **Secrets** live in a `.env` file that is never committed. Compose refuses
  to start without `AUTH_SECRET_KEY` and `POSTGRES_PASSWORD`.
- **Logs** are rotated: at most 3 files of 10 MB per container.
- **Trainer threads are capped** (`TRAINER_THREADS=2`). NumPy otherwise starts
  one thread per CPU, which made training slower: M5 took 568 s with all 16
  cores of a laptop and 157 s with 2 threads.

## Build and run steps

From an empty machine with Docker and Compose v2 (task O4, tested from a fresh
clone on 13 Dec 2026):

```bash
git clone https://github.com/Abdelmanemm/recommendation_cloud_project.git
cd recommendation_cloud_project

# 1. The clean data: copy it from the project server (45 MB), or build it
#    from the raw dataset with data/download_data.py and the cleaning notebook
scp 'ubuntu@16.170.130.161:/srv/rec-cloud/data/clean/*' data/clean/

# 2. Settings: copy the example and set AUTH_SECRET_KEY
cp .env.example .env

# 3. Build and start db, api and web (about 3 minutes the first time)
docker compose up -d --build --wait

# 4. Load the data (about 20 seconds) and train the models (3.5 to 5 minutes)
docker compose run --rm loader
docker compose run --rm trainer
```

The website is then at `http://localhost` and the interactive API docs at
`http://localhost/api/docs`. Within 30 seconds of training, `/api/health`
lists the six trained models. To retrain later, run the trainer again while
the app runs: the API switches to the new models without a restart. The full
guide, with every setting and a table of common problems, is `docs/run.md`.

## The server

| What | Value |
|---|---|
| Provider and region | AWS EC2, `eu-north-1` (Stockholm) |
| Instance | `m7i-flex.large`: 2 vCPU, 8 GB memory, 30 GB SSD, 2 GB swap |
| System | Ubuntu Server 24.04 LTS, Docker Engine, Docker Compose v2 |
| Address | Elastic IP `16.170.130.161` (does not change on restart) |
| Public URL | <https://recomart.azteac.com> |
| Cost | About $22 of the $100 credit for 9 days |

**How it was built.** We launched the instance with an SSH key pair (no
passwords) and a security group as a cloud firewall. A script,
`deploy/setup_server.sh`, then installs security updates, adds swap, installs
Docker from Docker's own repository, starts it on boot, and checks it with
`hello-world`. The script is idempotent: running it twice is safe. The app was
then deployed with exactly the steps above, using a server `.env` with new
passwords.

**HTTPS.** The domain is served through **Cloudflare**, which gives the
browser HTTPS and forwards requests to the server's port 80. We added this
because some home internet providers in Egypt intercept plain `http://`
traffic and show their own page instead of ours. Only the web container is
reachable from outside; the API and the database are not.

# 6. Evaluation results

## How we measured

One tool (task E1, `recommender/evaluation.py`) scores every model in the
same way:

- An item counts as **liked** when the user rated it 4 or 5.
- **Precision@K**: liked items in the top K, divided by K.
- **Recall@K**: liked items in the top K, divided by all the user's liked items.
- **NDCG@K**: like recall, but a hit near the top counts more than one lower down.
- **RMSE** and **MAE**: rating error, for models that predict stars.
- K = 5 and 10. Items the user rated in training are never recommended.
  Ranking metrics are averaged over users with at least one liked item.

**The rule for the final run (task R1).** All settings and weights were
chosen on validation. For the final scores, every model was refitted on train
and validation together (513,824 ratings) and scored **once** on the test set
(47,655 users with a liked item). Nothing was tuned on test.

## Results on the test set

| Model | P@5 | R@5 | NDCG@5 | P@10 | R@10 | NDCG@10 | RMSE | MAE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Popularity | 0.0011 | 0.0050 | 0.0033 | 0.0011 | 0.0100 | 0.0050 | – | – |
| Global average rating | 0.0011 | 0.0050 | 0.0033 | 0.0011 | 0.0100 | 0.0050 | 1.3801 | 1.0521 |
| Smoothed item average | 0.0011 | 0.0050 | 0.0033 | 0.0011 | 0.0100 | 0.0050 | 1.3587 | 1.0190 |
| M1 demographic | 0.0012 | 0.0054 | 0.0034 | 0.0011 | 0.0100 | 0.0049 | – | – |
| M3 content-based | 0.0032 | 0.0150 | 0.0098 | 0.0025 | 0.0237 | 0.0127 | – | – |
| M4 collaborative | 0.0022 | 0.0097 | 0.0072 | 0.0015 | 0.0138 | 0.0085 | 1.3563 | 0.9886 |
| M5 matrix factorization | 0.0031 | 0.0140 | 0.0098 | 0.0023 | 0.0207 | 0.0120 | **1.2919** | **0.9141** |
| **H1 hybrid** | **0.0038** | **0.0176** | **0.0118** | **0.0030** | **0.0269** | **0.0148** | **1.2919** | **0.9141** |

M2 is not in the table: it answers filter questions, not "what for this
user". The two rating baselines rank items by popularity, so their ranking
scores equal the popularity baseline. The hybrid takes its rating predictions
from M5, so the two share RMSE and MAE.

![Bar chart of NDCG@10 on the test set: hybrid 0.0148, M3 0.0127, M5 0.0120, M4 0.0085, baselines and M1 about 0.005](figures/r1-ndcg10.png)

*Figure 3. NDCG@10 on the test set. Grey: baselines. Purple: the approaches and the hybrid.*

## Analysis

- **The hybrid is the best model on every ranking metric.** Its NDCG@10
  (0.0148) is about 16% higher than the best single model (M3, 0.0127), 23%
  higher than M5 (0.0120) and about 3 times the popularity baseline. This
  confirms the validation result (0.0165 against 0.0144), so the hybrid's gain
  is not an artefact of tuning on validation.
- **Content and taste complement each other.** M3 and M5 are close on their
  own; mixed, they beat both. Each finds hits the other misses.
- **M5 is the best rating predictor** (RMSE 1.2919 and MAE 0.9141, against
  1.3587 and 1.0190 for the best baseline). A low rating error did not mean
  good lists: our first M5 had a good RMSE and an NDCG of zero. This is why we
  report ranking metrics first.
- **M4 is the weakest learned model** on ranking (0.0085). Item-based
  neighbours need items with many ratings, and our sample has about 5 per
  item.
- **M1 does not beat popularity** (0.0049 against 0.0050). The demographics
  are artificial and carry no taste signal, so this is the expected result.
- **The absolute numbers are small.** With 108,733 items and about one liked
  test item per user, finding that one item in a top 10 is hard. Popularity
  gets 0.0011 precision@10; the hybrid gets almost 3 times that. Compare models
  inside this table.
- **Test ratings are harder than validation ratings**: the global average has
  RMSE 1.3801 on test and 1.2903 on validation. The test ratings are the
  newest, and tastes drift over time.

# 7. Screenshots of the running app

All screenshots were taken from the live demo at <https://recomart.azteac.com>
on 14 December 2026. The app screens were designed and built in task F1 and
connected to the real API in task F2.

![RecoMart home page for a guest](screenshots/01-guest-home.png)

*Figure 4. Home page for a guest. Without an account the app shows "Trending right now" (popularity) and asks the visitor to sign up.*

![Home page of a new account with no ratings](screenshots/04-new-user-cold-start.png)

*Figure 5. A new account with 0 ratings (cold start). "Recommended for you" comes from the hybrid's new-user path (demographic group and popular items); the items carry the reason "Popular with people like you" (M1).*

![Home page after rating five coffee items](screenshots/05-after-five-ratings.png)

*Figure 6. The same account after rating five coffee products with 5 stars, with no retraining. The hybrid now mixes the M5 fold-in ("Picked for you based on your taste") and M3 ("Similar to items you rated highly"), and a "Picked for you" row appears.*

![Product details window with the rating stars](screenshots/07-product-similar.png)

*Figure 7. A product page: details, the reason it was recommended, and the stars to rate it.*

![Similar items on the product page](screenshots/08-product-similar-more.png)

*Figure 8. "Similar items" on the same product page, from the content-based model (M3): other single-serve pods of the same brand and of similar products.*

![Help Me Choose results for coffee under 20 dollars](screenshots/09-help-me-choose.png)

*Figure 9. "Help Me Choose" (M2): coffee up to $20, ranked by smoothed average rating, each with the reason "Matches your choices".*

![Find Your Products with a search for green tea](screenshots/03-browse-search.png)

*Figure 10. "Find Your Products": search, category, brand and price filters, and sorting over the whole catalogue.*

# 8. Limits and what we would improve

## Limits

- **Artificial demographics.** Age group, gender and city are random for
  dataset users, so M1 cannot beat popularity and its tests say nothing about
  real groups. Real users who sign up give real values, but there are too few
  of them to learn from.
- **A thin sample.** Sampling 15% of users leaves about 5.4 ratings per item.
  This hurts the rating-based models most (M4 and M5), and makes all absolute
  scores small and noisy. The cold-start numbers rest on 1,500 users, so only
  large differences are reliable.
- **One liked item per test user**, on average. Metrics move in the fourth
  decimal place, and small differences between settings are inside the noise.
- **M4 is not tuned into the hybrid.** The weight search ran before M4 was
  merged and was not repeated, so M4's weight of 0 is a choice based on its
  low validation score, not a searched value.
- **M4 has no fold-in.** A new account gets "People with similar taste also
  liked" only after the next retrain, and M4 is not part of the hybrid.
- **No images.** The dataset has image links, but we did not use them; the
  app shows an icon per category.
- **Offline retraining.** New ratings change the M5 fold-in at once, but the
  item factors and M3's vocabulary change only when someone runs the trainer.
  On the 2-vCPU server a retrain uses both CPUs for about 5 minutes and slows
  the API.
- **A small single server.** One API worker, one database and no backups. If
  the server fails, the demo is down until it is rebuilt from the guide.
- **HTTPS ends at Cloudflare.** The link from Cloudflare to the server is
  plain HTTP on port 80.
- **The dataset has no clear licence**, so the app is only for this
  non-commercial course project.

## What we would improve

1. **Better models.** Replace TF-IDF with sentence embeddings, so that "decaf
   espresso" and "coffee without caffeine" match. Group near-duplicate
   listings (same product, other pack size) so lists have more variety. Add
   time to the models, since tastes drift and the newest ratings were the
   hardest to predict.
2. **Learn the hybrid weights per user group** instead of three fixed tiers,
   and tune the cold tiers on real new users once there are enough.
3. **Use more of the data.** Train on all 404,760 users on a larger machine,
   so items have about 30 ratings each, which should help M4 and M5 most.
4. **Measure more than accuracy**: coverage (how much of the catalogue we ever
   recommend), diversity within a list, and novelty, and run an A/B test with
   real users.
5. **Retrain on a schedule** (for example every night) in a separate job
   machine, so the API keeps both CPUs.
6. **Make the deployment sturdier**: nightly database backups to object
   storage (S3), HTTPS all the way to the server (Cloudflare origin
   certificate in "Full (strict)" mode), monitoring with alerts, and a CI
   pipeline that runs the tests and deploys each merge.
7. **Scale out when needed**: several API workers sharing models through
   memory-mapped files, a managed PostgreSQL service, and a cache for the
   home page rows.

# Appendix A: who did what

Each task was a Linear issue with one owner, done on its own branch and merged
through a reviewed pull request.

| Area | Tasks | Owner |
|---|---|---|
| Repository, dataset download script, task board | T1, T4, T2 | Abdelmanem |
| Model interface and data tables | T3 | Mohamed Mahmoud |
| Data exploration, cleaning and sample, split | D1, D2, D3 | Ismail Elfeki |
| Fake demographics, loading into PostgreSQL | D4, D5 | ab |
| Evaluation tool | E1 | Mohamed Mahmoud |
| Baselines | E2 | Dalia |
| M1 demographic, M2 knowledge-based | M1, M2 | Dalia |
| M3 content-based, M4 collaborative filtering | M3, M4 | Ismail Elfeki |
| M5 matrix factorization | M5 | Mohamed Mahmoud |
| Hybrid, cold start, final evaluation | H1, H2, R1 | Mohamed Mahmoud |
| Database design, registration and login | B1 | Dalia |
| API | B2 | Abdelmanem |
| Trainer and model loading | B3 | Omar Semida |
| App screens | F1 | Mahmoud Abozid |
| Connecting the screens to the API | F2 | Abdelmanem |
| Server, Docker Compose, deployment, run guide | O2, O1, O3, O4 | Abdelmanem |
| This report | R2 | Abdelmanem |

# Appendix B: references

- Hou, Y., Li, J., He, Z., Yan, A., Chen, X., and McAuley, J. (2024).
  *Bridging Language and Items for Retrieval and Recommendation.*
  arXiv:2403.03952. Dataset: <https://amazon-reviews-2023.github.io/>.
- Hu, Y., Koren, Y., and Volinsky, C. (2008). *Collaborative Filtering for
  Implicit Feedback Datasets.* IEEE ICDM. (The implicit ALS of M5.)
- Koren, Y., Bell, R., and Volinsky, C. (2009). *Matrix Factorization
  Techniques for Recommender Systems.* IEEE Computer 42(8). (The rating part
  of M5.)
- Sarwar, B., Karypis, G., Konstan, J., and Riedl, J. (2001). *Item-Based
  Collaborative Filtering Recommendation Algorithms.* WWW. (M4.)
- Järvelin, K., and Kekäläinen, J. (2002). *Cumulated Gain-Based Evaluation
  of IR Techniques.* ACM TOIS 20(4). (NDCG.)
- Project documentation in the repository: `docs/results.md`,
  `docs/run.md`, `docs/docker.md`, `docs/server.md`, `docs/api.md`, and the
  model notes in `docs/`.
