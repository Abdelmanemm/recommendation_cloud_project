-- Catalogue support for the API (NBD-52, B2). Safe to run again: it recomputes
-- item_stats from the ratings. Apply it to an existing database with:
--   docker compose -f docker/docker-compose.db.yml exec -T db \
--     psql -v ON_ERROR_STOP=1 -U rec -d rec < docker/postgres/init/03_catalog.sql
BEGIN;

-- Items added in the app (POST /admin/items) use IDs from 1 billion upwards,
-- outside the dataset ID range, like app accounts (02_app_accounts.sql).
CREATE SEQUENCE IF NOT EXISTS app_item_id_seq AS integer
    MINVALUE 1000000000 START WITH 1000000000;

-- Number and sum of the ratings of each item, so lists can show stars and sort
-- by popularity without adding up all ratings on every request. Kept up to date
-- by the triggers below; the API never writes it.
CREATE TABLE IF NOT EXISTS item_stats (
    item_id      INTEGER PRIMARY KEY REFERENCES items (item_id) ON DELETE CASCADE,
    rating_count INTEGER NOT NULL,
    rating_sum   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_item_stats_count ON item_stats (rating_count DESC, item_id);

-- Add (sign 1) or remove (sign -1) a set of ratings. One statement per batch,
-- so loading half a million ratings stays fast.
CREATE OR REPLACE FUNCTION item_stats_apply() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        UPDATE item_stats s
        SET rating_count = s.rating_count - d.n, rating_sum = s.rating_sum - d.total
        FROM (SELECT item_id, count(*) AS n, sum(rating) AS total
              FROM old_rows GROUP BY item_id) d
        WHERE s.item_id = d.item_id;
    END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        INSERT INTO item_stats AS s (item_id, rating_count, rating_sum)
        SELECT item_id, count(*), sum(rating) FROM new_rows GROUP BY item_id
        ON CONFLICT (item_id) DO UPDATE SET
            rating_count = s.rating_count + EXCLUDED.rating_count,
            rating_sum = s.rating_sum + EXCLUDED.rating_sum;
    END IF;
    RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION item_stats_clear() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    TRUNCATE item_stats;
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS ratings_stats_insert ON ratings;
DROP TRIGGER IF EXISTS ratings_stats_update ON ratings;
DROP TRIGGER IF EXISTS ratings_stats_delete ON ratings;
DROP TRIGGER IF EXISTS ratings_stats_truncate ON ratings;
CREATE TRIGGER ratings_stats_insert AFTER INSERT ON ratings
    REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT EXECUTE FUNCTION item_stats_apply();
CREATE TRIGGER ratings_stats_update AFTER UPDATE ON ratings
    REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows
    FOR EACH STATEMENT EXECUTE FUNCTION item_stats_apply();
CREATE TRIGGER ratings_stats_delete AFTER DELETE ON ratings
    REFERENCING OLD TABLE AS old_rows FOR EACH STATEMENT EXECUTE FUNCTION item_stats_apply();
CREATE TRIGGER ratings_stats_truncate AFTER TRUNCATE ON ratings
    FOR EACH STATEMENT EXECUTE FUNCTION item_stats_clear();

-- Fill it from the ratings already loaded (no rating can change meanwhile).
LOCK TABLE ratings IN SHARE MODE;
TRUNCATE item_stats;
INSERT INTO item_stats (item_id, rating_count, rating_sum)
SELECT item_id, count(*), sum(rating) FROM ratings GROUP BY item_id;

COMMIT;
