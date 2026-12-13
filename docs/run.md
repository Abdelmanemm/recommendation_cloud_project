# Build and run the app (NBD-60, O4)

Step-by-step instructions for someone who has never seen the project. They take you from an empty machine to the running app: the website, the API, the database and the trained models.

The steps were tested on 13 Dec 2026 from a fresh clone of `main` (`51f6c3e`) on a laptop with Docker 29 and Compose v5. The times below come from that run. The server where the demo runs (AWS EC2, Ubuntu 24.04) was set up with the same steps (NBD-58).

**Live demo:** https://recomart.azteac.com (always type `https://`, see [Common problems](#8-common-problems-and-fixes)).

```
 browser ──► :80  web (Nginx) ──── /        ──► the website
                              └─── /api/... ──► api (FastAPI) ──► db (PostgreSQL)
                                                     ▲ reads the models     ▲
                                trainer job ─────────┘ writes the models ───┘ reads the ratings
                                loader job  ─────────────────────────────────► loads the data
```

Every service and setting is described in [docker.md](docker.md). This page is the walkthrough.

## Contents

1. [What you need installed](#1-what-you-need-installed)
2. [Get the code and the dataset](#2-get-the-code-and-the-dataset)
3. [Set up the `.env` file](#3-set-up-the-env-file)
4. [Build and start](#4-build-and-start)
5. [Load the data and train the models](#5-load-the-data-and-train-the-models)
6. [Open the app and log in](#6-open-the-app-and-log-in)
7. [Stop, restart and see logs](#7-stop-restart-and-see-logs)
8. [Common problems and fixes](#8-common-problems-and-fixes)

## 1. What you need installed

| What | Version | Notes |
|---|---|---|
| [Git](https://git-scm.com/downloads) | any | To get the code. |
| [Docker](https://docs.docker.com/get-docker/) | Docker Engine 24 or newer | **Windows / macOS:** install Docker Desktop and start it. **Ubuntu:** Docker Engine from Docker's apt repository ([`deploy/setup_server.sh`](../deploy/setup_server.sh) does this). |
| Docker Compose | v2 or newer (`docker compose`, with a space) | Comes with Docker Desktop, and with the `docker-compose-plugin` package on Ubuntu. The old `docker-compose` (with a dash) does not work. |

You do **not** need Python, Node.js or PostgreSQL on your machine: everything runs inside containers.

**Machine size:** at least 4 GB of memory free for Docker (training peaks at about 1.5 GB, the running API uses about 1.2 GB) and 5 GB of free disk space for the images, the data and the models. On Docker Desktop, check *Settings → Resources → Memory*.

Check that it works:

```bash
docker --version
docker compose version
docker run --rm hello-world      # should print "Hello from Docker!"
```

## 2. Get the code and the dataset

### The code

```bash
git clone https://github.com/Abdelmanemm/recommendation_cloud_project.git
cd recommendation_cloud_project
```

Run every command on this page from this folder (the repository root).

### The dataset

The app needs four **clean** data files in `data/clean/`:

| File | What it holds |
|---|---|
| `users.parquet` | 60,714 dataset users |
| `items.parquet` | 108,733 products: title, category, price, brand, description |
| `users_demographics.parquet` | an artificial age group, gender and city for each user (NBD-42) |
| `ratings.parquet` | 588,705 ratings from 1 to 5 |

They come from the Grocery and Gourmet Food category of Amazon Reviews 2023 (see [data/README.md](../data/README.md) for the source, licence and citation). The data is **never in Git**. Get it in one of two ways.

**Option A (recommended): copy the files from the project server.** 45 MB, a few seconds. You need server access first: send your public SSH key to the server owner (see [Teammates in server.md](server.md#teammates)).

```bash
mkdir -p data/clean
scp 'ubuntu@16.170.130.161:/srv/rec-cloud/data/clean/*' data/clean/
cd data/clean && sha256sum -c SHA256SUMS && cd ../..     # every line should say OK
```

(macOS has no `sha256sum`: use `shasum -a 256 -c SHA256SUMS`.)

**Option B: build them yourself from the raw dataset.** For anyone without server access. Needs Python 3.8+ and about 2 GB of free disk. The download time depends on your connection; the cleaning takes about 2 minutes.

```bash
python data/download_data.py              # 1. the raw files into data/raw (1.6 GB)
pip install -r requirements-data.txt      # 2. pandas, pyarrow, psycopg2
# 3. Run the cleaning code of notebooks/02_clean_data.ipynb (its 3rd code cell) from the
#    repository root. It writes users, items, ratings and the id maps to data/clean.
python -c "import json; cells = [c for c in json.load(open('notebooks/02_clean_data.ipynb'))['cells'] if c['cell_type'] == 'code']; exec(''.join(cells[2]['source']))"
python data/generate_demographics.py      # 4. data/clean/users_demographics.parquet
```

Step 3 should end with `All checks passed.`, followed by `users: 60,714`, `items: 108,733` and `ratings: 588,705`.

Run only that one cell, and from the repository root. Don't run the whole notebook in Jupyter. Its other cells are for Google Colab: the first two clone the repository again and download the data again, and the last three copy to Google Drive. Jupyter also runs a notebook from the `notebooks/` folder, so the cell's paths (`data/raw`, `data/clean`) would point to the wrong place.

Both options give the same data: the sample uses a fixed seed (42). We checked this on 13 Dec: the users, items, demographics and id maps were identical to the server's files, and the ratings had the same rows in a different order. You can keep the data somewhere else and point `DATA_DIR` at it (next step).

## 3. Set up the `.env` file

All settings live in one file, `.env`, in the repository root. `docker compose` reads it automatically. Only the example, `.env.example`, is in Git. **Never commit `.env`**: it holds the secrets.

```bash
cp .env.example .env
```

Then open `.env` in an editor and set **`AUTH_SECRET_KEY`**, the one setting without a default. Make a random value with either of these and paste it after the `=`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
openssl rand -base64 48 | tr -d '\n/+='
```

On a laptop the other settings can stay as they are. On a server, also change `POSTGRES_PASSWORD`.

### Every setting

| Setting | Default | What it does | Change it when |
|---|---|---|---|
| `AUTH_SECRET_KEY` | empty, **required** | Signs the login tokens. At least 32 bytes. | Always set it. Changing it later logs everyone out. |
| `POSTGRES_PASSWORD` | `rec_dev_password` | The database password. Letters and digits only (it goes into a URL). | On a server: use a new random one **before the first start**. |
| `POSTGRES_USER` | `rec` | The database user. | Rarely. |
| `POSTGRES_DB` | `rec` | The database name. | Rarely. |
| `POSTGRES_PORT` | `5432` | The database port on this machine (127.0.0.1 only, for `psql` and notebooks). | Something else on your machine already uses 5432. |
| `POSTGRES_HOST` | `localhost` | Only for scripts run **outside** Docker. | No need with Docker. |
| `DATABASE_URL` | commented out | One URL instead of the `POSTGRES_*` settings, only for scripts run **outside** Docker. The containers build their own URL (host `db`). | No need with Docker. |
| `ADMIN_EMAILS` | empty | Comma-separated emails of the accounts that may **add items** in the app. | You want an admin account (see [step 6](#6-open-the-app-and-log-in)). |
| `MODEL_POLL_SECONDS` | `30` | How often the API looks for newly trained models. `0` turns it off. | Rarely. |
| `HTTP_PORT` | `80` | The port the website is served on. | Port 80 is taken: use for example `8080`. |
| `TRAINER_THREADS` | `2` | Math threads for training. More is slower (see [docker.md](docker.md#notes)). | Rarely. Don't set it above the number of CPUs. |
| `DATA_DIR` | `./data/clean` | The folder with the clean data files. The loader mounts it read-only. | Your data is elsewhere (on the server: `/srv/rec-cloud/data/clean`). |

**`POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` only take effect the first time the database starts** (on an empty volume). Changing them later breaks the login to the database; see [Common problems](#8-common-problems-and-fixes).

## 4. Build and start

```bash
docker compose up -d --build --wait
```

- `--build` builds the three images (API, website, database scripts). The first build takes **about 3 minutes**; later ones reuse the cache.
- `-d` runs everything in the background.
- `--wait` returns when all three services (`db`, `api`, `web`) are healthy.

The end of the output should be:

```
 Container rec-cloud-db-1   Healthy
 Container rec-cloud-api-1  Healthy
 Container rec-cloud-web-1  Healthy
```

At this point the app runs but the database is empty. The first start also created the tables, from the SQL files in `docker/postgres/init/`.

## 5. Load the data and train the models

The order matters: **database (step 4) → load the data → train the models**. The trainer reads the ratings from the database, and the API reads the trainer's models.

The loader and the trainer are one-off **jobs**: `docker compose run --rm` starts them, they stop when done, and `--rm` removes the finished container.

### Load the data (once)

```bash
docker compose run --rm loader
```

About **20 seconds**. It ends with:

```
  users                 60,714 new rows,         0 already there
  items                108,733 new rows,         0 already there
  user_demographics     60,714 new rows,         0 already there
  ratings              588,705 new rows,         0 already there
Done.
```

It is safe to run again: rows already in the database are skipped. The data stays in the database (the `pgdata` volume) when you stop or restart the app.

### Train the models

```bash
docker compose run --rm trainer
```

About **3.5 minutes** on a laptop and 5 minutes on the 2-CPU server (most of it is `mf`, the matrix factorization model). It ends with:

```
Live version: 20261213T094311Z (6 models)
```

**No restart is needed.** Within 30 seconds the API loads the new models by itself. Check it:

```bash
curl -s http://localhost/api/health
```

```json
{"status":"ok","database":"ok","model_version":"20261213T094311Z",
 "models":["collaborative","content","demographic","knowledge","mf","popular"],"load_errors":{}}
```

Before the first training the website already works, with the most-rated items in place of personal recommendations.

**To retrain later** (for example after new ratings in the app), run the same command while the app is running: the API switches to the new version without a restart, and keeps the old one if training fails. Don't retrain during the demo: on the server it takes both CPUs. More options (one model only, which version is live) are in [trainer.md](trainer.md).

## 6. Open the app and log in

| What | Laptop | Live demo |
|---|---|---|
| The website | http://localhost | https://recomart.azteac.com |
| The API | http://localhost/api/ | https://recomart.azteac.com/api/ |
| Try the API in the browser | http://localhost/api/docs | https://recomart.azteac.com/api/docs |
| Health check | http://localhost/api/health | https://recomart.azteac.com/api/health |

If you changed `HTTP_PORT`, add it: http://localhost:8080.

### Logging in

**No passwords are stored in Git**, so there is no fixed demo password. Get an account in one of these ways:

- **Sign up in the app.** Click *Sign up*, enter an email, a password, and an age group, gender and city. A new account starts with the "Popular with people like you" and popular rows. Rate a few items and "Picked for you" appears straight away, with no retrain; "Customers like you also liked" appears after the next retrain.
- **Create the two demo accounts** `demo1@example.com` and `demo2@example.com`. Each gets a random password, printed **once**:

  ```bash
  docker compose exec api python -m api.seed_demo_accounts
  ```

  ```
  User 1000000000: demo1@example.com / <password>
  User 1000000001: demo2@example.com / <password>
  ```

  Save the passwords. Running it again leaves existing accounts unchanged.

- **An admin account** (can add items): put the email in `ADMIN_EMAILS` in `.env`, run `docker compose up -d` to apply it, and sign up with that email.

**Live demo login details:** the admin account on the server is `admin@rec-cloud.app`. Its password is in `/srv/rec-cloud/admin-credentials` on the server (readable by the `ubuntu` user only) and is shared with the team privately, never in Git or Linear. For the demo, sign up a fresh account in front of the examiners, or use the admin account to show *Add item*.

The endpoints, request bodies and error codes are in [api.md](api.md).

## 7. Stop, restart and see logs

```bash
docker compose ps                    # what is running, and is it healthy
docker compose logs -f api           # follow the API log (Ctrl+C to stop following)
docker compose logs --tail 50 web    # the last 50 lines of the Nginx log (also: db)

docker compose restart api           # restart one service
docker compose stop                  # stop everything, keep the containers
docker compose start                 # start them again
docker compose down                  # stop and remove the containers
docker compose up -d --wait          # start again after "down"
```

**Your data is kept** by `stop`, `restart`, `down` and rebuilds: the database and the models live in two Docker volumes (`rec-cloud_pgdata` and `rec-cloud_models`). After a `down` and `up` you do **not** need to load or train again.

```bash
docker compose down -v               # ALSO deletes the database and the models
```

Only use `down -v` to start from zero: afterwards you must load and train again (step 5), and every account is gone.

The containers restart by themselves after a crash or a reboot (`restart: unless-stopped`), as long as Docker starts at boot (it does on the server).

### After a `git pull`

```bash
git pull
docker compose up -d --build --wait               # rebuild and restart what changed
docker compose --profile jobs build               # also rebuild the loader and trainer images
docker compose run --rm trainer                   # retrain, if recommender/ changed
```

The API loads the models with the code in its image, so **build the API and the trainer from the same commit** and retrain when `recommender/` changes.

If a pull adds or changes a SQL file in `docker/postgres/init/`, apply it to the existing database by hand (the files only run on an empty database; each is safe to run again):

```bash
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U rec -d rec < docker/postgres/init/03_catalog.sql
```

The `psql` commands on this page use the default user and database, `rec`. If you changed `POSTGRES_USER` or `POSTGRES_DB` in `.env`, use your values after `-U` and `-d`.

### A database shell

```bash
docker compose exec db psql -U rec -d rec
```

## 8. Common problems and fixes

| Problem | Cause | Fix |
|---|---|---|
| `required variable AUTH_SECRET_KEY is missing a value` (or `POSTGRES_PASSWORD`) | `.env` is missing, or the setting is empty. | `cp .env.example .env` in the repository root, then set `AUTH_SECRET_KEY` ([step 3](#3-set-up-the-env-file)). |
| `Cannot connect to the Docker daemon` | Docker is not running. | Start Docker Desktop. On Ubuntu: `sudo systemctl start docker`. |
| `permission denied ... /var/run/docker.sock` (Ubuntu) | Your user is not in the `docker` group. | `sudo usermod -aG docker $USER`, then log out and in again. |
| `unknown flag: --wait` or `'compose' is not a docker command` | Old Docker or the old `docker-compose`. | Install Docker Compose v2 ([step 1](#1-what-you-need-installed)). |
| `Bind for 0.0.0.0:80 failed: port is already allocated` | Another program uses port 80 (on the server: the old `rec-cloud-test` container). | Set `HTTP_PORT=8080` in `.env` and open http://localhost:8080, or stop the other program. |
| `Bind for 127.0.0.1:5432 failed: port is already allocated` | Another PostgreSQL runs on your machine, or `docker/docker-compose.db.yml` is still up. | Set `POSTGRES_PORT=5433` in `.env`, or stop the other one (`docker compose -f docker/docker-compose.db.yml down`). |
| Loader: `Cannot find /data/users.parquet` | The clean files are not in `data/clean` (or in `DATA_DIR`). | Get them ([step 2](#2-get-the-code-and-the-dataset)). `ls data/clean` should show the four files. |
| `password authentication failed for user "rec"` | `POSTGRES_PASSWORD` (or user, or database name) was changed after the first start. The database keeps the old one. | Put the old value back in `.env`. Or, if you can lose the data and accounts: `docker compose down -v`, then steps 4 and 5 again. |
| The website shows only popular items, `/api/health` lists no models | The trainer has not run yet, or finished less than 30 s ago. | `docker compose run --rm trainer`, wait 30 s, check `/api/health`. |
| `/api/health` shows `load_errors` | The API image and the trainer image were built from different commits. | `docker compose up -d --build` and `docker compose --profile jobs build`, then retrain. |
| Trainer stops with `Killed` or exit code 137 | Not enough memory for Docker. | Give Docker at least 4 GB (Docker Desktop → Settings → Resources), and keep `TRAINER_THREADS=2`. |
| `api` stays `starting` for a minute | The API loads several hundred MB of models at start. | Normal: the health check allows up to 120 s. Check with `docker compose logs api`. |
| `relation "item_stats" does not exist` (or `app_accounts`) in the API log | An older database, made before those tables were added. | Apply the SQL files by hand ([after a `git pull`](#after-a-git-pull)). |
| Everyone got logged out | `AUTH_SECRET_KEY` changed. | Expected: log in again. Keep the key the same on the server. |
| `http://16.170.130.161` shows a TE Data / WE page instead of the app | Some home internet providers intercept plain `http://`. The request never reaches the server. | Use **https://recomart.azteac.com**, or mobile data. |
| Windows: `scp` or `sha256sum` not found | Not in PowerShell. | Use WSL or Git Bash, or PowerShell's `Get-FileHash` to check the files. |

Still stuck? `docker compose ps` and `docker compose logs --tail 100 <service>` show what failed. Put that output in the Linear issue or the team chat.
