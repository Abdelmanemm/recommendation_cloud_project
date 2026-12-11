"""Trainer job: train the models and save them for the API (NBD-53, B3).

One command trains every model in recommender/registry.py on the data in the
PostgreSQL database (NBD-44) and saves them as a new model version:

    python -m recommender.train                    # all models, data from the database
    python -m recommender.train --models mf,content    # only these; the rest are kept
    python -m recommender.train --source files --data-dir data/clean   # no database
    python -m recommender.train --status           # show the live version

Saved files (MODELS_DIR, default "models", is in .gitignore):

    models/
        CURRENT                      the live version, for example 20261211T020000Z
        versions/20261211T020000Z/
            manifest.json            what was trained, on how much data, how long it took
            mf.pkl, content.pkl, ...

A new version becomes live only after every model in it was trained and saved:
CURRENT is replaced in one step. If training fails, CURRENT is not touched and
the API keeps serving the old models. The API notices the new CURRENT and loads
it without a restart (see recommender/model_store.py).

Database settings come from DATABASE_URL, or from POSTGRES_HOST, POSTGRES_PORT,
POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB, with the same defaults as
docker/docker-compose.db.yml.
"""

import argparse
import json
import os
import pickle
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from recommender import registry

CURRENT_FILE = "CURRENT"
VERSIONS_DIR = "versions"
MANIFEST_FILE = "manifest.json"
LOCK_FILE = ".train.lock"


# ------------------------------------------------------------------ data

def database_url():
    """DATABASE_URL, or a URL built from the POSTGRES_* settings."""
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    return "postgresql://{user}:{password}@{host}:{port}/{db}".format(
        user=os.environ.get("POSTGRES_USER", "rec"),
        password=os.environ.get("POSTGRES_PASSWORD", "rec_dev_password"),
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        db=os.environ.get("POSTGRES_DB", "rec"),
    )


def _query(connection, sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        columns = [c[0] for c in cursor.description]
        return pd.DataFrame(cursor.fetchall(), columns=columns)


def load_from_database(url=None):
    """Read ratings, items and users from PostgreSQL (tables from NBD-44)."""
    import psycopg2  # only needed for this source

    connection = psycopg2.connect(url or database_url())
    try:
        ratings = _query(connection, 'SELECT user_id, item_id, rating, "time" FROM ratings '
                                     "ORDER BY user_id, item_id")
        items = _query(connection, "SELECT item_id, title, category, price, brand, description "
                                   "FROM items ORDER BY item_id")
        users = _query(connection, "SELECT user_id, age_group, gender, city, is_synthetic "
                                   "FROM users_with_demographics ORDER BY user_id")
    finally:
        connection.close()
    return _clean_types({"ratings": ratings, "items": items, "users": users})


def load_from_files(data_dir):
    """Read the clean Parquet files (NBD-40, NBD-42) instead of the database.

    Uses ALL ratings (ratings.parquet), not only the training split: the app
    should learn from everything we know.
    """
    data_dir = Path(data_dir)
    ratings = pd.read_parquet(data_dir / "ratings.parquet")
    items = pd.read_parquet(data_dir / "items.parquet")
    demographics = data_dir / "users_demographics.parquet"
    users = pd.read_parquet(demographics if demographics.exists() else data_dir / "users.parquet")
    for column, empty in (("age_group", None), ("gender", None), ("city", None), ("is_synthetic", False)):
        if column not in users.columns:
            users[column] = empty
    return _clean_types({"ratings": ratings, "items": items, "users": users})


def _clean_types(tables):
    """Same column types whatever the source (the database gives Decimal prices)."""
    ratings = tables["ratings"]
    for column in ("user_id", "item_id", "rating", "time"):
        ratings[column] = ratings[column].astype("int64")
    items = tables["items"]
    items["item_id"] = items["item_id"].astype("int64")
    items["price"] = pd.to_numeric(items["price"].map(lambda v: np.nan if v is None else float(v)),
                                   errors="coerce")
    users = tables["users"]
    users["user_id"] = users["user_id"].astype("int64")
    users["is_synthetic"] = users["is_synthetic"].fillna(False).astype(bool)
    return tables


# ------------------------------------------------------------- versions

def current_version(models_dir):
    path = Path(models_dir) / CURRENT_FILE
    if not path.exists():
        return None
    version = path.read_text(encoding="utf-8").strip()
    return version or None


def read_manifest(models_dir, version):
    path = Path(models_dir) / VERSIONS_DIR / version / MANIFEST_FILE
    return json.loads(path.read_text(encoding="utf-8"))


def _new_version_id(versions_dir, live=None):
    """UTC time, plus -2, -3, ... for several versions in one second. Never reuses a name."""
    base = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    used = {p.name.strip(".").removesuffix(".tmp") for p in versions_dir.iterdir()} | {live}
    same_second = [name for name in used if name and name.split("-")[0] == base]
    if not same_second:
        return base
    last = max(int(name.split("-")[1]) if "-" in name else 1 for name in same_second)
    return f"{base}-{last + 1}"


def _set_current(models_dir, version):
    """Point CURRENT at `version` in one step (readers never see a half-written file)."""
    tmp = Path(models_dir) / f".{CURRENT_FILE}.{os.getpid()}.tmp"
    tmp.write_text(version + "\n", encoding="utf-8")
    os.replace(tmp, Path(models_dir) / CURRENT_FILE)


def _prune(models_dir, keep):
    """Delete old versions, keeping the newest `keep` and always the live one."""
    versions_dir = Path(models_dir) / VERSIONS_DIR
    live = current_version(models_dir)
    finished = [p for p in versions_dir.iterdir()
                if p.is_dir() and not p.name.startswith(".") and (p / MANIFEST_FILE).exists()]
    finished.sort(key=lambda p: (p / MANIFEST_FILE).stat().st_mtime_ns)  # oldest first
    for path in finished[:-keep] if keep > 0 else finished:
        if path.name != live:
            shutil.rmtree(path, ignore_errors=True)


class _Lock:
    """Stops two trainers from running at the same time on one models folder."""

    def __init__(self, models_dir):
        self.path = Path(models_dir) / LOCK_FILE

    def __enter__(self):
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RuntimeError(f"another trainer is running (delete {self.path} if it is not)") from None
        with os.fdopen(fd, "w") as f:
            f.write(str(os.getpid()))
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


# ---------------------------------------------------------------- train

def train(tables, models_dir="models", names=None, keep=3, models=None, source="", log=print):
    """Train models, save them as a new version and make it live. Returns the version.

    names: the models to train (default: all). The other models of the live
    version are copied into the new version unchanged, so it is always complete.
    """
    specs = models if models is not None else registry.MODELS
    models_dir = Path(models_dir)
    versions_dir = models_dir / VERSIONS_DIR
    versions_dir.mkdir(parents=True, exist_ok=True)
    wanted = [registry.get_spec(n, specs) for n in names] if names else list(specs)

    with _Lock(models_dir):
        live = current_version(models_dir)
        live_manifest = read_manifest(models_dir, live) if live else {"models": {}}
        version = _new_version_id(versions_dir, live)
        work = versions_dir / f".{version}.tmp"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()

        ratings = tables["ratings"]
        manifest = {
            "version": version,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data": {"source": source, "ratings": int(len(ratings)),
                     "users": int(ratings["user_id"].nunique()),
                     "items": int(len(tables["items"]))},
            "models": {},
            "skipped": {},
        }
        try:
            for spec in wanted:
                try:
                    model = registry.build(spec)
                except registry.ModelNotAvailable as reason:
                    log(f"  skip  {spec.name:<14} ({spec.task}): {reason}")
                    manifest["skipped"][spec.name] = str(reason)
                    continue
                log(f"  train {spec.name:<14} ({spec.task}) ...")
                start = time.perf_counter()
                registry.fit(spec, model, tables)
                seconds = time.perf_counter() - start
                path = work / f"{spec.name}.pkl"
                with open(path, "wb") as f:
                    pickle.dump(model, f, protocol=pickle.HIGHEST_PROTOCOL)
                manifest["models"][spec.name] = {
                    "file": path.name, "class": spec.target, "task": spec.task,
                    "trained_in": version, "fit_seconds": round(seconds, 2),
                    "size_bytes": path.stat().st_size,
                }
                log(f"        {spec.name:<14} done in {seconds:.1f}s")

            # Keep the models that were not retrained this time.
            for name, info in live_manifest["models"].items():
                if name in manifest["models"] or any(s.name == name for s in wanted):
                    continue
                shutil.copy2(versions_dir / live / info["file"], work / info["file"])
                manifest["models"][name] = info
                log(f"  keep  {name:<14} (from {info['trained_in']})")

            if not manifest["models"]:
                raise RuntimeError("no model was trained")
            (work / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            os.replace(work, versions_dir / version)
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise

        _set_current(models_dir, version)
        _prune(models_dir, keep)
    log(f"Live version: {version} ({len(manifest['models'])} models)")
    return version


# ----------------------------------------------------------------- main

def print_status(models_dir):
    version = current_version(models_dir)
    if version is None:
        print(f"No models in {models_dir} yet. Run: python -m recommender.train")
        return
    manifest = read_manifest(models_dir, version)
    data = manifest["data"]
    print(f"Live version {version}, trained on {data['ratings']:,} ratings "
          f"({data['users']:,} users, {data['items']:,} items) from {data['source']}")
    for name, info in manifest["models"].items():
        print(f"  {name:<14} {info['task']}  trained in {info['trained_in']}  "
              f"{info['fit_seconds']:>7.1f}s  {info['size_bytes'] / 1e6:7.1f} MB")
    for name, reason in manifest.get("skipped", {}).items():
        print(f"  {name:<14} skipped: {reason}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Train the models and save them for the API (NBD-53).")
    parser.add_argument("--source", choices=["db", "files"], default=os.environ.get("TRAIN_SOURCE", "db"),
                        help="where the data comes from (default: db)")
    parser.add_argument("--data-dir", default="data/clean", help="clean Parquet files, for --source files")
    parser.add_argument("--models-dir", default=os.environ.get("MODELS_DIR", "models"),
                        help="where models are saved (default: $MODELS_DIR or models)")
    parser.add_argument("--models", help="comma-separated names to train (default: all), "
                        "for example mf,content")
    parser.add_argument("--keep", type=int, default=3, help="how many versions to keep (default: 3)")
    parser.add_argument("--status", action="store_true", help="show the live version and stop")
    parser.add_argument("--list", action="store_true", help="list the models and stop")
    args = parser.parse_args(argv)

    if args.list:
        for spec in registry.MODELS:
            try:
                registry.model_class(spec)
                state = "available"
            except registry.ModelNotAvailable as reason:
                state = f"not available: {reason}"
            print(f"  {spec.name:<14} {spec.task}  {spec.target}  ({state})")
        return 0
    if args.status:
        print_status(args.models_dir)
        return 0

    names = [n.strip() for n in args.models.split(",") if n.strip()] if args.models else None
    print(f"Reading data from {'the database' if args.source == 'db' else args.data_dir} ...")
    start = time.perf_counter()
    if args.source == "db":
        tables = load_from_database()
        source = "database"
    else:
        tables = load_from_files(args.data_dir)
        source = f"files:{args.data_dir}"
    print(f"  {len(tables['ratings']):,} ratings, {len(tables['items']):,} items, "
          f"{len(tables['users']):,} users ({time.perf_counter() - start:.1f}s)")
    train(tables, args.models_dir, names=names, keep=args.keep, source=source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
