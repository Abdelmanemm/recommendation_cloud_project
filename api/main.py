"""Shared FastAPI application for the recommendation project."""

from fastapi import FastAPI

from api.auth import router as auth_router

app = FastAPI(title="Recommendation and Cloud API")
app.include_router(auth_router)
