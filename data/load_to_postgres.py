#!/usr/bin/env python3
"""Load the clean data files into PostgreSQL (NBD-44, D5).

Reads these Parquet files from ``data/clean`` (made by NBD-40 and NBD-42):

    users.parquet               user_id
    items.parquet               item_id, title, category, price, brand, description
    users_demographics.parquet  user_id, age_group, gender, city, is_synthetic
    ratings.parquet             user_id, item_id, rating, time

and writes them to the tables ``users``, ``items``, ``user_demographics`` and
``ratings`` (see docker/postgres/init/01_schema.sql).

It is safe to run again: rows that are already in the database are skipped.
Everything is loaded in one transaction, so a failure leaves the database
unchanged.

Usage (from the repository root, after starting the database):

    python data/load_to_postgres.py
    python data/load_to_postgres.py --data-dir data/clean

Connection settings come from DATABASE_URL, or from POSTGRES_HOST, POSTGRES_PORT,
POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB (defaults match docker-compose.db.yml).

Needs: pandas, pyarrow and psycopg2 (see requirements-data.txt).
"""

from __future__ import annotations

import argparse
import io
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import psycopg2
import pyarrow.parquet as pq

CHUNK_ROWS = 100_000


@dataclass(frozen=True)
class Table:
    name: str
    filename: str
    columns: tuple      # all columns the table can take from the file
    required: tuple     # columns the file must have


# Order matters: ratings and demographics refer to users and items.
TABLES = [
    Table("users", "users.parquet", ("user_id",), ("user_id",)),
    Table(
        "items", "items.parquet",
        ("item_id", "title", "category", "price", "brand", "description"),
        ("item_id", "title"),
    ),
    Table(
        "user_demographics", "users_demographics.parquet",
        ("user_id", "age_group", "gender", "city", "is_synthetic"),
        ("user_id", "is_synthetic"),
    ),
    Table("ratings", "ratings.parquet", ("user_id", "item_id", "rating", "time"), ("user_id", "item_id", "rating", "time")),
]


def connect():
    url = os.getenv("DATABASE_URL")
    if url:
        conn = psycopg2.connect(url)
    else:
        conn = psycopg2.connect(
            host=os.getenv("POSTGRES_HOST", "localhost"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            user=os.getenv("POSTGRES_USER", "rec"),
            password=os.getenv("POSTGRES_PASSWORD", "rec_dev_password"),
            dbname=os.getenv("POSTGRES_DB", "rec"),
        )
    conn.set_client_encoding("UTF8")  # titles and descriptions contain non-ASCII text
    return conn


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def load_table(cur, data_dir: Path, table: Table) -> None:
    path = data_dir / table.filename
    if not path.exists():
        hint = " Run python data/generate_demographics.py first." if table.name == "user_demographics" else ""
        sys.exit(f"Cannot find {path}.{hint} See data/README.md for how to get the clean files.")

    available = pq.read_schema(path).names
    missing = [c for c in table.required if c not in available]
    if missing:
        sys.exit(f"{path} is missing required columns: {missing}")
    use = [c for c in table.columns if c in available]
    cols = ", ".join(quote(c) for c in use)

    df = pd.read_parquet(path, columns=use)
    # Same column types as the real table, but no keys: duplicates are handled by the INSERT below.
    cur.execute(f"CREATE TEMP TABLE stage (LIKE {quote(table.name)})")
    copy_sql = f"COPY stage ({cols}) FROM STDIN WITH (FORMAT csv)"
    for start in range(0, len(df), CHUNK_ROWS):
        buf = io.StringIO()
        # Missing values are written as empty fields, which COPY reads as NULL.
        df.iloc[start:start + CHUNK_ROWS].to_csv(buf, index=False, header=False)
        buf.seek(0)
        cur.copy_expert(copy_sql, buf)

    cur.execute(f"INSERT INTO {quote(table.name)} ({cols}) SELECT {cols} FROM stage ON CONFLICT DO NOTHING")
    inserted = cur.rowcount
    cur.execute("DROP TABLE stage")
    print(f"  {table.name:<18} {inserted:>9,} new rows, {len(df) - inserted:>9,} already there")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=Path("data/clean"), help="folder with the Parquet files")
    args = parser.parse_args()

    try:
        conn = connect()
    except psycopg2.OperationalError as exc:
        sys.exit(
            f"Cannot connect to the database: {exc}\n"
            "Start it with: docker compose -f docker/docker-compose.db.yml up -d --wait"
        )
    try:
        with conn, conn.cursor() as cur:  # one transaction: commit at the end, roll back on error
            print(f"Loading from {args.data_dir} ...")
            for table in TABLES:
                load_table(cur, args.data_dir, table)
        print("Done.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
