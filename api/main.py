"""Shared FastAPI application for the recommendation project.

Settings (environment variables):
    DATABASE_URL         PostgreSQL URL (required)
    AUTH_SECRET_KEY      token signing secret, at least 32 bytes (required)
    MODELS_DIR           folder the trainer writes the models to (default: models)
    MODEL_POLL_SECONDS   how often to look for a retrained version (default: 30, 0 = never)
    ADMIN_EMAILS         comma-separated emails of the accounts allowed to add items
    CORS_ORIGINS         comma-separated website origins allowed to call the API from a browser
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import catalog
from api.auth import router as auth_router
from api.recommendations import ModelService
from api.routes import router as catalog_router
from recommender.model_store import ModelStore

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    store = ModelStore(os.environ.get("MODELS_DIR", "models"),
                       poll_seconds=float(os.environ.get("MODEL_POLL_SECONDS", "30")))
    if not store.load():
        log.warning("no trained models in %s: serving popularity from the database", store.models_dir)
    if store.poll_seconds > 0:
        store.start_watching()
    app.state.models = ModelService(store)
    app.state.models.hybrid()  # build it now, not on the first request
    yield
    store.stop_watching()


app = FastAPI(title="Recommendation and Cloud API", lifespan=lifespan)
origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"],
                       allow_headers=["Authorization", "Content-Type"])
app.include_router(auth_router)
app.include_router(catalog_router)


@app.get("/health")
def health():
    store = app.state.models.store
    try:
        database = "ok" if catalog.ping() else "error"
    except Exception:
        database = "error"
    body = {
        "status": "ok" if database == "ok" else "error",
        "database": database,
        "model_version": store.version,
        "models": store.names(),
        "load_errors": store.load_errors,
    }
    return JSONResponse(body, status_code=200 if database == "ok" else 503)
