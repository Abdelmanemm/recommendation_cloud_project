"""PostgreSQL operations for app accounts and their ratings."""

import os
from contextlib import closing, contextmanager

import psycopg2


class DuplicateEmail(Exception):
    """The canonical email is already registered."""


class UnknownAccount(Exception):
    """The token refers to an account that no longer exists."""


@contextmanager
def cursor():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set for the API")
    with closing(psycopg2.connect(database_url)) as connection:
        with connection, connection.cursor() as cur:
            yield cur


def create_account(email, password_hash, age_group, gender, city):
    with cursor() as cur:
        cur.execute(
            "INSERT INTO users (user_id) VALUES (nextval('app_user_id_seq')) RETURNING user_id"
        )
        user_id = cur.fetchone()[0]
        cur.execute(
            """
            INSERT INTO app_accounts (user_id, email, password_hash) VALUES (%s, %s, %s)
            ON CONFLICT (email) DO NOTHING RETURNING user_id
            """,
            (user_id, email, password_hash),
        )
        if cur.fetchone() is None:
            raise DuplicateEmail(email)
        cur.execute(
            """
            INSERT INTO user_demographics (user_id, age_group, gender, city, is_synthetic)
            VALUES (%s, %s, %s, %s, FALSE)
            """,
            (user_id, age_group, gender, city),
        )
        return user_id


def find_account(email):
    with cursor() as cur:
        cur.execute(
            "SELECT user_id, password_hash FROM app_accounts WHERE email = %s", (email,)
        )
        return cur.fetchone()


def account_email(user_id):
    with cursor() as cur:
        cur.execute("SELECT email FROM app_accounts WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        return row[0] if row else None


def save_rating(user_id, item_id, rating):
    with cursor() as cur:
        cur.execute(
            "SELECT user_id FROM app_accounts WHERE user_id = %s FOR KEY SHARE", (user_id,)
        )
        if cur.fetchone() is None:
            raise UnknownAccount(user_id)
        cur.execute(
            """
            INSERT INTO ratings (user_id, item_id, rating, "time")
            SELECT %s, item_id, %s, (EXTRACT(EPOCH FROM clock_timestamp()) * 1000)::bigint
            FROM items WHERE item_id = %s
            ON CONFLICT (user_id, item_id) DO UPDATE SET
                rating = EXCLUDED.rating, "time" = EXCLUDED."time"
            RETURNING "time"
            """,
            (user_id, rating, item_id),
        )
        row = cur.fetchone()
        return row[0] if row else None
