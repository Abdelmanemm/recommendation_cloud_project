"""Tests for the B2 API (NBD-52).

The unit tests run anywhere. The integration tests need a PostgreSQL database:
point B2_TEST_DATABASE_URL (or B1_TEST_DATABASE_URL) at a development database.
Each run creates and removes its own schema, trains every model in the registry
on a small made-up dataset with the real trainer (recommender/train.py), and
starts the API on those models, as in production.

    python -m unittest discover -s tests -p test_b2_api.py -v
"""

import importlib.util
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.getenv("B2_TEST_DATABASE_URL") or os.getenv("B1_TEST_DATABASE_URL")
SECRET = "test-signing-key-" * 3
ADMIN = "admin@example.com"

N_USERS = 60
WORDS = ("coffee", "tea", "chocolate", "honey", "pasta", "rice", "olive", "spice")
CATEGORIES = ("Grocery & Gourmet Food > Beverages > Coffee", "Grocery & Gourmet Food > Beverages > Tea",
              "Grocery & Gourmet Food > Snacks", "Grocery & Gourmet Food > Pantry")


def load_d4():
    spec = importlib.util.spec_from_file_location("d4", ROOT / "data" / "generate_demographics.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SignupValuesTests(unittest.TestCase):
    def test_signup_values_are_the_d4_values(self):
        from api import auth

        d4 = load_d4()
        self.assertEqual(tuple(d4.AGE_GROUPS), auth.AGE_GROUPS)
        self.assertEqual(tuple(d4.GENDERS), auth.GENDERS)
        self.assertEqual(tuple(d4.CITIES), auth.CITIES)

    def test_registration_matches_case_and_spaces_and_rejects_other_values(self):
        from pydantic import ValidationError

        from api.auth import Registration

        base = {"email": "a@example.com", "password": "long-enough-1"}
        ok = Registration(**base, age_group=" 45+ ", gender="FEMALE", city="port  said")
        self.assertEqual(("45+", "female", "Port Said"), (ok.age_group, ok.gender, ok.city))
        for field, bad in (("age_group", "30"), ("gender", "robot"), ("city", "Paris"), ("city", 7)):
            values = {"age_group": "18-24", "gender": "male", "city": "Cairo", field: bad}
            with self.subTest(field=field, value=bad), self.assertRaises(ValidationError):
                Registration(**base, **values)


def make_dataset():
    """60 users, 40 items, about 12 ratings per user; users 1-30 female, 31-60 male."""
    rng = random.Random(7)
    items = []
    for item_id in range(1, 41):
        word = WORDS[item_id % len(WORDS)]
        other = WORDS[(item_id * 3) % len(WORDS)]
        items.append((item_id, f"Organic {word} {other} pack {item_id}", CATEGORIES[item_id % 4],
                      round(2 + item_id * 1.5, 2) if item_id % 10 else None,
                      ("Acme", "NatureFresh", "TeaHouse")[item_id % 3],
                      f"A {word} product with {other} flavour"))
    ratings = []
    for user_id in range(1, N_USERS + 1):
        # Women lean towards items 1-20, men towards 21-40, so the groups differ.
        favourites = range(1, 21) if user_id <= 30 else range(21, 41)
        picked = rng.sample(list(favourites), 9) + rng.sample(range(1, 41), 3)
        for k, item_id in enumerate(dict.fromkeys(picked)):
            ratings.append((user_id, item_id, rng.choice((3, 4, 5, 5)), 1_600_000_000_000 + k))
    return items, ratings


@unittest.skipUnless(TEST_DATABASE_URL, "requires a PostgreSQL test database")
class B2IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg2
        from psycopg2 import sql

        from recommender import train

        cls.admin_db = psycopg2.connect(TEST_DATABASE_URL)
        cls.addClassCleanup(cls.admin_db.close)
        cls.admin_db.autocommit = True
        schema = sql.Identifier(f"b2_test_{uuid4().hex}")
        with cls.admin_db.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(schema))

        def drop_schema():
            with cls.admin_db.cursor() as cur:
                cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))

        cls.addClassCleanup(drop_schema)
        cls.dsn = psycopg2.extensions.make_dsn(TEST_DATABASE_URL, options=f"-c search_path={schema.strings[0]}")
        cls.db = psycopg2.connect(cls.dsn)
        cls.addClassCleanup(cls.db.close)
        items, ratings = make_dataset()
        with cls.db, cls.db.cursor() as cur:
            for name in ("01_schema.sql", "02_app_accounts.sql", "03_catalog.sql", "03_catalog.sql"):
                cur.execute((ROOT / "docker" / "postgres" / "init" / name).read_text())
            for user_id in range(1, N_USERS + 1):
                cur.execute("INSERT INTO users (user_id) VALUES (%s)", (user_id,))
                cur.execute(
                    "INSERT INTO user_demographics VALUES (%s, '25-34', %s, 'Cairo', TRUE)",
                    (user_id, "female" if user_id <= 30 else "male"),
                )
            cur.executemany("INSERT INTO items VALUES (%s, %s, %s, %s, %s, %s)", items)
            cur.executemany('INSERT INTO ratings (user_id, item_id, rating, "time") VALUES (%s, %s, %s, %s)',
                            ratings)
        cls.ratings = ratings

        cls.models_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.models_dir.cleanup)
        train.train(train.load_from_database(cls.dsn), cls.models_dir.name, source="test", log=lambda *_: None)

        env = patch.dict(os.environ, {
            "DATABASE_URL": cls.dsn, "AUTH_SECRET_KEY": SECRET, "ADMIN_EMAILS": f" {ADMIN.upper()} ",
            "MODELS_DIR": cls.models_dir.name, "MODEL_POLL_SECONDS": "0",
        })
        env.start()
        cls.addClassCleanup(env.stop)
        cls.client = cls.start_client()

    @classmethod
    def start_client(cls):
        from fastapi.testclient import TestClient

        from api.main import app

        client = TestClient(app)
        client.__enter__()  # runs the startup: loads the models
        cls.addClassCleanup(client.__exit__, None, None, None)
        return client

    # ------------------------------------------------------------ helpers

    def register(self, email, gender="female"):
        response = self.client.post("/register", json={
            "email": email, "password": "demo-password-123",
            "age_group": "25-34", "gender": gender, "city": "Cairo",
        })
        self.assertEqual(201, response.status_code, response.text)
        return response.json()

    @staticmethod
    def auth(token):
        return {"Authorization": f"Bearer {token}"}

    def token_for_dataset_user(self, user_id):
        from api.auth import token_for

        return token_for(user_id, SECRET).access_token

    def rated_by(self, user_id):
        return {i for u, i, _, _ in self.ratings if u == user_id}

    def all_item_ids(self, body):
        return [item["item_id"] for row in body["rows"] for item in row["items"]]

    # -------------------------------------------------------------- tests

    def test_health_reports_the_loaded_models(self):
        response = self.client.get("/health")
        self.assertEqual(200, response.status_code)
        body = response.json()
        self.assertEqual("ok", body["status"])
        self.assertIsNotNone(body["model_version"])
        for name in ("popular", "knowledge", "content", "mf", "demographic", "collaborative"):
            self.assertIn(name, body["models"])
        self.assertEqual({}, body["load_errors"])

    def test_items_browse_search_filter_and_page(self):
        body = self.client.get("/items", params={"limit": 5}).json()
        with self.db, self.db.cursor() as cur:
            cur.execute("SELECT count(*) FROM items")
            self.assertEqual(cur.fetchone()[0], body["total"])
        self.assertEqual(5, len(body["items"]))
        counts = [item["rating_count"] for item in body["items"]]
        self.assertEqual(sorted(counts, reverse=True), counts)
        self.assertEqual({"item_id", "title", "category", "price", "brand", "avg_rating", "rating_count"},
                         set(body["items"][0]))

        second = self.client.get("/items", params={"limit": 5, "offset": 5}).json()
        self.assertFalse({i["item_id"] for i in body["items"]} & {i["item_id"] for i in second["items"]})

        coffee = self.client.get("/items", params={"q": "COFFEE", "limit": 100}).json()
        self.assertGreater(coffee["total"], 0)
        self.assertTrue(all("coffee" in i["title"].lower() for i in coffee["items"]))
        self.assertEqual(0, self.client.get("/items", params={"q": "100%_"}).json()["total"])

        tea = self.client.get("/items", params={"category": "tea", "max_price": 40, "limit": 100}).json()
        self.assertGreater(tea["total"], 0)
        for item in tea["items"]:
            self.assertTrue(item["category"].endswith("> Tea"))
            self.assertLessEqual(item["price"], 40)

        brand = self.client.get("/items", params={"brand": "acme", "sort": "price_asc", "limit": 100}).json()
        self.assertTrue(all(i["brand"] == "Acme" for i in brand["items"]))
        prices = [i["price"] for i in brand["items"] if i["price"] is not None]
        self.assertEqual(sorted(prices), prices)

        self.assertEqual(422, self.client.get("/items", params={"min_price": 9, "max_price": 1}).status_code)
        self.assertEqual(422, self.client.get("/items", params={"sort": "random"}).status_code)

    def test_item_details_and_my_rating(self):
        response = self.client.get("/items/3")
        self.assertEqual(200, response.status_code)
        item = response.json()
        self.assertEqual(3, item["item_id"])
        self.assertIn("description", item)
        self.assertNotIn("my_rating", item)
        self.assertEqual(404, self.client.get("/items/999").status_code)

        token = self.register("b2-details@example.com")["access_token"]
        self.assertIsNone(self.client.get("/items/3", headers=self.auth(token)).json()["my_rating"])
        self.client.put("/items/3/rating", json={"rating": 4}, headers=self.auth(token))
        self.assertEqual(4, self.client.get("/items/3", headers=self.auth(token)).json()["my_rating"])
        self.assertEqual(401, self.client.get("/items/3", headers=self.auth("not-a-token")).status_code)

    def test_filters_lists_categories_brands_and_prices(self):
        body = self.client.get("/filters").json()
        names = [c["name"] for c in body["categories"]]
        self.assertEqual("Grocery & Gourmet Food", names[0])
        self.assertIn("Tea", names)
        self.assertEqual({"Acme", "NatureFresh", "TeaHouse"}, {b["name"] for b in body["brands"]})
        self.assertLess(body["price"]["min"], body["price"]["max"])

    def test_similar_items_come_from_the_content_model(self):
        body = self.client.get("/similar/5", params={"n": 4}).json()
        self.assertEqual("content", body["source"])
        self.assertTrue(0 < len(body["items"]) <= 4)
        self.assertNotIn(5, [i["item_id"] for i in body["items"]])
        for item in body["items"]:
            self.assertTrue(item["title"] and item["reason"])
        self.assertEqual(404, self.client.get("/similar/999").status_code)

    def test_help_me_choose_uses_the_knowledge_model(self):
        response = self.client.post("/help-me-choose", json={
            "category": "Coffee", "max_price": 50, "n": 5})
        self.assertEqual(200, response.status_code, response.text)
        body = response.json()
        self.assertEqual("knowledge", body["source"])
        self.assertTrue(body["items"])
        for item in body["items"]:
            self.assertTrue(item["category"].endswith("Coffee"))
            self.assertLessEqual(item["price"], 50)
            self.assertEqual("Matches your choices", item["reason"])
        self.assertEqual(422, self.client.post("/help-me-choose", json={"min_price": 5, "max_price": 1}).status_code)
        self.assertEqual(422, self.client.post("/help-me-choose", json={"n": 0}).status_code)

    def test_guest_gets_only_popular_items(self):
        body = self.client.get("/recommendations").json()
        self.assertIsNone(body["user_id"])
        self.assertEqual(["popular"], [row["key"] for row in body["rows"]])
        self.assertEqual(10, len(body["rows"][0]["items"]))

    def test_dataset_user_gets_labelled_rows_without_rated_items(self):
        token = self.token_for_dataset_user(5)
        body = self.client.get("/recommendations", params={"n": 5}, headers=self.auth(token)).json()
        keys = [row["key"] for row in body["rows"]]
        self.assertEqual("hybrid", keys[0])
        self.assertIn("mf", keys)
        self.assertIn("popular", keys)
        self.assertIsNotNone(body["model_version"])
        rated = self.rated_by(5)
        for row in body["rows"]:
            self.assertTrue(row["title"])
            self.assertLessEqual(len(row["items"]), 5)
            ids = [item["item_id"] for item in row["items"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertFalse(rated & set(ids), row["key"])
            for item in row["items"]:
                self.assertTrue(item["reason"])
                self.assertIn("score", item)

        # An item rated after the last retrain disappears too. (Dataset users have no
        # account, so the rating route refuses them: write the rating directly.)
        new_item = body["rows"][0]["items"][0]["item_id"]
        with self.db, self.db.cursor() as cur:
            cur.execute("INSERT INTO ratings VALUES (5, %s, 5, 4000000000000)", (new_item,))
        again = self.client.get("/recommendations", params={"n": 5}, headers=self.auth(token)).json()
        self.assertNotIn(new_item, self.all_item_ids(again))

    def test_new_user_gets_demographic_rows_then_mf_after_rating(self):
        account = self.register("b2-new-user@example.com", gender="male")
        headers = self.auth(account["access_token"])
        body = self.client.get("/recommendations", headers=headers).json()
        self.assertEqual(account["user_id"], body["user_id"])
        rows = {row["key"]: row for row in body["rows"]}
        self.assertEqual({"hybrid", "demographic", "popular"}, set(rows))
        demographic = [i["item_id"] for i in rows["demographic"]["items"]]
        self.assertTrue(demographic)
        # The men in the dataset mostly rated items 21-40.
        self.assertGreater(sum(i > 20 for i in demographic), len(demographic) / 2)
        self.assertTrue(all(i["reason"] == "Popular with people like you" for i in rows["demographic"]["items"]))

        for item_id in (22, 25):
            response = self.client.put(f"/items/{item_id}/rating", json={"rating": 5}, headers=headers)
            self.assertEqual(200, response.status_code)
        body = self.client.get("/recommendations", headers=headers).json()
        self.assertIn("mf", [row["key"] for row in body["rows"]])
        self.assertFalse({22, 25} & set(self.all_item_ids(body)))

    def test_admin_adds_an_item(self):
        item = {"title": "  New Cold Brew Coffee  ", "category": "Grocery & Gourmet Food > Beverages > Coffee",
                "price": 9.5, "brand": "Acme", "description": "Smooth coffee"}
        self.assertEqual(401, self.client.post("/admin/items", json=item).status_code)
        user = self.register("b2-not-admin@example.com")
        self.assertEqual(403, self.client.post("/admin/items", json=item,
                                               headers=self.auth(user["access_token"])).status_code)

        admin = self.register(ADMIN)
        response = self.client.post("/admin/items", json=item, headers=self.auth(admin["access_token"]))
        self.assertEqual(201, response.status_code, response.text)
        created = response.json()
        self.assertGreaterEqual(created["item_id"], 1_000_000_000)
        self.assertEqual("New Cold Brew Coffee", created["title"])
        self.assertEqual(9.5, created["price"])
        self.assertEqual(created["title"], self.client.get(f"/items/{created['item_id']}").json()["title"])

        # The models have not seen it yet: similar items come from the same category.
        similar = self.client.get(f"/similar/{created['item_id']}").json()
        self.assertEqual("category", similar["source"])
        self.assertTrue(similar["items"])
        self.assertTrue(all(i["category"].endswith("Coffee") for i in similar["items"]))

        rated = self.client.put(f"/items/{created['item_id']}/rating", json={"rating": 5},
                                headers=self.auth(user["access_token"]))
        self.assertEqual(200, rated.status_code)
        self.assertEqual(422, self.client.post("/admin/items", json={"title": " "},
                                               headers=self.auth(admin["access_token"])).status_code)

    def test_signup_only_accepts_d4_values(self):
        response = self.client.post("/register", json={
            "email": "b2-bad-city@example.com", "password": "demo-password-123",
            "age_group": "25-34", "gender": "female", "city": "Paris"})
        self.assertEqual(422, response.status_code)
        options = self.client.get("/signup-options").json()
        self.assertIn("Port Said", options["city"])
        account = self.client.post("/register", json={
            "email": "b2-canonical@example.com", "password": "demo-password-123",
            "age_group": "45+", "gender": "MALE", "city": "port said"}).json()
        me = self.client.get("/me", headers=self.auth(account["access_token"])).json()
        self.assertEqual({"age_group": "45+", "gender": "male", "city": "Port Said"}, me["profile"])
        self.assertEqual([], me["ratings"])

    def test_without_models_everything_falls_back_to_the_database(self):
        with tempfile.TemporaryDirectory() as empty, \
                patch.dict(os.environ, {"MODELS_DIR": empty}):
            from fastapi.testclient import TestClient

            from api.main import app

            trained = app.state.models
            self.addCleanup(setattr, app.state, "models", trained)  # the other tests use the trained models
            with TestClient(app) as client:
                health = client.get("/health").json()
                self.assertEqual([], health["models"])
                self.assertIsNone(health["model_version"])

                token = self.token_for_dataset_user(7)
                body = client.get("/recommendations", headers=self.auth(token)).json()
                self.assertEqual(["popular"], [row["key"] for row in body["rows"]])
                self.assertFalse(self.rated_by(7) & set(self.all_item_ids(body)))

                choice = client.post("/help-me-choose", json={"brand": "TeaHouse"}).json()
                self.assertEqual("popular", choice["source"])
                self.assertTrue(choice["items"])
                self.assertTrue(all(i["brand"] == "TeaHouse" for i in choice["items"]))

                similar = client.get("/similar/5").json()
                self.assertEqual("category", similar["source"])
                self.assertTrue(similar["items"])


if __name__ == "__main__":
    unittest.main()
