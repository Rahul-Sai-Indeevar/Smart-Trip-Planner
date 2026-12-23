# Deployment Guide

Smart Trip Planner is prepared to run as a single FastAPI service that serves both the backend API and the current frontend. The setup below is documented and ready to try, but it has **not yet been deployed or verified on a hosting provider**.

For the target production architecture (Next.js on Vercel, FastAPI on Render/Railway, Supabase for PostgreSQL/Auth/Storage), see [README.md](README.md).

## What is prepared

| File | Purpose |
|---|---|
| `main.py` | Serves `index.html` at `/`, exposes `/health`, `/locations`, `/location-info/{name}`, `/public-trips`, `/plan-trip` and `/generate-itinerary`. |
| `config.py` | Loads `.env` and validates `DATABASE_URL`, optional Gemini key and model, `PORT` and `CORS_ORIGINS`. |
| `planner/repository.py` | Loads the planning snapshot and destination/image/public-trip content from Supabase PostgreSQL using `psycopg`. |
| `supabase/migrations/0001_initial_catalogue.sql` | Creates planning catalogue tables, constraints, indexes and read-only RLS policies. |
| `supabase/migrations/0002_content_and_public_trips.sql` | Adds attributed `location_images`, `public_trips` and `public_trip_stops` with RLS policies. |
| `seed_data.py` / `seed_db.py` | Validated 20-destination India-first catalogue and idempotent, non-destructive seeder. |
| `image_pipeline.py` / `supabase/seed/location_images.json` | Wikimedia Commons attribution pipeline and checked-in metadata cache. |
| `index.html` | Calls the API with relative URLs and renders attributed photos, estimate notes and demo trips in the destination panel. |
| `requirements.txt` / `requirements-dev.txt` / `requirements-data.txt` | Pinned runtime, test and optional image-cache dependencies. |
| `.env.example` | Template for environment variables; the real `.env` is gitignored. |
| `.python-version` | Records the verified Python version (3.13.3). |
| `Procfile` | Starts Uvicorn with the platform-assigned `$PORT`. |

## Databases and external services

- **Supabase PostgreSQL (required):** create a Supabase project (free tier is enough), copy the connection string from **Connect -> Session pooler** (port 5432), and use it as `DATABASE_URL`. The session pooler works from Render/Railway instances that do not have IPv6 connectivity; add `?sslmode=require` if it is not already present. No local PostgreSQL, Neo4j or ChromaDB service is required.
- **Gemini (optional):** add `GEMINI_API_KEY` to enable destination notes and AI itineraries. Set `GEMINI_MODEL` (optional) to a model that supports `generateContent` for your account; the default is `gemini-3.5-flash-lite`. Without a key, stored descriptions and fallbacks are shown.
- **Wikimedia Commons (seed-time only):** the checked-in image cache is used by `seed_db.py`; the service does not call Commons at runtime. `python image_pipeline.py --refresh-cache` needs internet access and `requirements-data.txt`.

## Prepare the Supabase database

Do this before deploying the backend so the first request has catalogue and content data.

1. Create the Supabase project.
2. Open **SQL Editor** and run the migrations in order:
   - `supabase/migrations/0001_initial_catalogue.sql`
   - `supabase/migrations/0002_content_and_public_trips.sql`
3. From your machine, point `.env` at the Supabase connection string and seed:

   ```bash
   pip install -r requirements.txt
   python config.py
   python seed_db.py
   ```

   `seed_db.py` validates the seed catalogue and cached images, then upserts locations, routes, hotels, activities, attributed images and demo public trips without deleting existing rows. It is safe to run again after updates. A fresh database reports `20 locations, 202 routes, 40 hotels, 80 activities, 40 images, 6 demo trips (21 stops)`. Legacy and user-created rows are preserved by design.

4. Optionally verify image metadata or re-sync images:

   ```bash
   pip install -r requirements-data.txt
   python image_pipeline.py --refresh-cache   # re-fetch and rewrite cached Commons metadata
   python image_pipeline.py --sync-db         # upsert cached metadata into PostgreSQL
   ```

All prices are indicative INR estimates reviewed on 23 December 2026, not live quotes. Demo public trips are editorial examples (`is_demo = true`).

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
   - `GEMINI_MODEL` (optional; default `gemini-3.5-flash-lite`)
   - `CORS_ORIGINS=https://your-app.onrender.com` (recommended in production; `*` is for local testing)
5. Deploy. Render provides a URL such as `https://your-app.onrender.com`.

Free instances may sleep after inactivity, so the first request can be slow.

## Option B - Railway

1. Connect the GitHub repository to Railway.
2. Add the same environment variables listed above.
3. Railway can auto-detect the `Procfile`; otherwise set the start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`.

## Verify a deployment

1. Locally run `python config.py` and `python -m pytest` (83 routing, budget, API, content, repository, seed and configuration tests).
2. Open the deployed URL.
3. Fill in source, destinations, days, budget and preference, then click **Plan My Trip**.
4. Confirm the response returns a plan in optimized order, a return leg to the source, and a total at or below the budget. The summary shows the indicative-estimate disclaimer.
5. Click a route marker to open the destination panel: confirm attributed Wikimedia photos, licence/source links, stored description, optional AI note and any demo traveller trips appear.
6. Confirm `/locations` returns 20 destination cards with primary images and `/public-trips` returns the six demo trips.
7. Click **Generate AI Day-by-Day Itinerary** to test Gemini integration (optional if no key is configured; provider errors show a generic message).
8. Confirm `/health` returns `{"status":"ok"}`.

## Troubleshooting

- **503 with a configuration message:** `DATABASE_URL` is missing or malformed (it must start with `postgresql://` or `postgres://` and include username, password, host and database name), or `GEMINI_MODEL` has invalid characters. Compare the platform environment variables with `.env.example`.
- **Database connection errors:** confirm the Supabase project is active, use the session pooler host and port 5432, keep `sslmode=require`, and URL-encode special characters in the password. Check that both migrations were applied in the same project.
- **`relation "public.locations" does not exist`:** run `supabase/migrations/0001_initial_catalogue.sql` in the Supabase SQL Editor.
- **`relation "public.location_images" or "public.public_trips" does not exist`:** run `supabase/migrations/0002_content_and_public_trips.sql`.
- **CORS errors:** set `CORS_ORIGINS` to the deployed frontend origin (comma-separated for multiple origins), or leave it as `*` only during testing.
- **404 `CITY_NOT_FOUND` or `NO_ROUTE`:** verify the seeded city names and transport edges, or relax `travel_modes`. The seeded catalogue includes 20 India-first destinations.
- **422 `DATA_INCOMPLETE`:** the response names the city and missing field (coordinates, food cost or accommodation). Seed complete planning data for every destination.
- **422 `BUDGET_TOO_LOW`:** the response includes `minimum_budget`; increase the budget or reduce days/destinations. No over-budget plan is returned.
- **500 on `/plan-trip` or content endpoints:** the response deliberately omits internals. Check the platform logs (`Unexpected error while planning a trip`, `Unexpected error while listing locations`, etc.). Verify the database is reachable, migrated and seeded.
- **AI notes or itineraries unavailable:** verify `GEMINI_API_KEY` and that `GEMINI_MODEL` is a model supporting `generateContent` for your account. Destination notes return `ai_pitch: null` and the itinerary returns a generic fallback on provider failure; provider errors are logged server-side.
- **Health endpoint fails to start:** run `python config.py` locally with the same environment variables to see which setting is invalid.
