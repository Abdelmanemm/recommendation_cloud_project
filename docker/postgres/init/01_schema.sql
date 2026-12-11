-- Database schema (NBD-44). Columns follow docs/model-interface-spec.md, section 2.

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY
);

-- Demographics live in their own table. is_synthetic is TRUE for dataset users
-- (fake values from NBD-42) and FALSE for real people who sign up in the app.
CREATE TABLE IF NOT EXISTS user_demographics (
    user_id      INTEGER PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    age_group    TEXT,
    gender       TEXT,
    city         TEXT,
    is_synthetic BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    item_id     INTEGER PRIMARY KEY,
    title       TEXT NOT NULL,
    category    TEXT,
    price       NUMERIC(12, 2),
    brand       TEXT,
    description TEXT
);

CREATE TABLE IF NOT EXISTS ratings (
    user_id INTEGER  NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    item_id INTEGER  NOT NULL REFERENCES items (item_id) ON DELETE CASCADE,
    rating  SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    "time"  BIGINT   NOT NULL,  -- Unix time in milliseconds, as in the raw data
    PRIMARY KEY (user_id, item_id)
);

CREATE INDEX IF NOT EXISTS idx_ratings_item ON ratings (item_id);

-- The "users" table exactly as the spec describes it for the models:
-- user_id plus the demographic columns. A user without a demographics row
-- counts as real (is_synthetic = FALSE) with empty demographics.
CREATE OR REPLACE VIEW users_with_demographics AS
SELECT u.user_id,
       d.age_group,
       d.gender,
       d.city,
       COALESCE(d.is_synthetic, FALSE) AS is_synthetic
FROM users u
LEFT JOIN user_demographics d USING (user_id);
