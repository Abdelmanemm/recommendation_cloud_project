# API (NBD-52, B2)

The website talks to one FastAPI app, `api.main:app`. All requests and responses are JSON. Interactive docs, where you can try every endpoint, are at `/docs` when the API is running.

## Endpoints

| Method and path | Login | What it does |
|---|---|---|
| `GET /health` | no | Database and model status |
| `GET /signup-options` | no | The allowed values for age group, gender and city |
| `POST /register` | no | Create an account, returns a token (B1) |
| `POST /login` | no | Log in, returns a token (B1) |
| `GET /me` | yes | The user's profile and ratings |
| `GET /items` | no | Browse and search items, with filters and pages |
| `GET /items/{item_id}` | optional | One item with its description (and the user's own rating when logged in) |
| `GET /filters` | no | Values for the category and brand menus, and the price range |
| `PUT /items/{item_id}/rating` | yes | Rate an item 1 to 5, or change the rating (B1) |
| `GET /recommendations` | optional | Labelled recommendation rows for the user |
| `GET /similar/{item_id}` | no | Items similar to an item |
| `POST /help-me-choose` | no | Best items for a category, price range and brand |
| `POST /admin/items` | admin | Add a new item |

The issue asked for `POST /ratings`. Rating is done with B1's `PUT /items/{item_id}/rating`, so there is one ratings route only.

## Common rules

**Login.** Send the token from `/register` or `/login` in a header: `Authorization: Bearer <access_token>`. It is valid for one hour. With "optional" login, a request without the header is a guest, and a request with a bad or expired token gets `401`, so the website knows to log in again.

**Item fields.** Every item in every list has the same fields, named as in the [model interface spec](model-interface-spec.md):

| Field | Type | Notes |
|---|---|---|
| `item_id` | int | |
| `title` | string | |
| `category` | string or null | A path, for example `Grocery & Gourmet Food > Beverages > Coffee` |
| `price` | number or null | Many items have no price |
| `brand` | string or null | |
| `avg_rating` | number or null | Average stars, null when nobody rated the item |
| `rating_count` | int | |

Items in recommendation lists also have `score` (higher is better, only compare within one list) and `reason` (a short sentence to show under the item, for example "Similar to this item").

**Errors.** Errors return `{"detail": ...}` with the status: `401` not logged in or bad token, `403` not an admin, `404` item not found, `409` email already registered, `422` invalid input (for example `min_price` more than `max_price`).

**Models.** The API loads the models the trainer saved (B3, [trainer.md](trainer.md)) and switches to new ones after a retrain without a restart. If no models are trained yet, every endpoint still works and answers from the database (most-rated items).

## Accounts

### `GET /signup-options`

```json
{
  "age_group": ["18-24", "25-34", "35-44", "45+"],
  "gender": ["female", "male", "other"],
  "city": ["Cairo", "Alexandria", "Giza", "Ismailia", "Mansoura", "Tanta", "Port Said", "Suez", "Assiut", "Luxor"]
}
```

Sign-up accepts only these values, so new users fall into the same groups as the dataset users the demographic model (M1) learned from. Case and extra spaces are ignored (`"MALE"` and `"port said"` are fine). Use these lists for the sign-up menus.

### `POST /register`

```json
{"email": "sara@example.com", "password": "at-least-8-chars", "age_group": "25-34", "gender": "female", "city": "Cairo"}
```

`201`:

```json
{"access_token": "eyJhbGciOi...", "token_type": "bearer", "user_id": 1000000003}
```

### `POST /login`

```json
{"email": "sara@example.com", "password": "at-least-8-chars"}
```

`200`: the same token response. Wrong email or password: `401`.

### `GET /me`

```json
{
  "user_id": 1000000003,
  "profile": {"age_group": "25-34", "gender": "female", "city": "Cairo"},
  "ratings": [{"item_id": 3017, "rating": 5}]
}
```

Ratings are newest first.

## Items

### `GET /items`

Query parameters, all optional:

| Parameter | Meaning |
|---|---|
| `q` | Words in the title or brand |
| `category` | A full category path, or one level of it (`Coffee` matches `Grocery & Gourmet Food > Beverages > Coffee`) |
| `brand` | Exact brand, any case |
| `min_price`, `max_price` | Price range. Items without a price are left out when one is given |
| `sort` | `popular` (default, most ratings first), `rating`, `price_asc`, `price_desc`, `title`, `newest` |
| `limit` | 1 to 100, default 20 |
| `offset` | How many to skip, for pages |

`GET /items?q=coffee&max_price=20&limit=2`:

```json
{
  "items": [
    {"item_id": 3017, "title": "Medium Roast Ground Coffee", "category": "Grocery & Gourmet Food > Beverages > Coffee",
     "price": 12.99, "brand": "Acme", "avg_rating": 4.41, "rating_count": 87},
    {"item_id": 812, "title": "Instant Coffee Sticks", "category": "Grocery & Gourmet Food > Beverages > Coffee",
     "price": 6.5, "brand": "NatureFresh", "avg_rating": 4.02, "rating_count": 51}
  ],
  "total": 734,
  "limit": 2,
  "offset": 0
}
```

### `GET /items/{item_id}`

The item fields plus `description`. With a token it also has `my_rating` (1 to 5, or null if the user has not rated it). Unknown item: `404`.

```json
{"item_id": 3017, "title": "Medium Roast Ground Coffee", "category": "Grocery & Gourmet Food > Beverages > Coffee",
 "price": 12.99, "brand": "Acme", "avg_rating": 4.41, "rating_count": 87,
 "description": "Smooth medium roast ...", "my_rating": 5}
```

### `GET /filters`

The 40 most common category levels and brands, with item counts, and the lowest and highest price. Cached for 10 minutes.

```json
{
  "categories": [{"name": "Grocery & Gourmet Food", "count": 108733}, {"name": "Beverages", "count": 20511}],
  "brands": [{"name": "Acme", "count": 412}],
  "price": {"min": 0.01, "max": 999.0}
}
```

### `PUT /items/{item_id}/rating`

Login required. Body `{"rating": 4}` (an integer from 1 to 5). Rating the same item again changes the rating. `200`:

```json
{"user_id": 1000000003, "item_id": 3017, "rating": 4, "time": 1765540000000}
```

Unknown item: `404`. Recommendations use the new rating straight away (see below).

## Recommendations

### `GET /recommendations`

Optional login. `n` is the number of items per row (1 to 50, default 10). Returns rows in a fixed order. A row with no items is left out, so show the rows you get:

| `key` | `title` | Model |
|---|---|---|
| `hybrid` | Recommended for you | H1, the mix of the models below and M3 |
| `mf` | Picked for you based on your taste | M5 matrix factorization |
| `collaborative` | People with similar taste also liked | M4 collaborative filtering |
| `demographic` | Popular with people like you | M1 demographic, the user's gender group |
| `popular` | Trending right now | Most-rated items |

```json
{
  "user_id": 1000000003,
  "model_version": "20261212T020000Z",
  "rows": [
    {"key": "hybrid", "title": "Recommended for you", "items": [
      {"item_id": 1520, "title": "Dark Chocolate Bar", "category": "Grocery & Gourmet Food > Snacks",
       "price": 3.49, "brand": "Acme", "avg_rating": 4.6, "rating_count": 140,
       "score": 0.0909, "reason": "Similar to items you rated highly"}
    ]},
    {"key": "demographic", "title": "Popular with people like you", "items": ["..."]},
    {"key": "popular", "title": "Trending right now", "items": ["..."]}
  ]
}
```

Which rows a user gets:

* **Guest** (no token): `popular` only.
* **Dataset user** (the models were trained on their ratings): `hybrid`, `mf`, `collaborative`, `demographic`, `popular`.
* **New account, no ratings yet:** `hybrid` (demographic group and popular items), `demographic`, `popular`.
* **New account with ratings:** the hybrid also uses the ratings (M5 fold-in and items similar to the ones they liked), and an `mf` row appears. This works straight after rating, with no retrain. `collaborative` appears after the next retrain.

Items the user has rated never appear, including ratings made after the last retrain.

### `GET /similar/{item_id}`

`n` items (1 to 50, default 10) similar to the item, never the item itself. `source` says where they come from: `content` (M3, by title, category, brand and description) or `category` (the most-rated items of the same category, for an item the models have not seen yet, for example one just added by an admin). Unknown item: `404`.

```json
{"item_id": 3017, "source": "content", "items": [
  {"item_id": 3020, "title": "Dark Roast Ground Coffee", "category": "Grocery & Gourmet Food > Beverages > Coffee",
   "price": 13.49, "brand": "Acme", "avg_rating": 4.3, "rating_count": 64, "score": 0.81, "reason": "Similar to this item"}
]}
```

### `POST /help-me-choose`

Every field is optional. `n` is 1 to 50, default 10.

```json
{"category": "Coffee", "min_price": 5, "max_price": 20, "brand": "Acme", "n": 10}
```

`200`. Items come from the knowledge-based model (M2), best rated first (`source: "knowledge"`), or from the database if M2 is not trained (`source: "popular"`):

```json
{"filters": {"category": "Coffee", "min_price": 5.0, "max_price": 20.0, "brand": "Acme"}, "source": "knowledge", "items": [
  {"item_id": 3017, "title": "Medium Roast Ground Coffee", "category": "Grocery & Gourmet Food > Beverages > Coffee",
   "price": 12.99, "brand": "Acme", "avg_rating": 4.41, "rating_count": 87, "score": 4.38, "reason": "Matches your choices"}
]}
```

An empty `items` list means nothing matches: ask the user to widen the filters.

## Admin

### `POST /admin/items`

Login required, and the account's email must be in the `ADMIN_EMAILS` setting. Others get `403`.

```json
{"title": "Cold Brew Coffee", "category": "Grocery & Gourmet Food > Beverages > Coffee", "price": 9.5, "brand": "Acme", "description": "Smooth and strong"}
```

Only `title` is required. `201` returns the new item. Its `item_id` is 1,000,000,000 or more. The item can be browsed, opened and rated at once. Similar items for it come from its category until the next retrain, after which the models know it.

## Health

### `GET /health`

`200` when the database answers, `503` when it does not. The Docker health check uses it.

```json
{"status": "ok", "database": "ok", "model_version": "20261212T020000Z",
 "models": ["collaborative", "content", "demographic", "knowledge", "mf", "popular"], "load_errors": {}}
```

## Run it

### Settings

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | PostgreSQL URL (required) |
| `AUTH_SECRET_KEY` | Token signing secret, at least 32 bytes (required) |
| `MODELS_DIR` | The folder the trainer writes to (default `models`, `/models` in Docker) |
| `MODEL_POLL_SECONDS` | How often to look for retrained models (default 30, `0` turns it off) |
| `ADMIN_EMAILS` | Comma-separated emails of the admin accounts |
| `CORS_ORIGINS` | Comma-separated website origins allowed to call the API from a browser, for example `http://localhost:5173`. Not needed when the website and the API are served from the same address |

### On your machine

The database must have the three files in `docker/postgres/init/` applied. A new database gets them automatically. For an existing one, apply `02_app_accounts.sql` and `03_catalog.sql` (see [database.md](database.md)).

```bash
pip install -r requirements-api.txt -r requirements-trainer.txt
export DATABASE_URL='postgresql://rec:rec_dev_password@127.0.0.1:5432/rec'
export AUTH_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export ADMIN_EMAILS='you@example.com' CORS_ORIGINS='http://localhost:5173'
python -m recommender.train      # once, if there are no models yet
python -m uvicorn api.main:app --port 8000
```

Then open http://localhost:8000/docs.

### With Docker

```bash
docker build -t rec-cloud-api -f docker/Dockerfile.api .
docker run --rm -p 8000:8000 -v rec-models:/models:ro \
  -e DATABASE_URL=... -e AUTH_SECRET_KEY=... -e ADMIN_EMAILS=... rec-cloud-api
```

Build the API and trainer images from the same commit: loading a saved model needs the same `recommender/` code. The API runs one worker, because each worker loads its own copy of the models.

### Tests

```bash
pip install httpx pytest
B2_TEST_DATABASE_URL='postgresql://...' python -m pytest tests/test_b2_api.py -v
```

The integration tests need a PostgreSQL database they can create a schema in. They train every model on a small made-up dataset with the real trainer, start the API on those models, and call every endpoint. Without the variable, only the tests that need no database run.
