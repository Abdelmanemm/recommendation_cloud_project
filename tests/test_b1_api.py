import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4


@unittest.skipUnless(os.getenv("B1_TEST_DATABASE_URL"), "requires a PostgreSQL test database")
class B1IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg2
        from fastapi.testclient import TestClient
        from psycopg2 import sql

        from api.main import app

        cls.admin = psycopg2.connect(os.environ["B1_TEST_DATABASE_URL"])
        cls.addClassCleanup(cls.admin.close)
        cls.admin.autocommit = True
        schema = f"b1_test_{uuid4().hex}"
        identifier = sql.Identifier(schema)
        with cls.admin.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))

        def drop_schema():
            with cls.admin.cursor() as cur:
                cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))

        cls.addClassCleanup(drop_schema)
        dsn = psycopg2.extensions.make_dsn(cls.admin.dsn, options=f"-c search_path={schema}")
        env = patch.dict(os.environ, {"DATABASE_URL": dsn, "AUTH_SECRET_KEY": "test-signing-key-" * 3})
        env.start()
        cls.addClassCleanup(env.stop)
        cls.db = psycopg2.connect(dsn)
        cls.addClassCleanup(cls.db.close)
        root = Path(__file__).resolve().parents[1]
        with cls.db, cls.db.cursor() as cur:
            for name in ("01_schema.sql", "02_app_accounts.sql", "02_app_accounts.sql"):
                cur.execute((root / "docker" / "postgres" / "init" / name).read_text())
            cur.execute("INSERT INTO users (user_id) VALUES (1)")
            cur.execute(
                "INSERT INTO user_demographics (user_id, age_group, is_synthetic) "
                "VALUES (1, '25-34', TRUE)"
            )
            cur.execute("INSERT INTO items (item_id, title) VALUES (10, 'Demo product')")
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)

    def register(self, email):
        return self.client.post("/register", json={
            "email": email, "password": "demo-password-123",
            "age_group": "18-24", "gender": "Female", "city": "Cairo",
        })

    def test_registration_saves_real_demographics_and_hash(self):
        response = self.register("b1-register@example.com")
        self.assertEqual(201, response.status_code)
        body = response.json()
        self.assertEqual("bearer", body["token_type"])
        self.assertGreaterEqual(body["user_id"], 1_000_000_000)
        with self.db, self.db.cursor() as cur:
            cur.execute(
                "SELECT age_group, gender, city, is_synthetic, password_hash "
                "FROM users_with_demographics JOIN app_accounts USING (user_id) WHERE user_id = %s",
                (body["user_id"],),
            )
            age_group, gender, city, is_synthetic, password_hash = cur.fetchone()
            self.assertEqual(("18-24", "female", "Cairo", False), (age_group, gender, city, is_synthetic))
            self.assertTrue(password_hash.startswith("$argon2id$"))
            cur.execute("SELECT is_synthetic FROM users_with_demographics WHERE user_id = 1")
            self.assertEqual((True,), cur.fetchone())

    def test_duplicate_registration_does_not_leave_a_user_behind(self):
        self.assertEqual(201, self.register("b1-duplicate@example.com").status_code)
        with self.db, self.db.cursor() as cur:
            cur.execute("SELECT count(*) FROM users")
            before = cur.fetchone()[0]
        self.assertEqual(409, self.register("B1-duplicate@EXAMPLE.COM").status_code)
        with self.db, self.db.cursor() as cur:
            cur.execute("SELECT count(*) FROM users")
            self.assertEqual(before, cur.fetchone()[0])

    def test_login_checks_password_and_uses_canonical_email(self):
        registered = self.register("b1-login@example.com").json()
        good = self.client.post("/login", json={
            "email": "B1-Login@EXAMPLE.COM", "password": "demo-password-123",
        })
        self.assertEqual(200, good.status_code)
        self.assertEqual(registered["user_id"], good.json()["user_id"])
        wrong = self.client.post("/login", json={
            "email": "b1-login@example.com", "password": "wrong",
        })
        missing = self.client.post("/login", json={
            "email": "not-a-user@example.com", "password": "wrong",
        })
        self.assertEqual(401, wrong.status_code)
        self.assertEqual(wrong.json(), missing.json())

    def test_rating_authentication_and_insert_then_update(self):
        import jwt

        user = self.register("b1-rating@example.com").json()
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        url = "/items/10/rating"
        self.assertEqual(401, self.client.put(url, json={"rating": 3}).status_code)
        expired = jwt.encode({
            "sub": str(user["user_id"]), "iss": "rec-cloud",
            "iat": datetime.now(timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),
        }, os.environ["AUTH_SECRET_KEY"], algorithm="HS256")
        self.assertEqual(401, self.client.put(
            url, json={"rating": 3}, headers={"Authorization": f"Bearer {expired}"}
        ).status_code)
        for value in (3, 5):
            response = self.client.put(url, json={"rating": value}, headers=headers)
            self.assertEqual(200, response.status_code)
            self.assertEqual(value, response.json()["rating"])
        self.assertEqual(422, self.client.put(url, json={"rating": 6}, headers=headers).status_code)
        self.assertEqual(404, self.client.put(
            "/items/999/rating", json={"rating": 3}, headers=headers
        ).status_code)
        with self.db, self.db.cursor() as cur:
            cur.execute("SELECT rating FROM ratings WHERE user_id = %s AND item_id = 10", (user["user_id"],))
            self.assertEqual([(5,)], cur.fetchall())

    def test_demo_seed_is_idempotent(self):
        from contextlib import redirect_stdout
        from io import StringIO

        from api.seed_demo_accounts import main

        output = StringIO()
        with redirect_stdout(output):
            main()
            main()
        lines = output.getvalue().splitlines()
        self.assertEqual(2, sum(line.startswith("User ") for line in lines))
        self.assertEqual(2, sum("already exists" in line for line in lines))
        for line in lines[:2]:
            _, credentials = line.split(": ", 1)
            email, password = credentials.split(" / ")
            response = self.client.post("/login", json={"email": email, "password": password})
            self.assertEqual(200, response.status_code)
