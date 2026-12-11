"""Load the trained models in the API, and swap in new ones without a restart (NBD-53, B3).

The API (B2) creates one store when it starts:

    from recommender.model_store import ModelStore

    store = ModelStore("/models")      # the folder the trainer writes to (MODELS_DIR)
    store.load()                       # load the live version now
    store.start_watching()             # check for a new version every 30 seconds

    model = store.get("mf")            # None if that model is not trained yet
    if model is not None:
        recommendations = model.recommend(user_id, n=10)

When the trainer makes a new version live, the store loads it in the
background and then switches to it in one step. Requests that are running keep
the model they already have; new requests get the new one. Each model is loaded
on its own: a model that cannot be loaded is left out (see `store.load_errors`)
and the others are served. If no model of the new version can be loaded, the
store keeps the old models and logs the error.

The API must have the same recommender/ code as the trainer (build both images
from the same commit), because loading a model needs the model's class.

`store.reload_if_changed()` does the same check right away, for example from an
admin endpoint after a retrain. Note: while switching, the old and the new models
are both in memory for a moment.
"""

import json
import logging
import pickle
import threading
from pathlib import Path

from recommender.train import MANIFEST_FILE, VERSIONS_DIR, current_version

log = logging.getLogger(__name__)


class ModelStore:
    def __init__(self, models_dir="models", poll_seconds=30):
        self.models_dir = Path(models_dir)
        self.poll_seconds = poll_seconds
        self._state = (None, {}, {})  # (version, {name: model}, manifest), replaced as a whole
        self._failed = None  # a version that could not be loaded at all
        self.load_errors = {}  # {model name: error} for models of the served version that failed
        self._reload_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    # ------------------------------------------------------------ reading

    @property
    def version(self):
        """The version being served, or None if nothing is loaded."""
        return self._state[0]

    @property
    def manifest(self):
        return self._state[2]

    def names(self):
        return sorted(self._state[1])

    def get(self, name):
        """The trained model, or None if it is not in the live version."""
        return self._state[1].get(name)

    def __contains__(self, name):
        return name in self._state[1]

    # ------------------------------------------------------------ loading

    def load(self):
        """Load the live version. Returns True if a version is loaded."""
        self.reload_if_changed()
        return self.version is not None

    def reload_if_changed(self):
        """Load the live version if it is not the one being served. True if it switched."""
        with self._reload_lock:
            wanted = current_version(self.models_dir)
            if wanted is None or wanted in (self.version, self._failed):
                return False
            folder = self.models_dir / VERSIONS_DIR / wanted
            models, errors = {}, {}
            try:
                manifest = json.loads((folder / MANIFEST_FILE).read_text(encoding="utf-8"))
                for name, info in manifest["models"].items():
                    # Each model on its own: one broken file must not take the others down.
                    try:
                        with open(folder / info["file"], "rb") as f:
                            models[name] = pickle.load(f)
                    except Exception as error:
                        errors[name] = f"{type(error).__name__}: {error}"
                        log.error("could not load model %r of version %s: %s", name, wanted, errors[name])
            except Exception:
                log.exception("could not read model version %s", wanted)
            if not models:
                # Keep serving the old models, and do not retry until CURRENT changes.
                self._failed = wanted
                log.error("no model of version %s could be loaded; still serving %s", wanted, self.version)
                return False
            old = self.version
            self._state = (wanted, models, manifest)  # one assignment: readers see old or new, never a mix
            self.load_errors = errors
            log.info("serving model version %s (was %s): %s", wanted, old, ", ".join(sorted(models)))
            return True

    # ----------------------------------------------------------- watching

    def start_watching(self):
        """Check for a new version every poll_seconds, in a background thread."""
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name="model-store-watch", daemon=True)
        self._thread.start()

    def stop_watching(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _watch(self):
        while not self._stop.wait(self.poll_seconds):
            try:
                self.reload_if_changed()
            except Exception:  # never let the watcher die
                log.exception("model check failed")

