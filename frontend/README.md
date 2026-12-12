# Website (RecoMart)

The React website of the Recommendation & Cloud project, built with Vite. Every screen uses the real API; the endpoints and fields are in [`docs/api.md`](../docs/api.md).

## What each screen calls

| Screen | API calls |
|---|---|
| Home page rows ("Recommended for you", "Popular with people like you", ...) | `GET /recommendations` |
| Find Your Products (search, menus, sort, pages) | `GET /items`, `GET /filters` |
| Product details, rating, "Similar items" | `GET /items/{id}`, `PUT /items/{id}/rating`, `GET /similar/{id}` |
| Sign up and sign in | `GET /signup-options`, `POST /register`, `POST /login`, `GET /me` |
| Help Me Choose | `POST /help-me-choose` |
| Admin: add a product | `POST /admin/items` |

All calls go through [`src/api.js`](src/api.js).

- **Base URL.** `VITE_API_URL`, default `/api`. In Docker and on the server, Nginx serves the website and passes `/api/...` on to the API without the prefix.
- **Login.** The token from sign-up or sign-in is kept in the browser and sent as `Authorization: Bearer ...`. It lasts one hour. When the API answers 401 to a request that carried it, the website clears it and opens the sign-in screen.
- **Home page rows** are shown in the order the API gives, with each row's title and each item's reason. A row with the same items as the row before it is skipped (a new user can get two such rows).
- **Errors and empty results** show a clear message, with "Try again" where it helps.

## Run it

With the whole app in Docker (see [`docs/docker.md`](../docs/docker.md)), the website is at http://localhost and is rebuilt by `docker compose up -d --build`.

To work on the website with live reload:

```bash
cd frontend
npm ci
# Use the API of the Docker app (http://localhost/api):
API_PROXY_TARGET=http://localhost/api npm run dev
# Or an API started with uvicorn on port 8000 (the default):
npm run dev
```

Open http://localhost:5173. The dev server passes `/api/...` on to `API_PROXY_TARGET` with the prefix removed, as Nginx does, so no CORS settings are needed.

```bash
npm run lint    # ESLint
npm run build   # production build in dist/
```

## Try the full flow

1. Open the site as a guest: you see "Trending right now" and can browse.
2. **Sign Up** with an email, a password (8 or more characters), and your age group, gender and city.
3. The home page now shows "Recommended for you" and "Popular with people like you" (people of your gender group).
4. Open 5 products and rate them. After each rating the rows reload; a "Picked for you based on your taste" row appears, and the items change towards what you rated highly.
5. **Help Me Choose**: choose a category, brand or price range and get the best matches.
6. **Admin** works only for accounts listed in the API's `ADMIN_EMAILS` setting; other accounts get a clear message.
