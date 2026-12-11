"""Tests for the trainer and the model store (NBD-53, B3)."""

import json
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from recommender import registry
from recommender.base import Recommendation, Recommender
from recommender.model_store import ModelStore
from recommender.train import _clean_types, current_version, load_from_files, main, train

WORDS = ["chips", "tea", "coffee", "salsa", "cookies", "honey", "rice", "pasta"]


def make_tables(n_users=40, n_items=24, seed=0):
    rng = np.random.default_rng(seed)
    items = pd.DataFrame({
        "item_id": range(1, n_items + 1),
        "title": [f"Organic {WORDS[i % len(WORDS)]} pack {i % 3}" for i in range(n_items)],
        "category": [f"Grocery > {WORDS[i % 4]}" for i in range(n_items)],
        "price": [None if i % 5 == 0 else Decimal(f"{3 + i}.50") for i in range(n_items)],
        "brand": [f"Brand{i % 3}" for i in range(n_items)],
        "description": [f"tasty {WORDS[(i + 1) % len(WORDS)]} snack" for i in range(n_items)],
    })
    rows = set()
    for user in range(1, n_users + 1):
        for item in rng.choice(np.arange(1, n_items + 1), size=8, replace=False):
            rows.add((user, int(item)))
    ratings = pd.DataFrame(sorted(rows), columns=["user_id", "item_id"])
    ratings["rating"] = rng.integers(1, 6, size=len(ratings))
    ratings["time"] = 1_600_000_000_000 + np.arange(len(ratings))
    users = pd.DataFrame({
        "user_id": range(1, n_users + 1),
        "age_group": ["18-24", "25-34"] * (n_users // 2),
        "gender": ["F", "M"] * (n_users // 2),
        "city": ["Cairo", "Ismailia"] * (n_users // 2),
        "is_synthetic": [True] * n_users,
    })
    return _clean_types({"ratings": ratings, "items": items, "users": users})


class Broken(Recommender):
    def fit(self, train_data):
        raise ValueError("training failed on purpose")


# Small, fast models only, so the tests take a second.
SPECS = [
    registry.ModelSpec("popular", "recommender.baselines:PopularityBaseline", "NBD-46"),
    registry.ModelSpec("knowledge", "recommender.knowledge_based:KnowledgeBasedRecommender",
                       "NBD-43", ("items",)),
    registry.ModelSpec("content", "recommender.content_based:ContentBasedRecommender",
                       "NBD-48", ("items",)),
    registry.ModelSpec("mf", "recommender.matrix_factorization:M5", "NBD-50",
                       kwargs={"n_factors": 4, "explicit_factors": 4, "n_iterations": 2,
                               "min_item_ratings": 1}),
    registry.ModelSpec("missing", "recommender.does_not_exist:Model", "NBD-00"),
]


def quiet(*args, **kwargs):
    pass


class TrainerTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.tables = make_tables()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_train(self, **kwargs):
        kwargs.setdefault("models", SPECS)
        kwargs.setdefault("log", quiet)
        return train(self.tables, self.dir, **kwargs)

    def test_saves_a_version_and_makes_it_live(self):
        version = self.run_train(source="test")
        self.assertEqual(current_version(self.dir), version)
        folder = self.dir / "versions" / version
        manifest = json.loads((folder / "manifest.json").read_text())
        self.assertEqual(sorted(manifest["models"]), ["content", "knowledge", "mf", "popular"])
        self.assertIn("missing", manifest["skipped"])  # model code not merged yet: skipped
        self.assertEqual(manifest["data"]["ratings"], len(self.tables["ratings"]))
        for info in manifest["models"].values():
            self.assertTrue((folder / info["file"]).exists())
        self.assertFalse(any(p.name.startswith(".") for p in (self.dir / "versions").iterdir()))

    def test_store_serves_the_saved_models(self):
        self.run_train()
        store = ModelStore(self.dir)
        self.assertTrue(store.load())
        self.assertEqual(store.names(), ["content", "knowledge", "mf", "popular"])
        self.assertIsNone(store.get("missing"))
        user = int(self.tables["ratings"]["user_id"].iloc[0])
        for name in ("popular", "content", "mf"):
            recs = store.get(name).recommend(user, n=5)
            self.assertTrue(all(isinstance(r, Recommendation) for r in recs))
            self.assertLessEqual(len(recs), 5)
        self.assertTrue(store.get("knowledge").recommend_by_filters({"max_price": 20.0}, n=3))
        self.assertTrue(1.0 <= store.get("mf").predict(user, 1) <= 5.0)

    def test_retrain_some_models_keeps_the_others_and_store_switches(self):
        first = self.run_train()
        store = ModelStore(self.dir)
        store.load()
        old_mf = store.get("mf")
        self.assertFalse(store.reload_if_changed())  # nothing new yet

        second = self.run_train(names=["popular"])
        self.assertNotEqual(first, second)
        manifest = json.loads((self.dir / "versions" / second / "manifest.json").read_text())
        self.assertEqual(manifest["models"]["popular"]["trained_in"], second)
        self.assertEqual(manifest["models"]["mf"]["trained_in"], first)  # kept, not retrained

        self.assertTrue(store.reload_if_changed())
        self.assertEqual(store.version, second)
        self.assertIsNot(store.get("mf"), old_mf)
        self.assertEqual(store.names(), ["content", "knowledge", "mf", "popular"])

    def test_failed_training_leaves_the_live_version_alone(self):
        good = self.run_train()
        specs = SPECS + [registry.ModelSpec("broken", f"{__name__}:Broken", "NBD-00")]
        with self.assertRaises(ValueError):
            self.run_train(models=specs, names=["popular", "broken"])
        self.assertEqual(current_version(self.dir), good)
        self.assertEqual([p.name for p in (self.dir / "versions").iterdir()], [good])
        self.assertFalse((self.dir / ".train.lock").exists())

    def test_one_damaged_model_does_not_stop_the_others(self):
        self.run_train()
        store = ModelStore(self.dir)
        store.load()
        new = self.run_train(names=["popular"])
        (self.dir / "versions" / new / "popular.pkl").write_bytes(b"not a model")
        self.assertTrue(store.reload_if_changed())
        self.assertEqual(store.version, new)
        self.assertIsNone(store.get("popular"))
        self.assertIn("popular", store.load_errors)
        self.assertIsNotNone(store.get("mf"))

    def test_store_keeps_old_models_if_nothing_in_new_version_loads(self):
        self.run_train(names=["popular"])
        store = ModelStore(self.dir)
        store.load()
        good = store.version
        bad = self.run_train(names=["popular"])
        (self.dir / "versions" / bad / "popular.pkl").write_bytes(b"not a model")
        with self.assertLogs("recommender.model_store", level="ERROR"):
            self.assertFalse(store.reload_if_changed())
        self.assertEqual(store.version, good)
        self.assertIsNotNone(store.get("popular"))
        self.assertFalse(store.reload_if_changed())  # not retried until CURRENT changes

    def test_unknown_model_name_is_an_error(self):
        with self.assertRaises(KeyError):
            self.run_train(names=["nope"])
        self.assertIsNone(current_version(self.dir))

    def test_keeps_only_the_newest_versions(self):
        made = [self.run_train(names=["popular"], keep=2) for _ in range(4)]
        versions = [p.name for p in (self.dir / "versions").iterdir()]
        self.assertEqual(len(versions), 2)
        self.assertIn(current_version(self.dir), versions)
        self.assertEqual(len(set(made)), 4)  # a version name is never used twice

    def test_store_with_no_models_yet(self):
        store = ModelStore(self.dir)
        self.assertFalse(store.load())
        self.assertIsNone(store.get("mf"))

    def test_load_from_files_and_command_line(self):
        data = self.dir / "clean"
        data.mkdir()
        t = make_tables()
        t["ratings"].to_parquet(data / "ratings.parquet")
        t["items"].to_parquet(data / "items.parquet")
        t["users"][["user_id"]].to_parquet(data / "users.parquet")  # no demographics file
        tables = load_from_files(data)
        self.assertEqual(len(tables["ratings"]), len(t["ratings"]))
        self.assertFalse(tables["users"]["is_synthetic"].any())
        self.assertEqual(tables["items"]["price"].dtype, np.float64)

        models_dir = self.dir / "models"
        main(["--source", "files", "--data-dir", str(data), "--models-dir", str(models_dir),
              "--models", "popular,knowledge"])
        store = ModelStore(models_dir)
        store.load()
        self.assertEqual(store.names(), ["knowledge", "popular"])


class RegistryTests(unittest.TestCase):
    def test_names_are_unique_and_specs_are_well_formed(self):
        names = [s.name for s in registry.MODELS]
        self.assertEqual(len(names), len(set(names)))
        for spec in registry.MODELS:
            self.assertIn(":", spec.target)
            self.assertTrue(set(spec.fit_inputs) <= set(registry.TABLES))

    def test_merged_models_can_be_imported(self):
        for name in ("popular", "knowledge", "content", "mf"):
            registry.model_class(registry.get_spec(name))


if __name__ == "__main__":
    unittest.main()
