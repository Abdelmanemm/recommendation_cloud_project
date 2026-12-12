# NBD-51 — B1 accounts and ratings

B1 extends the existing D5 PostgreSQL schema. `app_accounts.user_id` references
`users.user_id`. Sign-up creates the user, account, and demographics in one
transaction. App IDs start at 1,000,000,000, outside the dataset ID range.
Age group, gender, and city are saved in `user_demographics` with
`is_synthetic = false`. Sign-up accepts only the values of the dataset users'
demographics (D4): `GET /signup-options` lists them (added in B2, see
[api.md](api.md)). The existing demographics view exposes them to M1 and H2. Accounts store Argon2 password hashes.

## Local development

From the repository root, start the existing database and apply the B1
migration. Apply it explicitly for an existing PostgreSQL volume. The command
below uses the development Compose defaults.

```bash
docker compose -f docker/docker-compose.db.yml up -d --wait
docker compose -f docker/docker-compose.db.yml exec -T db psql -v ON_ERROR_STOP=1 -U rec -d rec < docker/postgres/init/02_app_accounts.sql
python -m pip install -r requirements-api.txt
export DATABASE_URL='postgresql://rec:rec_dev_password@127.0.0.1:5432/rec'
export AUTH_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m uvicorn api.main:app
```

Use the same private signing secret across API workers. The command above
generates a fresh development secret for your shell. Existing tokens expire
when you replace it. Use a separate secret for a deployed environment.

To create two local demo accounts, run `python -m api.seed_demo_accounts` with
the same development database URL. The command prints randomly generated
passwords for newly created accounts and leaves existing passwords intact.

## Shared contract for B2

Use the same FastAPI app at `api.main:app`. B2 can import
`api.auth.get_current_user_id` as a FastAPI dependency to validate a Bearer token
and obtain the numeric user ID. Confirm the token contract with the B2 owner
before merging.

| Route | JSON request | Result |
| --- | --- | --- |
| `POST /register` | `email`, `password`, `age_group`, `gender`, `city` | `201` with `access_token`, `token_type: "bearer"`, and `user_id`. Duplicate email returns `409`. |
| `POST /login` | `email`, `password` | Same token response with status `200`. Bad credentials return `401`. |
| `PUT /items/{item_id}/rating` | `rating` as an integer from 1 to 5, plus `Authorization: Bearer <token>` header | `200` with the current rating and timestamp. A second request for the same product updates the existing row. Unknown items return `404`. |

Tokens are HS256 JWTs issued by `rec-cloud` with a string `sub` containing
`users.user_id` and a one-hour expiration. B2 should use the shared dependency
rather than implementing a second verifier.

For the PostgreSQL integration tests, install `httpx` and point
`B1_TEST_DATABASE_URL` at a development test database. Each run creates and
removes its own schema.

```bash
python -m unittest discover -s tests -p test_b1_api.py -v
```
