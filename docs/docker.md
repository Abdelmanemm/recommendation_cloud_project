# Running the whole app with Docker Compose (NBD-55, O1)

One file, `docker-compose.yml` at the repository root, runs the whole app on a laptop or on the server.

For a step-by-step walkthrough from a new machine (install, data, login, common problems), see [run.md](run.md).

```
 browser ──► :80  web (Nginx)  ──── /        ──► the website (frontend/, built into the image)
                               └─── /api/... ──► api:8000 (FastAPI) ──► db:5432 (PostgreSQL)
                                                      ▲ reads models/        ▲
                                    trainer job ──────┘ writes models/  ─────┘ reads ratings
                                    loader job  ─────────────────────────────► writes data/clean
```

## Services

| Service | Image (Dockerfile) | Runs | What it does |
|---|---|---|---|
| `db` | `postgres:16` | always | The database. Its data is in the `pgdata` volume. |
| `api` | `docker/Dockerfile.api` | always | The API ([api.md](api.md)). Reads the models from the `models` volume (read-only). Not published: reached through `web`. |
| `web` | `docker/Dockerfile.web` | always | Nginx, the only way in from outside. Serves the website (built from `frontend/` inside the image) and passes `/api/...` on to the API with the `/api` prefix removed. |
| `loader` | `docker/Dockerfile.loader` | job | Loads the clean Parquet files into the database ([database.md](database.md)). |
| `trainer` | `docker/Dockerfile.trainer` | job | Trains the models and saves them to the `models` volume ([trainer.md](trainer.md)). |

Jobs are not started by `docker compose up`. Run them with `docker compose run --rm <name>`; each one stops when it is done.

## First start

You need Docker with Compose v2, and the clean data in `data/clean` (`users`, `items`, `users_demographics` and `ratings`, as Parquet). See "Shared copy on the project server" in [data/README.md](../data/README.md).

```bash
# 1. Settings: copy the example and set AUTH_SECRET_KEY (the command to make one is in the file)
cp .env.example .env

# 2. Build the images and start db, api and web (the first build takes a few minutes)
docker compose up -d --build --wait

# 3. Load the data (about 20 seconds; safe to run again, rows already there are skipped)
docker compose run --rm loader

# 4. Train the models (about 3.5 minutes on a laptop, 5 minutes on the 2-vCPU server)
docker compose run --rm trainer
```

Open **http://localhost**. The API is at http://localhost/api/ and its interactive docs at http://localhost/api/docs.

Within 30 seconds of step 4 the API picks up the models without a restart; `http://localhost/api/health` then lists them. Before step 4 the website already works, with most-rated items in place of personal recommendations.

## Settings (`.env`)

`docker compose` reads `.env` from the repository root. Only `.env.example` is in Git; `.env` is in `.gitignore`.

| Setting | Default | Notes |
|---|---|---|
| `AUTH_SECRET_KEY` | none, **required** | Signs the login tokens. At least 32 bytes. Without it every `docker compose` command stops with a message. Changing it logs everyone out. |
| `POSTGRES_PASSWORD` | none, **required** | `.env.example` has a development password; use a new one on the server. Letters and digits only, because it goes into the database URL. Takes effect only on a **new** `pgdata` volume. |
| `POSTGRES_USER`, `POSTGRES_DB` | `rec`, `rec` | Also only take effect on a new `pgdata` volume. |
| `POSTGRES_PORT` | `5432` | The database is published on `127.0.0.1` only, for `psql` and notebooks on the same machine. |
| `ADMIN_EMAILS` | empty | Comma-separated emails of the accounts that may add items. |
| `MODEL_POLL_SECONDS` | `30` | How often the API looks for retrained models. |
| `HTTP_PORT` | `80` | The port the website is served on. Use for example `8080` if 80 is taken. |
| `TRAINER_THREADS` | `2` | Math threads for the trainer (NumPy and SciPy). See the note below. |
| `DATA_DIR` | `./data/clean` | The folder the loader reads (mounted read-only at `/data`). |

The containers get their database URL from Compose (host `db`), so `POSTGRES_HOST` and `DATABASE_URL` in `.env` only matter for scripts run outside Docker.

## Everyday commands

```bash
docker compose ps                           # what is running, and is it healthy
docker compose logs -f api                  # follow the API log (also: web, db)
docker compose run --rm trainer             # retrain while the app runs
docker compose run --rm trainer --status    # which model version is live
docker compose exec db psql -U rec -d rec   # a database shell
docker compose up -d --build                # after a git pull: rebuild and restart what changed
docker compose down                         # stop everything (data and models are kept)
```

**Build all images from the same commit.** The API loads the trainer's saved models, which needs the same `recommender/` code. After a pull that changes `recommender/`, rebuild both (`docker compose --profile jobs build`), then retrain.

## Volumes: what is kept

| Volume | Holds | Deleted by |
|---|---|---|
| `rec-cloud_pgdata` | the database: dataset, accounts and app ratings | `docker compose down -v` only |
| `rec-cloud_models` | the trained model versions | `docker compose down -v` only |

Stopping, restarting or rebuilding containers keeps both. `down -v` deletes them: you then need to load and train again, and every account is gone.

The SQL files in `docker/postgres/init/` (`01_schema`, `02_app_accounts`, `03_catalog`) run only on an **empty** `pgdata` volume. If one is added or changed later, apply it by hand: `docker compose exec -T db psql -v ON_ERROR_STOP=1 -U rec -d rec < docker/postgres/init/<file>.sql` (each file is safe to run again). These commands use the default user and database, `rec`; if you changed `POSTGRES_USER` or `POSTGRES_DB`, use your values.

## Notes

- **Database only, for development.** `docker/docker-compose.db.yml` still starts just the database, for working on the data and models ([database.md](database.md)). Don't use it on the server, and don't run it next to this file: both use port 5432, and they have separate volumes.
- **Trainer threads.** NumPy and SciPy otherwise start one thread per CPU, which makes training slower, not faster: on a 16-core machine M5 took 568 s with all cores and 157 s with 2 threads. On the 2-vCPU server a retrain still takes both CPUs and slows the API, so **don't retrain during the demo**.
- **Logs** are rotated: each container keeps at most 3 files of 10 MB (`docker compose logs` shows them).
- **The website calls the API at `/api/...`** on the same address, so no CORS settings are needed.
- **One API worker**, because each worker loads its own copy of the models (several hundred MB). The API health check allows 120 seconds for the first model load.
- **Users.** All the Python images run as a normal user, not root. The API and trainer images use the same user id (1000), so the `models` volume works whichever container mounts it first.
- **Deploying on the server** (O3, NBD-58) uses this same file with a server `.env`.
