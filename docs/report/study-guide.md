# Study guide for the individual questions (R4)

This guide is for the questions each of us gets after the demo. Any part of
the project can come up, including parts you did not build. Every answer here
comes from the final report, `docs/report/report.md`. The section number is in
brackets, so you can check the full text.

How to use it:

1. Read the whole report once (about 20 minutes).
2. Learn the 2-minute flow below until you can say it without notes.
3. Prepare the 1-minute talk for your own part (template below).
4. Do the mock session at the end: 3 questions each, about parts that are
   not yours.

---

## 1. The whole project in 2 minutes

Say this in your own words. The numbers in bold are the ones worth knowing
by heart.

> **What it is.** RecoMart is an online grocery shop that recommends
> products. It uses five recommendation approaches and one hybrid that mixes
> them, and it runs in Docker on an AWS server.
>
> **Data (1).** Amazon Reviews 2023, Grocery and Gourmet Food, the 5-core
> file: every user and item has at least 5 ratings. It is too big for our
> server, so we took a random **15% of users**: **60,714 users, 108,733 items,
> 588,705 ratings**. The dataset has no age, gender or city, so we generated
> fake ones for the demographic model.
>
> **Split (1).** For each user, ratings are sorted by time: oldest to train,
> next ~10% to validation, newest ~10% to test. We predict the future from the
> past, like a real shop.
>
> **Five models (3).** M1 demographic: popular in your group. M2
> knowledge-based: "Help Me Choose" by category, brand and price. M3
> content-based: TF-IDF on item text, cosine similarity. M4 item-based
> collaborative filtering. M5 matrix factorization with ALS, with a rating
> part and a ranking part.
>
> **Hybrid and cold start (4).** The hybrid mixes the lists by position,
> 1 / (10 + r), with weights that depend on how many ratings the user has. A
> new user gets demographic and popular items first; after a few ratings, M5
> "folds in" the user with no retraining. A new item reaches users through M3,
> which needs only text.
>
> **API and Docker (2, 5).** Five containers: web (Nginx and React), api
> (FastAPI), db (PostgreSQL), and two jobs, loader and trainer. The trainer
> writes a new model version and switches a `CURRENT` pointer; the API picks
> it up within 30 seconds, without a restart.
>
> **Server (5).** AWS EC2 in Stockholm, 2 vCPU and 8 GB, Ubuntu 24.04, behind
> Cloudflare at recomart.azteac.com.
>
> **Results (6).** On the test set the hybrid is best on every ranking metric:
> **NDCG@10 0.0148**, about **16%** above the best single model (M3, 0.0127)
> and about **3 times** popularity (0.0050). M5 has the best rating error,
> **RMSE 1.2919**.

---

## 2. Your own part in 1 minute

Fill in four lines for your part: **what it does, why we chose it, its weak
point, its number.** The table gives a starting point for each part.

| Part | What it does | Why this choice | Weak point | Number to remember |
|---|---|---|---|---|
| Data (D1 to D5) | Downloads, explores, samples, splits by time, adds demographics | Real shop data with both ratings and item text, so all five approaches can use it | 15% sample leaves about 5.4 ratings per item; demographics are fake | 60,714 users, 108,733 items, 588,705 ratings |
| M1 demographic | Ranks items by how many people in your group (gender, age group, city) rated them | Needs no ratings, only a profile | Demographics are random, so it cannot beat popularity | Test NDCG@10 0.0049 (popularity 0.0050) |
| M2 knowledge-based | Filters by category, brand, price; ranks by smoothed average rating | The user says what they want; works for guests and new users | Not personal; no ranking score possible | Smoothing adds 10 "virtual" ratings at the global mean |
| M3 content-based | TF-IDF on title, category, brand, description; cosine similarity | Needs only item text, so it works for brand-new items | Leans on brand names; returns the same product in another pack size | Test NDCG@10 0.0127, best single model |
| M4 collaborative filtering | Item-based: items are similar when the same users rated them alike; k = 50 neighbours | Finds links text cannot see (this coffee, that creamer) | Needs many ratings per item; no fold-in for new users | Test NDCG@10 0.0085, weakest learned model |
| M5 matrix factorization | 100 hidden "taste numbers" per user and item, trained with ALS; a rating part and a ranking part | Learns taste from all ratings at once; fold-in serves new users at once | First version had NDCG@10 0.0000 (rare items with high bias) | Test RMSE 1.2919, best rating predictor |
| Hybrid and cold start (H1, H2) | Mixes lists by position with weights by number of ratings; separate path for new accounts | M3 and M5 make different mistakes; scores on different scales can't be added | Cold tiers are starting values, not tuned; M4 weight not searched | Test NDCG@10 0.0148; 3 ratings give about 2/3 of a full user's score |
| Evaluation (E1, R1) | One tool scores all models: precision, recall, NDCG at 5 and 10; RMSE, MAE | Ranking metrics show list quality; RMSE alone misled us | One liked item per test user, so numbers are small and noisy | Hybrid is about 3 times popularity |
| Backend / API (B1 to B3) | FastAPI: accounts, items, ratings, recommendations, similar items, Help Me Choose, admin | One interface for all models; API keeps working with no models | One worker only, because each loads its own copy of the models | Token lasts 1 hour; passwords hashed with Argon2 |
| Frontend (F1, F2) | React site: home rows, product page, Help Me Choose, Find Your Products | Every approach has its own visible place with a reason | No product images, only category icons | Each item shows a "reason" sentence |
| Docker (O1, O4) | Five containers in one `docker-compose.yml`; health checks, volumes, restart policy | Same setup on a laptop and the server; anyone can run it from the guide | One API worker; retrain slows the server | Fresh clone to running app: about 3 min build, 3.5 to 5 min training |
| Server (O2, O3) | AWS EC2 m7i-flex.large, Ubuntu 24.04, Elastic IP, Cloudflare in front | Cheap, inside our credit; Cloudflare gives HTTPS and gets past ISP pages | Single server, no backups; HTTPS ends at Cloudflare | About $22 of the $100 credit for 9 days |

---

## 3. Answers to the practice questions

Short answers in simple words. If you can say the bold part, you can answer
the question.

### Data

**Why this dataset, and what does "5-core" mean? (1)**
It has **both ratings and item text**, so one dataset serves all five
approaches. It is real shop data, the right size to sample, recent and well
documented. "5-core" means **every user and every item has at least 5
ratings** in the file.

**Why a 15% sample of users, and what did it cost us? (1, 8)**
The full data (404,760 users, almost 4 million ratings) is **too big for our
server and laptops**. We sampled users, not ratings, so each sampled user
keeps their full history. The cost: items lost most of their ratings, **about
5.4 ratings per item** instead of about 30. This hurts M4 and M5 most and
makes all scores small and noisy.

**Why split by time and not at random? (1)**
A real shop **predicts a user's future from their past**. A random split
would let the model see ratings from after the moment it is predicting, which
makes results look better than they are. Validation and test are the newest
~10% each.

**The demographics are fake: why, and what does that mean for M1? (1, 3)**
The dataset has **no age, gender or city**, but M1 needs them. A script gave
every dataset user a random age group, gender and Egyptian city with a fixed
seed, marked `is_synthetic = TRUE`. So **M1 cannot find real group tastes**:
it scores the same as popularity (0.0049 vs 0.0050). Its results show the
method works, not real behaviour. Real sign-ups give real values
(`is_synthetic = FALSE`).

**What is the dataset's licence? (1)**
**No explicit licence.** The site says only "Copyright © 2024, McAuley Lab";
the paper is CC BY 4.0, but that covers the paper, not the data. So we use it
only for this non-commercial course project, never share the files (we share
the download script, which checks each file's SHA-256), show no reviewer
details, and cite the authors.

### Models

**How does each of M1 to M5 work, in one sentence each? Where is each used,
and why there? (3)**

- **M1 demographic:** most-rated items among users in your group (gender
  worked best). Home row "Popular with people like you" and the new-user
  hybrid, because it needs **only a profile, no ratings**.
- **M2 knowledge-based:** keeps items matching your category, brand and price,
  ranked by smoothed average rating. The "Help Me Choose" window, because
  **the user tells us what they want** when we know nothing about them.
- **M3 content-based:** TF-IDF vectors of item text, compared with cosine
  similarity. "Similar items" on every product page and half the hybrid,
  because it **needs only text**, so it works for new items.
- **M4 collaborative filtering:** items are similar when the same users rated
  them alike; a user's score for an item comes from their ratings of its 50
  nearest items. Home row "People with similar taste also liked", because it
  finds **links text cannot see**.
- **M5 matrix factorization:** 100 hidden taste numbers per user and item,
  learned with ALS. Home row "Picked for you", half the hybrid, and all rating
  predictions, because it **learns taste from all ratings at once** and can
  fold in new users.

**Why does M2 have no score in the results table? (3, 6)**
It answers **"which items match these filters"**, not "what should this user
buy next". The test set has no filter questions, so precision, recall and NDCG
do not apply.

**Why does M5 have two parts? What went wrong with one part? (3)**
Our first M5 used one model for both jobs. Its rating error was good but its
top-10 lists were useless, **NDCG@10 0.0000**: items with one or two 5-star
ratings got a huge bias and filled every list. Fixing that made the rating
error worse. So we split it: an **explicit rating part** for `predict()` and
an **implicit ALS ranking part** for `recommend()`.

**What is TF-IDF and cosine similarity? (3, M3)**
**TF-IDF** turns text into numbers: a word gets a high weight when it is
frequent in this item but rare across all items, so "irish cream" counts more
than "food". **Cosine similarity** measures the angle between two such
vectors: 1 means they point the same way (very similar text), 0 means
nothing in common. We use single words and word pairs, count the title twice,
and ignore common English words.

**Why is M4 the weakest learned model? (6)**
Item-based neighbours need **items with many ratings** to measure similarity.
Our sample has **about 5 ratings per item**, so most similarities rest on one
or two shared users. Test NDCG@10 0.0085, below M3 (0.0127) and M5 (0.0120).

### Hybrid and cold start

**How does the hybrid mix lists with different score scales? (4)**
It ignores the raw scores and uses **position**: the item at position *r* in
a list gets **1 / (10 + r)**. Each list is multiplied by its weight and added
up; the highest totals win. Each item keeps the reason of the approach that
gave it the most. Position beat min-max scaling on validation (0.0145 vs
0.0134).

**Why does M4 have weight 0? Was that searched? (4, 8)**
**It was chosen, not searched.** The weight search ran before M4 was merged.
M4 was the weakest learned model on validation (0.0083), so we left its
weight at 0 and did not repeat the search. It still has its own home row, for
variety.

**What does a new user see, and what changes after 5 ratings, without
retraining? (4)**
With **0 ratings**: "Recommended for you" from the demographic group and
popular items, and "Popular with people like you". As they rate, the hybrid
adds the **M5 fold-in** (one small least-squares solve against the existing
item numbers, milliseconds) and M3 items similar to what they liked. So
"Recommended for you" changes and **"Picked for you" appears at once**, no
retraining (Figures 5 and 6).

**Why does a new account get no "People with similar taste also liked" row
until a retrain? (8)**
**M4 has no fold-in.** It only knows users that were in the training data; a
new account appears in it after the next trainer run.

**How does a brand-new item reach users? (4)**
Through **M3, which needs only the item's text**. M4 and M5 can never
recommend an item with no training ratings. In a test on 200 such items, M3
found similar items every time. In the app, an item an admin just added shows
**"From the same category"** items until the next retrain, after which M3
knows it.

**Does M1 help new users? (4)**
**No measurable gain**: differences under 0.0003, inside the noise, because
the demographics are artificial. We keep it with weight 0.5 so a new user
sees the feature, but we do not claim it improves results.

### Evaluation

**What are precision, recall and NDCG at K? Why ranking metrics and not only
RMSE? (6)**
An item is "liked" if rated 4 or 5. **Precision@K** = liked items in the top
K ÷ K. **Recall@K** = liked items in the top K ÷ all the user's liked items.
**NDCG@K** is like recall but **a hit near the top counts more**. Ranking
metrics because users see a **list**, not predicted stars. Our first M5 had a
good RMSE and NDCG 0.0000. Also, 70% of ratings are 5 stars, so always
guessing about 4.3 already gives a low RMSE.

**Why are the numbers so small (0.0148), and why is it still a good result?
(6)**
Each test user has **about one liked test item among 108,733 items**; finding
that one item in a top 10 is very hard. Compare models with each other, not
with 1: popularity gets 0.0050, the hybrid **about 3 times** that.

**How do we know we didn't overfit the test set? (6)**
All settings and weights were chosen on **validation**. For the final run,
models were refitted on train + validation and scored on **test once**.
Nothing was tuned on test. The hybrid's gain holds on test (0.0148 vs M3's
0.0127), just as on validation (0.0165 vs 0.0144).

**Why is the test RMSE worse than validation? (6)**
**Test ratings are the newest, and tastes drift over time.** Even the plain
global average does worse: RMSE 1.3801 on test against 1.2903 on validation.
So it is the data getting harder, not the models breaking.

### Cloud and deployment

**What are the five containers and what does each do? (2, 5)**

- **web**: Nginx, serves the React site and forwards `/api/...`; the only
  container reachable from outside (port 80).
- **api**: FastAPI; accounts, items, ratings, recommendations; loads the
  models.
- **db**: PostgreSQL 16; users, items, ratings, demographics, accounts.
- **loader** (job): loads the clean Parquet files into the database once.
- **trainer** (job): trains every model and saves a new model version.

**How are models trained and loaded without a restart? (2)**
The trainer writes each version to **its own folder**, and only when every
model is saved does it switch the **`CURRENT` pointer** in one step. If
training fails, the old version stays live. The API **checks `CURRENT` every
30 seconds** and loads a new version in the background; running requests
keep the models they started with.

**Why Cloudflare, and is it HTTPS all the way to the server? (5, 8)**
Some home internet providers in Egypt **intercept plain `http://`** and show
their own page. Cloudflare gives the browser HTTPS. **No, not all the way**:
it is "Flexible" mode, and from Cloudflare to the server it is **plain HTTP on
port 80**. The fix would be an origin certificate in "Full (strict)" mode.

**What happens if the server reboots or a container crashes? (5)**
The restart policy **`unless-stopped`** brings the containers back. **Health
checks** show when each is ready (the API uses `/health`). **Volumes** keep
the database and models, so nothing is lost; only `docker compose down -v`
deletes them.

**Where are the secrets, and why aren't they in Git? (5)**
In a **`.env` file that is never committed**. Anyone who can read the repo
would otherwise get the database password and the token signing key. Compose
refuses to start without `AUTH_SECRET_KEY` and `POSTGRES_PASSWORD`; the server
has its own `.env` with new passwords.

**How would you scale it, and what does it cost? (5, 8)**
Today: one `m7i-flex.large` (2 vCPU, 8 GB), **about $22 of our $100 credit for
9 days**. To scale: **several API workers sharing the models through
memory-mapped files**, a **managed PostgreSQL** service, a **cache** for the
home page rows, and **retraining on a separate machine** on a schedule so the
API keeps its CPUs. Bigger servers and managed services cost more; we would
add them only when traffic needs them.

**What would you improve first? (8)**
Pick one and explain it: **better models** (sentence embeddings instead of
TF-IDF, so "decaf espresso" matches "coffee without caffeine"), **more data**
(all users, about 30 ratings per item, helps M4 and M5), or a **sturdier
deployment** (nightly backups to S3, HTTPS to the server, monitoring, CI).

---

## 4. Follow-up questions an examiner may add

These are not in the R4 list. The answers use general course knowledge; the
report sections with the project facts are in brackets.

- **What is the cold-start problem?** A new user or item has no ratings, so
  collaborative models know nothing about it. Our answer: demographic and
  popular items, then the M5 fold-in, and M3 for new items (4).
- **User-based vs item-based collaborative filtering?** User-based finds
  similar users; item-based finds similar items. We used item-based: item
  similarities change less over time than user tastes, they can be computed
  once at training, and they give a simple reason ("people who liked this also
  liked that"). In the full dataset there are also far fewer items than users
  (132,865 against 404,760), though in our 15% sample there are more items
  than users (108,733 against 60,714) (1, 3).
- **What is ALS, and why not gradient descent?** Fix the item numbers and
  solve the user numbers exactly, then the other way round. Each step is an
  exact solve, so there is **no learning rate to tune**; 5 rounds were enough
  (3).
- **What is the "implicit" in implicit ALS?** It learns *whether* a user
  interacted with an item, not the exact stars; higher ratings count as more
  confidence (α = 10) (3).
- **Why Docker?** The same images run on a laptop and on the server, and the
  whole app starts with one command from a fresh clone (5).
- **What is a volume?** Storage that lives outside the container, so data
  survives when the container is rebuilt (5).
- **What is a security group?** AWS's cloud firewall for the instance; only
  ports 22 (SSH), 80 and 443 are open; everything else is blocked. SSH uses a
  key pair, and password login is off (5; `docs/server.md`).
- **Why only one API worker?** Each worker loads its own copy of the models,
  several hundred MB, so more workers mean more memory on an 8 GB server (5).
- **What is an Elastic IP?** A fixed public address that does not change when
  the instance restarts (5).
- **Why cap the trainer threads?** NumPy started one thread per CPU, which
  was slower: M5 took 568 s with 16 cores and 157 s with 2 threads (5).

---

## 5. Mock Q and A session

**Setup (about 30 minutes for the team).**

1. Everyone tells the 2-minute flow once. Others time it.
2. Everyone gives their 1-minute part.
3. Each person draws **3 question numbers** from the list below, **from areas
   they did not build**. Answer in simple words, without notes. Someone else
   checks the answer against section 3 of this guide.
4. Write down any question nobody could answer, and look it up in the report
   together.

**Question cards** (the numbers match section 3):

| # | Area | Question |
|---:|---|---|
| 1 | Data | Why this dataset; what is 5-core? |
| 2 | Data | Why a 15% sample, and what did it cost? |
| 3 | Data | Why split by time? |
| 4 | Data | Why fake demographics; what does it mean for M1? |
| 5 | Data | What is the licence? |
| 6 | Models | M1 to M5 in one sentence each, and where each is used |
| 7 | Models | Why does M2 have no score? |
| 8 | Models | Why does M5 have two parts? |
| 9 | Models | What are TF-IDF and cosine similarity? |
| 10 | Models | Why is M4 the weakest learned model? |
| 11 | Hybrid | How does the hybrid mix different score scales? |
| 12 | Hybrid | Why does M4 have weight 0? |
| 13 | Cold start | What does a new user see; what changes after 5 ratings? |
| 14 | Cold start | Why no "similar taste" row for a new account? |
| 15 | Cold start | How does a new item reach users? |
| 16 | Cold start | Does M1 help new users? |
| 17 | Evaluation | Precision, recall, NDCG; why not only RMSE? |
| 18 | Evaluation | Why are the numbers so small? |
| 19 | Evaluation | How do we know we didn't overfit the test set? |
| 20 | Evaluation | Why is test RMSE worse than validation? |
| 21 | Cloud | The five containers |
| 22 | Cloud | Loading new models without a restart |
| 23 | Cloud | Why Cloudflare; is it HTTPS all the way? |
| 24 | Cloud | Reboot or crash: what happens? |
| 25 | Cloud | Where are the secrets? |
| 26 | Cloud | How to scale; what does it cost? |
| 27 | Any | What would you improve first? |

**Done when** every teammate has told the full flow in 2 minutes, given their
1-minute part, and answered 3 questions about other parts.

**Questions nobody could answer:**

| Question | Answer found (section) |
|---|---|
| | |
