# recommendation_cloud_project

A **hybrid recommender web app** built on the Amazon Reviews dataset (Grocery and Gourmet Food category).
It combines collaborative filtering (what similar users liked) with content-based filtering (product text and metadata).
The whole stack runs in Docker containers and is deployed on an Ubuntu server.

This is the common project for two of our courses this semester: the **Recommendation** course and the **Cloud** course.

## Repository layout

| Folder         | What goes here                                                          |
| -------------- | ----------------------------------------------------------------------- |
| `data/`        | Scripts that download and prepare the dataset. **Data files are never committed.** |
| `recommender/` | Model code: collaborative, content-based and hybrid recommenders.       |
| `api/`         | Backend service that serves recommendations over HTTP.                  |
| `frontend/`    | The website (React). See [`frontend/README.md`](frontend/README.md).    |
| `docker/`      | Dockerfiles, the Nginx config and the database scripts. `docker-compose.yml` is at the root. |
| `docs/`        | Reports, diagrams and design notes.                                     |
| `deploy/`      | Server setup scripts. See [docs/server.md](docs/server.md) for the AWS server. |

## Getting started

### Requirements

- [Git](https://git-scm.com/downloads)
- [Docker](https://docs.docker.com/get-docker/) (Docker Desktop on Windows/macOS, Docker Engine on Ubuntu)

### 1. Clone the repo

```bash
git clone https://github.com/Abdelmanemm/recommendation_cloud_project.git
cd recommendation_cloud_project
```

### 2. Check Docker works ("hello world")

```bash
docker build -t rec-cloud-hello -f docker/Dockerfile.hello .
docker run --rm rec-cloud-hello
```

You should see:

```
Hello from the Recommendation & Cloud project - setup works!
```

### 3. Run the app

**Full step-by-step guide: [`docs/run.md`](docs/run.md)**: what to install, how to get the data, every `.env` setting, logging in, stopping and restarting, and common problems.

The whole app (database, API, website and Nginx) runs with Docker Compose. You need the clean data in `data/clean` ([how to get it](docs/run.md#2-get-the-code-and-the-dataset)).

```bash
cp .env.example .env                  # then set AUTH_SECRET_KEY in .env
docker compose up -d --build --wait   # build and start the app
docker compose run --rm loader        # load the data (first time only)
docker compose run --rm trainer       # train the models
```

Open http://localhost. The API is at http://localhost/api/ (try it at http://localhost/api/docs). The live demo is at https://recomart.azteac.com. See [`docs/docker.md`](docs/docker.md) for every service and setting.

Steps 4 and 5 below run the trainer and the API without Docker, for development.

### 4. Train the models

With the database running and loaded, one command trains all models and saves them for the API:

```bash
pip install -r requirements-trainer.txt
python -m recommender.train
```

Retrain any time, also while the app is running: the API switches to the new models without a restart. See [`docs/trainer.md`](docs/trainer.md).

### 5. Run the API

```bash
pip install -r requirements-api.txt -r requirements-trainer.txt
export DATABASE_URL='postgresql://rec:rec_dev_password@127.0.0.1:5432/rec'
export AUTH_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m uvicorn api.main:app --port 8000
```

Open http://localhost:8000/docs to try it. [`docs/api.md`](docs/api.md) lists every endpoint with examples.

## The dataset

We use the **Grocery and Gourmet Food** category of [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/) (Hou et al., 2024): the 5-core ratings file and the item metadata file.
Download them (about 1.6 GB, needs Python 3.8+) with:

```bash
python data/download_data.py
```

The files go into `data/raw/`, which is in `.gitignore`, so they are never pushed to GitHub.
See [`data/README.md`](data/README.md) for what each file contains, the licence and terms, and how to cite the dataset.

## The database

The data lives in PostgreSQL, running in Docker. Start it with one command and load the data with a script:

```bash
docker compose -f docker/docker-compose.db.yml up -d --wait
python data/load_to_postgres.py
```

See [`docs/database.md`](docs/database.md) for the setup steps, the tables and the `is_synthetic` flag.

## How we work

1. **Never push straight to `main`.** Create a branch for each task:
   ```bash
   git checkout main && git pull
   git checkout -b <your-name>/nbd-<issue-number>-short-description
   ```
2. Commit your work and push the branch:
   ```bash
   git push -u origin <branch-name>
   ```
3. **Open a pull request** into `main` and link the Linear issue (for example `NBD-33`) in the title or description.
4. **At least one teammate reviews and approves** the pull request before it is merged.
5. After merging, delete the branch.

Other rules:

- Do not commit datasets, trained models, `.env` files or secrets.
- Keep pull requests small: one task per pull request.
