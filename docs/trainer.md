# Trainer and model loading (NBD-53)

The **trainer** is one command that trains the models on the data in the database and saves them to files. The **API** loads the saved models when it starts, and switches to new ones after a retrain **without a restart**.

```
PostgreSQL (NBD-44) ──► trainer job ──► models/versions/<version>/*.pkl ──► API (ModelStore)
                         python -m        models/CURRENT ─────────────────►  checks every 30 s,
                         recommender.train                                    loads the new version
```

## Train the models

You need the database running and loaded (see [database.md](database.md)). From the repository root:

```bash
pip install -r requirements-trainer.txt
python -m recommender.train
```

It trains every model in [`recommender/registry.py`](../recommender/registry.py) on **all** the ratings in the database and saves them in `models/` (in `.gitignore`). Useful options:

| Command | What it does |
|---|---|
| `python -m recommender.train --list` | Lists the models and whether their code is in the repo |
| `python -m recommender.train --models mf,content` | Retrains only these. The other models are kept from the live version |
| `python -m recommender.train --status` | Shows the live version, what each model was trained on and how long it took |
| `python -m recommender.train --source files --data-dir data/clean` | Trains from the clean Parquet files instead of the database |
| `--models-dir /models` (or `MODELS_DIR=/models`) | Where to save the models (default `models`) |
| `--keep 3` | How many versions to keep on disk (default 3) |

The database settings are the same as for the loader: `DATABASE_URL`, or `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB`, with the defaults of `docker/docker-compose.db.yml`.

### The models

| Name (used by the API) | Model | Task |
|---|---|---|
| `popular` | Popularity baseline (also a fall-back for cold start) | NBD-46 |
| `demographic` | M1 · Popular with people like you | NBD-47 |
| `knowledge` | M2 · Help me choose (`recommend_by_filters`) | NBD-43 |
| `content` | M3 · Similar items (`similar_items`) | NBD-48 |
| `collaborative` | M4 · Customers like you also liked | NBD-49 |
| `mf` | M5 · Picked for you (`predict`, `recommend`) | NBD-50 |

A model whose code is not merged yet is **skipped with a message** and picked up automatically once it is merged. To add a model (for example the hybrid H1), add one line to `MODELS` in `recommender/registry.py`.

### How long it takes

Measured on a 2-core machine, with test tables the size of our clean data (60,714 users, 108,733 items, about 450,000 ratings) in PostgreSQL. The real data has about 590,000 ratings, so expect a bit longer:

| Step | Time | Saved file |
|---|---|---|
| Read the database | ~1 s | |
| `popular` | <1 s | 2 MB |
| `knowledge` | <1 s | 32 MB |
| `content` | ~30 s | 74 MB |
| `mf` | ~60 s | 145 MB |
| **All models** | **~1.5 min**, peak memory ~1.4 GB | |

The server has 8 GB, so the trainer can run next to the API.

## Safe retraining

- **A new version goes live only when every model in it was trained and saved.** Then `models/CURRENT` is replaced in one step.
- **If training fails, nothing changes:** `CURRENT` still points to the old version, the half-made version is deleted, and the API keeps serving the old models.
- **Two trainers cannot run at once** on the same folder (a lock file, `models/.train.lock`).
- Old versions are deleted, keeping the newest 3 and always the live one.

```
models/
├── CURRENT                     20261211T020118Z
└── versions/
    └── 20261211T020118Z/
        ├── manifest.json       data size, per model: class, task, training time, file size
        ├── popular.pkl
        ├── knowledge.pkl
        ├── content.pkl
        └── mf.pkl
```

## Load the models in the API (for B2, NBD-52)

```python
from recommender.model_store import ModelStore

store = ModelStore(os.environ.get("MODELS_DIR", "models"))
store.load()             # at startup: load the live version
store.start_watching()   # then check for a new version every 30 seconds

model = store.get("mf")  # None if that model is not trained yet
if model is not None:
    recommendations = model.recommend(user_id, n=10)
```

- When a new version is live, the store loads it in the background and then switches in one step. Running requests keep the model they have; new requests get the new one.
- Each model is loaded on its own. A model that cannot be loaded is left out (`store.load_errors` says why) and the others are served. If nothing in the new version loads, the old models stay.
- `store.reload_if_changed()` checks right away (for example from an admin endpoint after a retrain). `store.version` and `store.manifest` say what is being served (handy for a `/health` endpoint).
- The API must have **the same `recommender/` code** as the trainer (build both images from the same commit), because loading a model needs its class.

## Run the trainer in Docker

```bash
docker build -t rec-cloud-trainer -f docker/Dockerfile.trainer .

# Retrain all models (the database from docker-compose.db.yml listens on 127.0.0.1)
docker run --rm --network host -v rec-models:/models rec-cloud-trainer

# Only some models / show the live version
docker run --rm --network host -v rec-models:/models rec-cloud-trainer --models mf
docker run --rm -v rec-models:/models rec-cloud-trainer --status
```

The API container mounts **the same volume** (`rec-models`) at `/models` and sets `MODELS_DIR=/models`.

### For Docker Compose (O1, NBD-55)

The trainer is a job, not a service that stays up. One way to add it:

```yaml
services:
  trainer:
    build: { context: .., dockerfile: docker/Dockerfile.trainer }
    environment:
      POSTGRES_HOST: db
    volumes:
      - models:/models
    depends_on:
      db: { condition: service_healthy }
    profiles: ["train"]          # not started by "docker compose up"

  api:
    # ...
    environment:
      MODELS_DIR: /models
    volumes:
      - models:/models:ro        # the API only reads

volumes:
  models:
```

Retrain while the app keeps running:

```bash
docker compose run --rm trainer              # all models
docker compose run --rm trainer --models mf  # one model
```
