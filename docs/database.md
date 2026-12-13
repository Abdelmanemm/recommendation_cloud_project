# Database (NBD-44)

The project uses **PostgreSQL 16** in a Docker container. Everyone gets the same setup from one Compose file.

> This page runs **only the database**, for working on the data and the models. To run the whole app (database, API and website), use the root `docker-compose.yml` instead: see [docker.md](docker.md). Don't run both at once: they use the same port and **separate** data volumes.

## Start the database and load the data

You need Docker and Python 3.8+. From the repository root:

```bash
# 1. Install the packages for the data scripts (once)
pip install -r requirements-data.txt

# 2. Get the clean files into data/clean (see data/README.md), then make the fake demographics (NBD-42)
python data/generate_demographics.py

# 3. Start the database (one command)
docker compose -f docker/docker-compose.db.yml up -d --wait

# 4. Load the data (about 10 seconds)
python data/load_to_postgres.py
```

The defaults work without any setup (user `rec`, password `rec_dev_password`, database `rec`, port 5432). To change them, copy `.env.example` to `.env` and add `--env-file .env` to the `docker compose` command. The loader reads the same settings from the environment (`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`), or from one `DATABASE_URL`.

If port 5432 is already used on your machine, set `POSTGRES_PORT` to another port, for example `5433`, both for Docker and for the loader.

The database port is only open on `127.0.0.1`, so it cannot be reached from the network.

## Read the tables

```bash
docker compose -f docker/docker-compose.db.yml exec db psql -U rec -d rec -c "SELECT count(*) FROM ratings;"
```

## Tables

The columns follow section 2 of [`model-interface-spec.md`](model-interface-spec.md).

| Table | Key | Columns |
| ----- | --- | ------- |
| `users` | `user_id` | |
| `user_demographics` | `user_id` | `age_group`, `gender`, `city`, `is_synthetic` |
| `items` | `item_id` | `title`, `category`, `price`, `brand`, `description` |
| `ratings` | `(user_id, item_id)` | `rating` (1 to 5), `time` (Unix time in milliseconds) |

| `item_stats` | `item_id` | `rating_count`, `rating_sum`. Filled and kept up to date by triggers on `ratings`, for the API's item lists. Never write it yourself |

The view `users_with_demographics` joins `users` and `user_demographics`. It gives the `users` table exactly as the spec describes it for the models. A user without a demographics row counts as real (`is_synthetic = FALSE`) with empty demographics.

### The `is_synthetic` flag

`is_synthetic` is `TRUE` for dataset users: their age group, gender and city are fake (see [Fake demographics](../data/README.md#fake-demographics-nbd-42)). Real people who sign up in the app give real values and are stored with `is_synthetic = FALSE`. Use the flag to tell the two apart.

## Changes for the app (apply once to an existing database)

A new database gets every file in `docker/postgres/init/` automatically. A database created before a file was added needs it applied by hand. Both files are safe to run again.

```bash
docker compose -f docker/docker-compose.db.yml exec -T db psql -v ON_ERROR_STOP=1 -U rec -d rec < docker/postgres/init/02_app_accounts.sql
docker compose -f docker/docker-compose.db.yml exec -T db psql -v ON_ERROR_STOP=1 -U rec -d rec < docker/postgres/init/03_catalog.sql
```

`02_app_accounts.sql` adds the accounts (B1). `03_catalog.sql` adds the IDs for items added in the app and the `item_stats` table (B2, [api.md](api.md)). It fills `item_stats` from the ratings already loaded, in a few seconds.

## Good to know

- **Running the loader again is safe.** Rows that are already in the database are skipped. Everything loads in one transaction, so if something fails, the database stays unchanged.
- **The schema is created once**, the first time the container starts with an empty volume. After a change to `docker/postgres/init/01_schema.sql`, start again from scratch (below).
- **Missing values** (for example items without a price) are stored as `NULL`.
- **Start again from scratch** (this deletes all data in the database):

  ```bash
  docker compose -f docker/docker-compose.db.yml down -v
  ```
