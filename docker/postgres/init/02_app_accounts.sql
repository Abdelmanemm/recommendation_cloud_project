BEGIN;

-- App sign-ups use IDs from 1 billion upwards. D5 keeps the original
-- positive integer dataset IDs, and can still load them explicitly.
CREATE SEQUENCE IF NOT EXISTS app_user_id_seq AS integer
    MINVALUE 1000000000 START WITH 1000000000;

CREATE TABLE IF NOT EXISTS app_accounts (
    user_id INTEGER PRIMARY KEY REFERENCES users (user_id) ON DELETE CASCADE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

COMMIT;
