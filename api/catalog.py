"""PostgreSQL reads and writes for the catalogue: items, ratings and profiles (NBD-52, B2)."""

from decimal import Decimal

from api.accounts import cursor

# Rating statistics per item (table item_stats, kept up to date by triggers on
# ratings, see docker/postgres/init/03_catalog.sql), so lists can show stars.
STATS = " LEFT JOIN item_stats s USING (item_id) "
LIST_COLUMNS = ("i.item_id, i.title, i.category, i.price, i.brand, "
                "s.rating_sum::float / NULLIF(s.rating_count, 0) AS avg_rating, s.rating_count")
SORTS = {
    "popular": "COALESCE(s.rating_count, 0) DESC, i.item_id",
    "rating": "avg_rating DESC NULLS LAST, COALESCE(s.rating_count, 0) DESC, i.item_id",
    "price_asc": "i.price ASC NULLS LAST, i.item_id",
    "price_desc": "i.price DESC NULLS LAST, i.item_id",
    "title": "i.title, i.item_id",
    "newest": "i.item_id DESC",
}


def _number(value):
    return float(value) if isinstance(value, Decimal) else value


def _item(row, columns):
    item = {name: _number(value) for name, value in zip(columns, row)}
    if "avg_rating" in item:
        item["avg_rating"] = round(item["avg_rating"], 2) if item["avg_rating"] is not None else None
        item["rating_count"] = int(item["rating_count"] or 0)
    return item


def _rows(cur):
    columns = [c[0] for c in cur.description]
    return [_item(row, columns) for row in cur.fetchall()]


def _like(text):
    """A LIKE pattern that matches `text` anywhere, with % and _ taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _filters(q=None, category=None, brand=None, min_price=None, max_price=None):
    """WHERE clause and parameters. Category matches the full path or one level of it,
    the same way the knowledge-based model (M2) matches it."""
    where, params = [], []
    if q:
        where.append("(i.title ILIKE %s OR i.brand ILIKE %s)")
        params += [_like(q), _like(q)]
    if category:
        where.append(
            "(lower(i.category) = lower(%s) OR "
            "lower(%s) = ANY (regexp_split_to_array(lower(i.category), '\\s*>\\s*')))"
        )
        params += [category.strip(), category.strip()]
    if brand:
        where.append("lower(trim(i.brand)) = lower(%s)")
        params.append(brand.strip())
    if min_price is not None:
        where.append("i.price >= %s")
        params.append(min_price)
    if max_price is not None:
        where.append("i.price <= %s")
        params.append(max_price)
    return (" WHERE " + " AND ".join(where)) if where else "", params


def search_items(limit, offset, sort="popular", **filters):
    """One page of items and the number of matching items."""
    where, params = _filters(**filters)
    with cursor() as cur:
        cur.execute(f"SELECT count(*) FROM items i{where}", params)
        total = cur.fetchone()[0]
        cur.execute(
            f"SELECT {LIST_COLUMNS} FROM items i {STATS}{where} "
            f"ORDER BY {SORTS[sort]} LIMIT %s OFFSET %s",
            params + [limit, offset],
        )
        return _rows(cur), total


def get_item(item_id, user_id=None):
    """The item with its description, or None. With a user, also that user's rating."""
    with cursor() as cur:
        cur.execute(
            f"""
            SELECT {LIST_COLUMNS}, i.description,
                   (SELECT rating FROM ratings r WHERE r.item_id = i.item_id AND r.user_id = %s)
                   AS my_rating
            FROM items i {STATS}
            WHERE i.item_id = %s
            """,
            (user_id, item_id),
        )
        rows = _rows(cur)
    if not rows:
        return None
    item = rows[0]
    if user_id is None:
        item.pop("my_rating")
    return item


def items_by_ids(item_ids):
    """{item_id: item} for the ids that exist, with rating statistics."""
    if not item_ids:
        return {}
    ids = [int(i) for i in item_ids]
    with cursor() as cur:
        cur.execute(
            f"""
            SELECT {LIST_COLUMNS} FROM items i {STATS}
            WHERE i.item_id = ANY (%s)
            """,
            (ids,),
        )
        return {item["item_id"]: item for item in _rows(cur)}


def item_exists(item_id):
    with cursor() as cur:
        cur.execute("SELECT category FROM items WHERE item_id = %s", (item_id,))
        row = cur.fetchone()
    return (True, row[0]) if row else (False, None)


def user_ratings(user_id):
    """[(item_id, rating)] of the user, oldest first."""
    with cursor() as cur:
        cur.execute(
            'SELECT item_id, rating FROM ratings WHERE user_id = %s ORDER BY "time", item_id',
            (user_id,),
        )
        return [(int(i), int(r)) for i, r in cur.fetchall()]


def user_profile(user_id):
    """{"age_group", "gender", "city"} of the user, or None."""
    with cursor() as cur:
        cur.execute(
            "SELECT age_group, gender, city FROM user_demographics WHERE user_id = %s", (user_id,)
        )
        row = cur.fetchone()
    return dict(zip(("age_group", "gender", "city"), row)) if row else None


def ratings_until(max_time_ms=None):
    """(user_ids, item_ids, ratings) of all ratings, optionally only up to a time (ms)."""
    sql = "SELECT user_id, item_id, rating FROM ratings"
    params = []
    if max_time_ms is not None:
        sql += ' WHERE "time" <= %s'
        params.append(max_time_ms)
    with cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def popular_item_ids(limit, exclude=(), **filters):
    """Most-rated items, for when no trained model is available."""
    where, params = _filters(**filters)
    exclude = [int(i) for i in exclude]
    if exclude:
        where += (" AND " if where else " WHERE ") + "NOT (i.item_id = ANY (%s))"
        params.append(exclude)
    with cursor() as cur:
        cur.execute(
            f"SELECT i.item_id, COALESCE(s.rating_count, 0) FROM items i {STATS}{where} "
            f"ORDER BY {SORTS['popular']} LIMIT %s",
            params + [limit],
        )
        return [(int(i), float(c)) for i, c in cur.fetchall()]


def filter_options(limit=40):
    """Most common category levels and brands, and the price range, for the filter menus."""
    with cursor() as cur:
        cur.execute(
            """
            SELECT level, count(*) FROM (
                SELECT DISTINCT item_id, trim(level) AS level
                FROM items, regexp_split_to_table(category, '>') AS level
                WHERE category IS NOT NULL
            ) l WHERE level <> '' GROUP BY level ORDER BY count(*) DESC, level LIMIT %s
            """,
            (limit,),
        )
        categories = [{"name": n, "count": int(c)} for n, c in cur.fetchall()]
        cur.execute(
            """
            SELECT trim(brand), count(*) FROM items WHERE trim(COALESCE(brand, '')) <> ''
            GROUP BY trim(brand) ORDER BY count(*) DESC, trim(brand) LIMIT %s
            """,
            (limit,),
        )
        brands = [{"name": n, "count": int(c)} for n, c in cur.fetchall()]
        cur.execute("SELECT min(price), max(price) FROM items")
        low, high = cur.fetchone()
    return {
        "categories": categories,
        "brands": brands,
        "price": {"min": _number(low), "max": _number(high)},
    }


def add_item(title, category, price, brand, description):
    with cursor() as cur:
        cur.execute(
            """
            INSERT INTO items (item_id, title, category, price, brand, description)
            VALUES (nextval('app_item_id_seq'), %s, %s, %s, %s, %s)
            RETURNING item_id, title, category, price, brand, description
            """,
            (title, category, price, brand, description),
        )
        item = _rows(cur)[0]
    item.update(avg_rating=None, rating_count=0)
    return item


def ping():
    with cursor() as cur:
        cur.execute("SELECT 1")
        return cur.fetchone()[0] == 1
