# Deployment Guide

Smart Trip Planner is prepared to run as a single FastAPI service that serves both the backend API and the current frontend. The setup below is documented and ready to try, but it has **not yet been deployed or verified on a hosting provider**.

For the target production architecture (Next.js on Vercel, FastAPI on Render/Railway, Supabase for PostgreSQL/Auth/Storage), see [README.md](README.md).

## What is prepared

| File | Purpose |
|---|---|
| `main.py` | Serves `index.html` at `/`, exposes `/health`, and wires the planning API to the PostgreSQL repository. |
| `config.py` | Loads `.env` and validates `DATABASE_URL`, optional Gemini key, `PORT` and `CORS_ORIGINS`. |
| `planner/repository.py` | Loads the planning snapshot from Supabase PostgreSQL using `psycopg`. |
| `supabase/migrations/0001_initial_catalogue.sql` | Creates the catalogue tables, constraints, indexes and read-only RLS policies. |
| `index.html` | Calls the API with relative URLs (`/plan-trip`, `/location-info/`, `/generate-itinerary`). |
| `requirements.txt` / `requirements-dev.txt` / `requirements-data.txt` | Pinned runtime, test and data-pipeline dependencies. |
| `.env.example` | Template for environment variables; the real `.env` is gitignored. |
| `.python-version` | Records the verified Python version (3.13.3). |
| `Procfile` | Starts Uvicorn with the platform-assigned `$PORT`. |

## Databases and external services

- **Supabase PostgreSQL (required):** create a Supabase project (free tier is enough), copy the connection string from **Connect -> Session pooler** (port 5432), and use it as `DATABASE_URL`. The session pooler works from Render/Railway instances that do not have IPv6 connectivity; add `?sslmode=require` if it is not already present. No local PostgreSQL or Neo4j installation is required.
- **Gemini (optional):** add `GEMINI_API_KEY` to enable AI descriptions and itineraries; without it, the app falls back to stored text or a setup message.
- **No other data services:** ChromaDB and Neo4j have been removed.

## Prepare the Supabase database

Do this before deploying the backend so the first plan request has catalogue data.

1. Create the Supabase project.
2. Open **SQL Editor**, paste the contents of `supabase/migrations/0001_initial_catalogue.sql`, and run it.
3. From your machine, point `.env` at the Supabase connection string and seed:

   ```bash
   pip install -r requirements.txt
   python config.py
   python seed_db.py
   ```

   `seed_db.py` is idempotent and non-destructive: it upserts the four demo cities, routes, hotels and activities without deleting existing data. It is safe to run again after updates.

Optional enrichment (adds 11 more cities using Wikipedia and OpenStreetMap/Nominatim; requires internet access):

```bash
pip install -r requirements-data.txt
python data_pipeline.py
```

The enrichment script is also idempotent and stores city descriptions, coordinates, generic hotels/activities and flight/train/road links. Review costs and descriptions before treating them as production content; all prices are illustrative estimates.

## Option A - Render (recommended for the single-service prototype)

1. Push the code to GitHub (confirm `.env` is not tracked).
2. In Render, create a **Web Service** and connect the repository.
3. Use:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT` (or let the `Procfile` handle it)
4. Add environment variables in the Render dashboard:
   - `DATABASE_URL` (Supabase session pooler connection string with SSL)
   - `GEMINI_API_KEY` (optional)
   - `CORS_ORIGINS=https://your-app.onrender.com` (recommended in production; `*` is for local testing)
5. Deploy. Render provides a URL such as `https://your-app.onrender.com`.

Free instances may sleep after inactivity, so the first request can be slow.

## Option B - Railway

1. Connect the GitHub repository to Railway.
2. Add the same environment variables listed above.
3. Railway can auto-detect the `Procfile`; otherwise set the start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`.

## Verify a deployment

1. Locally run `python config.py` and `python -m pytest` (56 routing, budget, API, repository and configuration tests).
2. Open the deployed URL.
3. Fill in source, destinations, days, budget and preference, then click **Plan My Trip**.
4. Confirm the response returns a plan in optimized order, a return leg to the source, and a total at or below the budget.
5. Click a route marker to test location information from the PostgreSQL catalogue.
6. Click **Generate AI Day-by-Day Itinerary** to test Gemini integration (optional if no key is configured).
7. Confirm `/health` returns `{"status":"ok"}`.

## Troubleshooting

- **503 with a configuration message:** `DATABASE_URL` is missing or malformed (it must start with `postgresql://` or `postgres://` and include username, password, host and database name). Compare the platform environment variables with `.env.example`.
- **Database connection errors:** confirm the Supabase project is active, use the session pooler host and port 5432, keep `sslmode=require`, and URL-encode special characters in the password. Check that the migration was applied in the same project.
- **`relation "public.locations" does not exist`:** run `supabase/migrations/0001_initial_catalogue.sql` in the Supabase SQL Editor.
- **CORS errors:** set `CORS_ORIGINS` to the deployed frontend origin (comma-separated for multiple origins), or leave it as `*` only during testing.
- **404 `CITY_NOT_FOUND` or `NO_ROUTE`:** verify the seeded city names and transport edges, or relax `travel_modes`.
- **422 `DATA_INCOMPLETE`:** the response names the city and missing field (coordinates, food cost or accommodation). Seed complete planning data for every destination.
- **422 `BUDGET_TOO_LOW`:** the response includes `minimum_budget`; increase the budget or reduce days/destinations. No over-budget plan is returned.
- **500 on `/plan-trip`:** the response deliberately omits internals. Check the platform logs; the underlying error is logged as `Unexpected error while planning a trip`. Verify the database is reachable, migrated and seeded.
- **AI itinerary errors:** verify `GEMINI_API_KEY` is set and the configured Gemini model is available to your account.
- **Health endpoint fails to start:** run `python config.py` locally with the same environment variables to see which setting is invalid.
