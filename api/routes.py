"""Catalogue and recommendation endpoints the website calls (NBD-52, B2). See docs/api.md."""

import threading
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator

from api import catalog
from api.auth import get_current_user_id, get_optional_user_id, require_admin
from api.recommendations import MAX_N

router = APIRouter()

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Price = Annotated[float, Field(ge=0, le=100_000)]
OptionalUser = Annotated[int | None, Depends(get_optional_user_id)]


def service(request: Request):
    return request.app.state.models


def _check_price_range(min_price, max_price):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price must not be more than max_price")


def _with_items(recs):
    """Recommendation rows with the item details. Items no longer in the database are left out."""
    details = catalog.items_by_ids([r.item_id for r in recs])
    rows = []
    for rec in recs:
        item = details.get(rec.item_id)
        if item is not None:
            rows.append({**item, "score": round(float(rec.score), 6), "reason": rec.reason})
    return rows


# ------------------------------------------------------------------ items

@router.get("/items")
def list_items(
    q: Annotated[str | None, Query(max_length=200, description="Words in the title or brand")] = None,
    category: Annotated[str | None, Query(max_length=200)] = None,
    brand: Annotated[str | None, Query(max_length=200)] = None,
    min_price: Annotated[float | None, Query(ge=0)] = None,
    max_price: Annotated[float | None, Query(ge=0)] = None,
    sort: Literal["popular", "rating", "price_asc", "price_desc", "title", "newest"] = "popular",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
):
    _check_price_range(min_price, max_price)
    items, total = catalog.search_items(
        limit, offset, sort,
        q=(q or "").strip() or None, category=(category or "").strip() or None,
        brand=(brand or "").strip() or None, min_price=min_price, max_price=max_price,
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/items/{item_id}")
def item_details(item_id: int, user_id: OptionalUser):
    item = catalog.get_item(item_id, user_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


FILTERS_TTL_SECONDS = 600
_filters_cache = {"at": 0.0, "value": None}
_filters_lock = threading.Lock()


@router.get("/filters")
def filters():
    """Values for the category and brand menus, and the price range (cached for 10 minutes)."""
    with _filters_lock:
        if _filters_cache["value"] is None or time.monotonic() - _filters_cache["at"] > FILTERS_TTL_SECONDS:
            _filters_cache.update(value=catalog.filter_options(), at=time.monotonic())
        return _filters_cache["value"]


@router.get("/similar/{item_id}")
def similar_items(
    item_id: int,
    models: Annotated[object, Depends(service)],
    n: Annotated[int, Query(ge=1, le=MAX_N)] = 10,
):
    exists, category = catalog.item_exists(item_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Item not found")
    source, recs = models.similar(item_id, category, n)
    return {"item_id": item_id, "source": source, "items": _with_items(recs)}


# --------------------------------------------------------- help me choose

class Choice(BaseModel):
    category: Text | None = None
    brand: Text | None = None
    min_price: Price | None = None
    max_price: Price | None = None
    n: int = Field(default=10, ge=1, le=MAX_N)

    @model_validator(mode="after")
    def price_range(self):
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("min_price must not be more than max_price")
        return self


@router.post("/help-me-choose")
def help_me_choose(choice: Choice, models: Annotated[object, Depends(service)]):
    filters = choice.model_dump(exclude={"n"}, exclude_none=True)
    source, recs = models.by_filters(filters, choice.n)
    return {"filters": filters, "source": source, "items": _with_items(recs)}


# -------------------------------------------------------- recommendations

@router.get("/recommendations")
def recommendations(
    user_id: OptionalUser,
    models: Annotated[object, Depends(service)],
    n: Annotated[int, Query(ge=1, le=MAX_N)] = 10,
):
    """Labelled rows for the logged-in user. A guest gets only the popular row."""
    rows = [
        {"key": key, "title": title, "items": _with_items(recs)}
        for key, title, recs in models.rows(user_id, n)
    ]
    return {
        "user_id": user_id,
        "model_version": models.store.version if models.store is not None else None,
        "rows": [row for row in rows if row["items"]],
    }


# ----------------------------------------------------------------- admin

class NewItem(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    category: Text | None = None
    price: Price | None = None
    brand: Text | None = None
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] | None = None


@router.post("/admin/items", status_code=201)
def add_item(item: NewItem, _admin: Annotated[int, Depends(require_admin)]):
    """Add an item. It can be browsed and rated at once; the models learn it at the next retrain."""
    return catalog.add_item(item.title, item.category, item.price, item.brand, item.description or None)


@router.get("/me")
def me(user_id: Annotated[int, Depends(get_current_user_id)]):
    """The logged-in user's id, demographics and ratings, newest first."""
    ratings = catalog.user_ratings(user_id)[::-1]
    return {"user_id": user_id, "profile": catalog.user_profile(user_id),
            "ratings": [{"item_id": i, "rating": r} for i, r in ratings]}
