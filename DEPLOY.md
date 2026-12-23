# Deployment Guide

Smart Trip Planner is ready to deploy as **two services plus Supabase**:

- **Frontend:** Next.js 16 `frontend/` on Vercel (or any Node host)
- **Backend:** FastAPI `main.py` on Render or Railway
- **Data/Auth:** hosted Supabase PostgreSQL + Auth

The setup below is documented and locally verified, but it has **not yet been deployed or verified on a hosting provider**.

## Files and components

| File | Purpose |
|---|---|
| `main.py` | FastAPI API: `/health`, `/locations`, `/location-info/{name}` (`include_ai` optional and auth-gated), `/public-trips`, `/plan-trip`, structured `/ai/itinerary` (plus deprecated `/generate-itinerary` alias), static images, security headers, and root metadata/`307` redirect. |
| `config.py` | Loads `.env` and validates `DATABASE_URL`, optional Gemini settings/AI limits, Supabase bearer verification settings, `PORT` and `CORS_ORIGINS`. |
| `planner/` | Routing, budgeting, schemas, repository, service, auth verification (`auth.py`) and grounded structured Gemini handling (`ai.py`). |
| `frontend/` | Next.js App Router frontend (map, destination panel, planner, results, saved/shared trips, auth, themes). |
| `supabase/migrations/0001_initial_catalogue.sql` | Planning catalogue tables, constraints, indexes and read-only RLS. |
| `supabase/migrations/0002_content_and_public_trips.sql` | Adds attributed `location_images`, `public_trips` and `public_trip_stops` with RLS. |
| `supabase/migrations/0003_saved_trips.sql` | Adds `saved_trips` with owner-only RLS, `updated_at` trigger and the `shared_trips` public-rows-only view. |
| `seed_data.py` / `seed_db.py` | Validated 20-city catalogue and idempotent non-destructive seeder. |
| `image_pipeline.py` / `supabase/seed/location_images.json` | Wikimedia Commons attribution pipeline and checked-in cache. |
| `.env.example` / `frontend/.env.example` | Environment variable templates; real `.env` files are gitignored. |
| `Procfile` | Starts Uvicorn using the platform-provided `$PORT`. |

## External services

- **Supabase PostgreSQL + Auth (required for full functionality):** create a project, copy the **Connect → Session pooler** connection string (port 5432, SSL) for `DATABASE_URL`, and keep the project URL + anon/publishable key for the frontend. Add the same `SUPABASE_URL` and `SUPABASE_ANON_KEY` to the **backend** so `/ai/itinerary` and `include_ai=true` can verify browser bearer tokens via `/auth/v1/user`. Never expose the database password or Supabase service-role key in frontend variables, and never use the service-role key for token verification.
- **Google Gemini (optional):** set `GEMINI_API_KEY` on the backend to enable grounded AI guides and optional destination notes. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`; set a model supporting `generateContent` for your account. Gemini is only called server-side, uses a minimal JSON response schema, and responses are strictly validated. Without a key, failed calls or exhausted quotas, deterministic planner fallbacks still show trusted route days, stays, activities and stored source links.
- **AI controls (optional backend env):** `GEMINI_TIMEOUT_SECONDS` (default 12, bounds 0.5–60), `AI_CACHE_TTL_SECONDS` (3600), `AI_RATE_LIMIT_REQUESTS` (12/user), `AI_IP_RATE_LIMIT_REQUESTS` (60/IP), `AI_RATE_LIMIT_WINDOW_SECONDS` (300), `AI_DAILY_QUOTA` (25 provider calls/user/UTC day) and `SUPABASE_AUTH_TIMEOUT_SECONDS` (5). These limits are in-process; a multi-instance deployment would need shared storage.
- **Wikimedia Commons (seed-time only):** seeding uses the checked-in cache; runtime does not call Commons.

## 1. Prepare Supabase

1. Create the Supabase project.
2. In **SQL Editor**, run the migrations in order:
   - `supabase/migrations/0001_initial_catalogue.sql`
   - `supabase/migrations/0002_content_and_public_trips.sql`
   - `supabase/migrations/0003_saved_trips.sql`
3. Seed from your machine with `.env` pointing at the Supabase connection string:

   ```bash
   pip install -r requirements.txt
   python config.py
   python seed_db.py
   ```

   Fresh database summary: `20 locations, 202 routes, 40 hotels, 80 activities, 40 images, 6 demo trips (21 stops)`. Re-running is safe and non-destructive.

4. Configure **Authentication → URL Configuration**:
   - Site URL: your frontend origin (e.g. `https://smart-trip-planner.vercel.app` or `http://localhost:3000` locally).
   - Redirect URLs: `<frontend-origin>/auth/callback`.
   - Enable the sign-in methods used by the UI (email magic link and password).
5. Confirm the `saved_trips`/`shared_trips` migration applied. `saved_trips` must have owner-only RLS; `shared_trips` is the anonymous-safe view exposing only `is_public = true` rows without `user_id`.

## 2. Deploy the backend (Render or Railway)

### Render

1. Push the repository to GitHub (confirm `.env`, `frontend/.env.local` and `frontend/.next` are not tracked).
2. In Render create a **Web Service** connected to the repository.
3. Use:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT` (or the `Procfile`)
4. Environment variables:
   - `DATABASE_URL` — Supabase session pooler URI with SSL.
   - `SUPABASE_URL` — Supabase project URL (server-side bearer verification for AI).
   - `SUPABASE_ANON_KEY` — Supabase publishable/anon key (never service-role), used as the Auth verification `apikey`.
   - `GEMINI_API_KEY` — optional; enables grounded Gemini guides/notes.
   - `GEMINI_MODEL` — optional; default `gemini-3.5-flash-lite`.
   - Optional AI bounds: `GEMINI_TIMEOUT_SECONDS`, `AI_CACHE_TTL_SECONDS`, `AI_RATE_LIMIT_REQUESTS`, `AI_IP_RATE_LIMIT_REQUESTS`, `AI_RATE_LIMIT_WINDOW_SECONDS`, `AI_DAILY_QUOTA`, `SUPABASE_AUTH_TIMEOUT_SECONDS`.
   - `CORS_ORIGINS=https://<your-frontend-origin>` — comma-separated list; avoid `*` in production.
   - `FRONTEND_URL=https://<your-frontend-origin>` — makes the API root `307` redirect to the frontend.
5. Deploy and note the backend URL, e.g. `https://smart-trip-planner-api.onrender.com`. Check `/health` includes security headers, and unauthenticated `POST /ai/itinerary` returns `401 AUTH_REQUIRED`.

### Railway

1. Connect the GitHub repository.
2. Add the same environment variables as above.
3. Railway can use the `Procfile`; otherwise set the start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`.

Free Render instances may sleep after inactivity, so the first request may be slow.

## 3. Deploy the frontend (Vercel)

1. Import the same GitHub repository in Vercel.
2. Set **Root Directory** to `frontend`.
3. Framework preset: Next.js. Build command `npm run build`; install `npm install` (or `npm ci` with the committed lockfile).
4. Environment variables (public build-time values):
   - `NEXT_PUBLIC_API_BASE_URL=https://<your-backend-origin>`
   - `NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon-or-publishable-key>`
   - `frontend/next.config.ts` emits security headers (CSP, HSTS, frame/content-type/referrer/permissions policies) and derives `connect-src` from `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_SUPABASE_URL` at build time, so redeploy after changing either origin. `X-Powered-By` is disabled.
5. Deploy and note the frontend URL.
6. Return to the backend service and set `FRONTEND_URL` and `CORS_ORIGINS` to the final frontend origin; redeploy if needed.
7. Update Supabase Auth URL configuration with the final `<frontend-url>/auth/callback`.

## Verify a deployment

1. Locally run `python config.py`, `python -m pytest`, and in `frontend/` run `npm run typecheck`, `npm run lint` and `npm run build`.
2. Open the backend `/health` → `{"status":"ok"}`.
3. Open the frontend landing page; confirm theme toggle persists light/dark/system and reduced-motion works.
4. Open `/plan`: confirm the map is populated with clustered markers, search finds a destination, and clicking opens the destination panel with attributed photos/source/public trips.
5. Plan a route with multiple destinations, return leg, mode preferences and budget; confirm all options load, mode-coloured map lines fit the viewport, budget/day breakdown renders, and JSON export downloads.
6. Test a budget below the minimum; confirm the error offers a one-click set-budget-and-retry action.
7. As a guest, plan a trip and click **Save trip**; confirm it prompts sign-in and preserves the pending snapshot (`stp-pending-trip`) across login.
8. Sign in (magic link or password); confirm `/auth/callback` completes and the planner resumes the pending save. Save the trip, open `/trips`, reopen `/trips/[id]`, toggle selected route option, make it public, copy the `/shared/<token>` link, and verify the link in a signed-out/incognito window shows the read-only trip. Delete a test trip and confirm removal.
9. Attempt to access another user's `/trips/[id]`/saved row and confirm RLS blocks it.
10. Confirm `/location-info/{name}?include_ai=false` returns quickly; confirm `/location-info/{name}?include_ai=true` and `POST /ai/itinerary` return `401` without a Bearer token and work with a signed-in Supabase session. Generate an AI note/guide, verify structured days and grounding source links render as components, and confirm fallback works with `GEMINI_API_KEY` unset in staging.
11. Confirm the backend root `/` redirects `307` to your frontend URL, API/Next.js responses include the expected security headers, and `frontend` pages load map tiles/images under the CSP with no console errors.

## Local run reference

```powershell
# Backend
.\.venv\Scripts\python.exe main.py

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

See [README.md](README.md) for environment variables, migrations and architecture.

## Troubleshooting

- **503 configuration error:** `DATABASE_URL` is missing/malformed, or `GEMINI_MODEL` is invalid. Run `python config.py` with the same environment.
- **Database connection errors:** use the Supabase session pooler host/port 5432 with `sslmode=require`; URL-encode special password characters; ensure network access.
- **`relation "public.locations" ... does not exist`:** apply `0001_initial_catalogue.sql`.
- **`relation "public.location_images" ... does not exist`:** apply `0002_content_and_public_trips.sql`.
- **Saved trips/shared links fail:** apply `0003_saved_trips.sql`; check `NEXT_PUBLIC_SUPABASE_URL` and anon key are set in the frontend deployment (redeploy after adding build-time env vars).
- **Auth redirect errors:** add `<frontend-origin>/auth/callback` to Supabase Redirect URLs; ensure the frontend site URL matches.
- **Magic link not received / “Too many attempts”:** Supabase's built-in email sender is rate-limited and not intended for production volume. Configure custom SMTP under Authentication → SMTP Settings, or use password sign-in while testing; then confirm `/auth/callback` completes.
- **“Accounts need one more connection” / “Saving needs Supabase sign-in”:** the frontend was built without Supabase public env vars; add them in Vercel and redeploy.
- **CORS errors:** set backend `CORS_ORIGINS` to exact frontend origin(s), comma-separated.
- **Map/search blank or API failures:** confirm `NEXT_PUBLIC_API_BASE_URL` points to the deployed HTTPS backend and that backend CORS includes the frontend origin.
- **404 `CITY_NOT_FOUND` / `NO_ROUTE`:** verify seeded city names/transport edges or relax `travel_modes`.
- **422 `DATA_INCOMPLETE`:** response names the city and missing field (coordinates, food cost or accommodation); seed complete data.
- **422 `BUDGET_TOO_LOW`:** response includes `minimum_budget`; no over-budget plan is returned.
- **AI notes/itinerary unavailable or fallback shown:** verify backend `GEMINI_API_KEY` and model support; provider errors are logged server-side by exception class without secrets/internals, and the response uses `ai_pitch: null` + `ai_notice` or deterministic `planner_fallback` JSON. `python config.py` validates AI/auth env bounds without printing keys.
- **AI endpoints return `401 AUTH_REQUIRED` after sign-in:** add backend `SUPABASE_URL` and `SUPABASE_ANON_KEY` matching the frontend project and redeploy/restart; ensure the browser session is not expired and the Authorization header reaches the API through CORS.
- **AI endpoints return `503 AUTH_UNAVAILABLE`:** Supabase Auth verification was unreachable/misconfigured; check backend network access to `<SUPABASE_URL>/auth/v1/user`, key validity and `SUPABASE_AUTH_TIMEOUT_SECONDS`.
- **AI endpoints return `429 AI_RATE_LIMITED`:** wait for the `Retry-After` seconds (per-user/per-IP window or daily quota); tune the `AI_*` env limits for expected traffic, or configure shared backing storage before scaling horizontally.
- **Frontend CSP errors after deployment:** redeploy the frontend after setting/changing `NEXT_PUBLIC_API_BASE_URL` or `NEXT_PUBLIC_SUPABASE_URL`; CSP `connect-src` is generated at build time. OSM/Wikimedia image origins are already allowlisted.
- **500 errors:** inspect platform logs; API responses intentionally omit internal details.
