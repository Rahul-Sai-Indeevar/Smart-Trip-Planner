# Deployment Guide

Smart Trip Planner is ready to deploy as **two services plus Supabase**:

- **Frontend:** Next.js 16 `frontend/` on Vercel (or any Node host)
- **Backend:** FastAPI `main.py` on Render or Railway
- **Data/Auth:** hosted Supabase PostgreSQL + Auth

The setup below is documented and locally verified (backend/frontend tests, hosted-PostgreSQL integration tests, Playwright journeys, CI/deploy YAML parsing, and local smoke with both Gemini and fallback). It has **not yet been deployed or verified on a hosting provider**: no Vercel/Render credentials or CLIs were available in the build environment, so public URLs and hosted Actions runs remain pending.

## Files and components

| File | Purpose |
|---|---|
| `main.py` | FastAPI API: `/health` liveness, `/ready` database readiness, `/locations`, `/catalogue/locations` (filtered/paginated), `/catalogue/facets`, `/service-patterns` (curated indicative windows), `/location-info/{name}` (`include_ai` optional and auth-gated), `/public-trips`, `/plan-trip` (legs include matching indicative patterns), structured `/ai/itinerary` (plus deprecated `/generate-itinerary` alias), static images, structured JSON request logs with `X-Request-ID`, security headers, bounded public-read TTL cache with `Cache-Control`, 64 KiB request-body cap, and root metadata/`307` redirect. |
| `config.py` | Loads `.env` and validates `DATABASE_URL`, optional Gemini settings/AI limits, catalogue cache TTL, Supabase bearer verification settings, `PORT` and `CORS_ORIGINS`. |
| `planner/` | Routing, budgeting, schemas, repository (including readiness `ping`), service, auth verification (`auth.py`), grounded structured Gemini handling (`ai.py`) and bounded thread-safe TTL cache (`cache.py`). |
| `frontend/` | Next.js App Router frontend (map, destination panel, planner, results, saved/shared trips, auth, themes). |
| `frontend/src/**/*.test.{ts,tsx}`, `frontend/vitest.config.mts` | Vitest/jsdom unit and React component tests for utilities, API client (including suggestion/viewport/nearest calls), `AiItineraryGuide`, `DestinationPanel`, `DiscoveryPanel`, `LocationPicker` (debounced server suggestions/exclusions/scroll/close behavior) and `TripDetails` service-window rendering. |
| `frontend/tests/e2e/`, `frontend/playwright.config.ts` | Playwright guest/mobile journeys plus opt-in authenticated save/delete and grounded-guide journeys. |
| `supabase/migrations/0001_initial_catalogue.sql` | Planning catalogue tables, constraints, indexes and read-only RLS. |
| `supabase/migrations/0002_content_and_public_trips.sql` | Adds attributed `location_images`, `public_trips` and `public_trip_stops` with RLS. |
| `supabase/migrations/0003_saved_trips.sql` | Adds `saved_trips` with owner-only RLS policies, indexes, `updated_at` trigger and the `shared_trips` public-rows-only view. |
| `supabase/migrations/0004_security_advisor_hardening.sql` | Makes `shared_trips` a `security_invoker` view, adds the public-row RLS policy and column grants hiding `user_id`, revokes public execute on `rls_auto_enable()`, and drops redundant indexes. |
| `supabase/migrations/0005_catalogue_depth.sql` | Phase 6A location/hotel/activity/route detail and verification columns, read-only `service_patterns` and `nearby_excursions` tables, provenance constraints and `updated_at` triggers. |
| `seed_data.py` / `seed_db.py` | Validated 25-city full-coverage base catalogue plus `catalogue_enrichment.json` validation and idempotent non-destructive seeder. |
| `supabase/seed/catalogue_expansion/locations.jsonl` | Versioned Phase 7C expansion bundle: 58 licensed profiles (5 pilot-promoted `full` rows + 53 `standard` rows with reviewed season/duration/budget/food planning metadata), Wikipedia provenance, `last_verified_at` and 174 sourced highlights (3 per city), loaded through the validated ingestion CLI. |
| `supabase/seed/catalogue_expansion/image_selection.json` | Curated two-image Wikimedia Commons subject selection for each of the 58 expansion cities. |
| `supabase/seed/catalogue_expansion/location_images.json` | Checked-in expansion image attribution cache (116 licensed Wikimedia Commons rows) refreshed through `image_pipeline.py --scope expansion`. |
| `image_pipeline.py` / `supabase/seed/location_images.json` | Wikimedia Commons attribution pipeline with `--scope base|expansion|all` refresh/sync and the base checked-in cache (50 images). |
| `supabase/migrations/0006_catalogue_scale.sql` | Phase 7A/7B immutable full-text prefix search helper (`search_path` fixed; execute only `service_role`), GIN search index and region/budget/season/ideal-days/themes/coordinate indexes for PostgreSQL-side catalogue discovery and viewport markers. |
| `supabase/migrations/0007_catalogue_ingestion_tiers.sql` | Phase 7C/7D public licence columns on all six catalogue tables (Wikipedia-sourced existing rows backfilled as CC BY-SA 4.0), mandatory location/hotel/activity provenance/licence constraints, paired route provenance/licence constraint, full-coverage-only hotel/activity/excursion triggers and a downgrade guard; trigger-function execute revoked from public roles. |
| `supabase/migrations/0008_catalogue_highlights.sql` | Phase 7 enrichment bounded `public.locations.highlights` jsonb array (0–6 sourced objects) for standard-city "places to explore", with schema-cache reload. |
| `scripts/ingest_catalogue.py` | Phase 7C dry-run-first, streamed JSONL/NDJSON/CSV ingestion: 32 KiB row cap, 1–1000 row chunks, strict schema/forbidden-blob checks, validated nested location highlights (0–6, public source URLs), stable keys, reference checks, mandatory public provenance/licence/`last_verified_at`, full-coverage-only deep rows, indicative service-pattern notes, idempotent upserts with `--apply` (including JSONB highlights), per-chunk commits on its own connection and safe reports. |
| `scripts/catalogue_scale_check.py` | Rolled-back free-tier-safe scale/`EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` check (default 1,500 synthetic destinations + 10,000 synthetic activities; never commits fixtures; configurable max query ms). |
| `supabase/seed/catalogue_enrichment.json` | Versioned Phase 6B/6D/7C content: 25 full location profiles, 50 hotel details, 100 activity details, 122 directional route notes, 102 curated indicative service patterns (flight/train/bus/ferry) and 50 nearby excursions, each with public provenance, licence and verification date. |
| `supabase/seed/catalogue_pilot/` | Applied 67-row five-city enrichment pilot (Amritsar, Varanasi, Udaipur, Jodhpur, Rishikesh): 5 full profile updates, 10 generic stay categories, 20 activities, 22 directed hub routes and 10 nearby excursions with Wikipedia/CC BY-SA 4.0 provenance; reconciled into the canonical expansion location rows. |
| `reports/catalogue_metadata_review.md` | Review record for the 2026-12-29 standard-profile planning metadata update: 53-row table, methodology/caveats, dry-run/apply result and hosted verification (83/83 locations with complete planning metadata; 83/83 destinations with non-empty nearby/similar recommendations). |
| `.github/workflows/ci.yml` | CI: backend tests (+ opt-in transactional hosted DB integration), frontend typecheck/lint/Vitest/build, and optional browser e2e when Supabase repository secrets exist. |
| `.github/workflows/deploy.yml` | Post-CI production deploy: triggers Render deploy hook and Vercel production CLI when deploy secrets exist; skips with a clear message otherwise. |
| `.github/workflows/smoke.yml` | Scheduled (every 30 minutes) and manual `scripts/post_deploy_smoke.py` run when `SMOKE_API_URL`/`SMOKE_WEB_URL` repository variables exist. |
| `scripts/post_deploy_smoke.py` | Stdlib smoke script: liveness/readiness, public catalogue with 6B metadata and PostgreSQL filters/facets pagination, lightweight summary payloads, top-N suggestions and `plan_ready` filtering, viewport-bounded map markers, private nearest-hub lookup (including plan-ready mode), curated `/service-patterns`, fast info with curated lists, auth gating, safe 404, planning within budget with attached service patterns and budget/time guidance, excess-budget/extra-day guidance, overview-only `PLANNING_UNAVAILABLE` alternatives, public cache headers, oversized-body rejection, frontend security headers, optional signup/sign-in, AI grounded/fallback checks, save/reopen/publish/anonymous-share/RLS checks and cleanup. |
| `render.yaml` | Render Blueprint for the FastAPI service (Python 3.13, free plan, `/health` check, `sync: false` secret prompts). |
| `tests/test_postgres_integration.py` | Opt-in integration tests against hosted PostgreSQL: catalogue/repository snapshot (30 `full` + 53 `standard` with reviewed planning metadata), `0006` search/suggest/facets/map/nearest queries, `0008` pilot depth/food estimates and nearby/similar recommendation queries, schema/RLS/policies/indexes/shared-view metadata, search-function `search_path`/grants, owner-only saved-trip RLS, `0005` read-only grants/service-pattern/excursion triggers, 102 curated hosted service patterns, `0007` licence constraints/full-coverage triggers/downgrade guard, and idempotent chunked ingestion with rollback verification in rolled-back transactions. |
| `.env.example` / `frontend/.env.example` | Environment variable templates; real `.env` files are gitignored. |
| `Procfile` | Starts Uvicorn using the platform-provided `$PORT`. |

## External services

- **Supabase PostgreSQL + Auth (required for full functionality):** create a project, copy the **Connect → Session pooler** connection string (port 5432, SSL) for `DATABASE_URL`, and keep the project URL + anon/publishable key for the frontend. Add the same `SUPABASE_URL` and `SUPABASE_ANON_KEY` to the **backend** so `/ai/itinerary` and `include_ai=true` can verify browser bearer tokens via `/auth/v1/user`. Never expose the database password or Supabase service-role key in frontend variables, and never use the service-role key for token verification. Apply migrations through `0008_catalogue_highlights.sql` and seed/import before deploying tier-aware/highlight-aware code.
- **Google Gemini (optional):** set `GEMINI_API_KEY` on the backend to enable grounded AI guides and optional destination notes. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`; set a model supporting `generateContent` for your account. Gemini is only called server-side, uses a minimal JSON response schema, and responses are strictly validated. Without a key, failed calls or exhausted quotas, deterministic planner fallbacks still show trusted route days, stays, activities and stored source links.
- **AI controls (optional backend env):** `GEMINI_TIMEOUT_SECONDS` (default 12, bounds 0.5–60), `AI_CACHE_TTL_SECONDS` (3600), `AI_RATE_LIMIT_REQUESTS` (12/user), `AI_IP_RATE_LIMIT_REQUESTS` (60/IP), `AI_RATE_LIMIT_WINDOW_SECONDS` (300), `AI_DAILY_QUOTA` (25 provider calls/user/UTC day) and `SUPABASE_AUTH_TIMEOUT_SECONDS` (5). These limits are in-process; a multi-instance deployment would need shared storage. Static public reads use a separate in-process TTL cache with public `Cache-Control`, controlled by `CATALOGUE_CACHE_TTL_SECONDS` (default 300, `0` disables caching and sends `no-store`); signed-in/AI location loads and geolocation-derived `/catalogue/nearest` responses are `private, no-store` (including errors). Phase 7A/7B light list/map/suggestion responses use `LocationSummary` and Postgres search/viewport queries; `0006_catalogue_scale.sql` must be applied before deploying this code. Request bodies over 64 KiB are rejected with `413` before parsing.
- **Wikimedia Commons (seed-time only):** seeding uses the checked-in base and expansion caches (50 + 116 images); runtime does not call Commons. Refresh/sync with `image_pipeline.py --refresh-cache --scope expansion` and `--sync-db --scope all` (or `base`/`expansion` individually). Catalogue rows carry public `license_name`/`license_url` (current Wikipedia-derived editorial rows and the 174 highlights are CC BY-SA 4.0; every image keeps its own Commons author/licence/source metadata).
- **Live schedule provider (Phase 6D — not configured):** no live train/flight/bus schedule provider is enabled because no approved API credentials, free-tier terms or validated India-wide coverage are available. The app uses 102 curated indicative windows only and makes no live schedule calls. Any future provider must be integrated server-side with approval, strict timeouts, bounded TTL caching, rate limits/quotas, schema validation, safe errors/URLs and fallback to curated patterns; never scrape IRCTC/RedBus/aggregators.

## 0. CI/CD, environments and repository configuration

Workflows are committed under `.github/workflows/`:

1. **`CI`** runs on every push to `main` and pull request:
   - **backend:** Python 3.13 (latest 3.13 available in the runner toolcache; local dev pins `3.13.3` via `.python-version`), `pip install -r requirements-dev.txt`, byte-compile check, `python -m pytest -q`; then the opt-in hosted PostgreSQL integration tests if the `DATABASE_URL` secret exists (the workflow skips with a notice otherwise). Never commit `.env`.
   - **frontend:** Node 22, `npm ci`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` with placeholder public env values (no real secrets needed for build/component checks).
   - **e2e:** runs only when `DATABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` secrets are configured. It starts the real API/frontend, installs Chromium and runs Playwright. Authenticated specs additionally need `E2E_EMAIL`/`E2E_PASSWORD` (disposable test account); live AI generation in e2e is off unless you opt in locally with `E2E_TEST_AI=1`.
2. **`Deploy`** triggers via `workflow_run` after `CI` succeeds on `main` (or manually via `workflow_dispatch`). It runs the Render deploy hook and builds/deploys the Vercel production frontend. If deploy secrets are absent it skips that provider with a clear message instead of failing; configure the secrets below and protect the GitHub `main` branch so checks must pass before merge.
3. **`Smoke`** runs on a 30-minute schedule and manual dispatch when `SMOKE_API_URL` and `SMOKE_WEB_URL` variables are set. It runs `scripts/post_deploy_smoke.py`; optional smoke-account secrets enable the authenticated save/share/AI checks.

Configure repository **secrets** (Settings → Secrets and variables → Actions → Secrets; never commit values):

| Secret | Used by | Notes |
|---|---|---|
| `DATABASE_URL` | CI backend integration/e2e | Hosted Supabase PostgreSQL connection string. Used only server-side; integration tests roll back writes. |
| `NEXT_PUBLIC_SUPABASE_URL` | CI e2e | Supabase project URL (public value; stored as a secret because the e2e env block treats Supabase config as a group). Also set `NEXT_PUBLIC_SUPABASE_URL` as a repository variable for Deploy/Smoke (see below). |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | CI e2e, Deploy frontend build, Smoke | Publishable/anon key only, never service-role. |
| `RENDER_DEPLOY_HOOK_URL` | Deploy | Render service → Settings → Deploy Hook URL. |
| `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` | Deploy | Vercel account token and project identifiers from `vercel link`/project settings. |
| `E2E_EMAIL`, `E2E_PASSWORD` | CI e2e (optional) | Confirmed disposable test account for authenticated browser specs. |
| `SMOKE_EMAIL`, `SMOKE_PASSWORD` | Smoke (optional) | Confirmed test account for authenticated smoke checks. Prefer a dedicated staging/prod test account; the script deletes the trip it creates. |

Configure repository **variables** (Settings → Secrets and variables → Actions → Variables):

| Variable | Used by | Value |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | Deploy | Public API origin, e.g. `https://smart-trip-planner-api.onrender.com` (must match backend CORS). |
| `NEXT_PUBLIC_SUPABASE_URL` | Deploy, Smoke | Public Supabase project URL. |
| `SMOKE_API_URL`, `SMOKE_WEB_URL` | Smoke | Public API and frontend origins once deployed; leave unset to keep the scheduled workflow skipped. |

Staging and production should use **separate Supabase projects (or at least separate databases/keys) and separate Vercel/Render environments**, with their own values. Use GitHub Environments or provider environment groups if you need approvals/restricted secrets. Backend secrets (`DATABASE_URL`, `SUPABASE_ANON_KEY`, `GEMINI_API_KEY`) must never be exposed as `NEXT_PUBLIC_*` frontend variables. CORS on staging/production should list only that environment's exact frontend origin(s), not `*`.

## 1. Prepare Supabase

1. Create the Supabase project.
2. In **SQL Editor**, run the migrations in order:
   - `supabase/migrations/0001_initial_catalogue.sql`
   - `supabase/migrations/0002_content_and_public_trips.sql`
   - `supabase/migrations/0003_saved_trips.sql`
   - `supabase/migrations/0004_security_advisor_hardening.sql`
   - `supabase/migrations/0005_catalogue_depth.sql`
   - `supabase/migrations/0006_catalogue_scale.sql`
   - `supabase/migrations/0007_catalogue_ingestion_tiers.sql`
   - `supabase/migrations/0008_catalogue_highlights.sql`
3. Seed from your machine with `.env` pointing at the Supabase connection string:

   ```bash
   pip install -r requirements.txt
   python config.py
   python seed_db.py
   ```

   Fresh database summary after base seeding: `25 locations, 276 directed routes, 50 hotels, 100 activities, 50 images, 102 service patterns, 50 nearby excursions, 6 demo trips (21 stops)`. Then load the bundled 58-city expansion and the applied five-city pilot bundle (idempotent):

```bash
python scripts/ingest_catalogue.py --input supabase/seed/catalogue_expansion/locations.jsonl --kind locations --apply
python scripts/ingest_catalogue.py --input supabase/seed/catalogue_pilot --apply
python image_pipeline.py --sync-db --scope expansion
```

The resulting catalogue has `83 locations` (`30 full` + `53 standard`), complete reviewed planning metadata (`best_season`, `ideal_days`, `budget_tier`, `avg_food_cost_per_day`) on all 83 rows, 174 sourced highlights, 166 attributed images (50 base + 116 expansion), 298 directed routes, 60 stay categories, 120 activities and 60 nearby excursions. Re-running seeding, expansion import, pilot apply or image sync is safe and non-destructive; the five pilot rows are reconciled in the canonical expansion file so rerunning expansion cannot downgrade them. `seed_db.py` validates `supabase/seed/catalogue_enrichment.json` before writing; keep the enrichment file in sync with the base catalogue (including Phase 6B hotel/activity/route details and nearby excursions) and include public `source_url`, `license_name`, `license_url` and `last_verified_at` on every curated location/detail/highlight, service pattern or nearby excursion. Deep hotel/activity/excursion rows are only valid for `full` coverage destinations. The 53 standard-profile planning values are reviewed editorial estimates (recorded with `last_verified_at: 2026-12-29`), not live quotes; see [reports/catalogue_metadata_review.md](reports/catalogue_metadata_review.md).

4. Configure **Authentication → URL Configuration**:
   - Site URL: your frontend origin (e.g. `https://smart-trip-planner.vercel.app` or `http://localhost:3000` locally).
   - Redirect URLs: `<frontend-origin>/auth/callback`.
   - Enable the sign-in methods used by the UI (email magic link and password).
5. Confirm migrations `0003`/`0004`/`0005`/`0006`/`0007`/`0008` applied. `saved_trips` must have owner-only RLS plus the `Public can read shared trips` select policy; `shared_trips` must be a `security_invoker` view exposing only `is_public = true` rows without `user_id`; `user_id` must not be selectable by `anon` or `authenticated`; and `public.rls_auto_enable()` execute should be revoked from public roles. `service_patterns` and `nearby_excursions` must have RLS enabled, public-read policies and `SELECT`-only grants for `anon`/`authenticated` (no write grants), and `/locations` should return `region`, `themes`, `coverage_level`, `best_season`, `ideal_days`, `budget_tier` and `last_verified_at` after seeding. Verify `0006_catalogue_scale.sql` created the GIN search/filter/coordinate indexes and that `public.location_search_vector(...)` has a fixed `search_path` with execute granted only to `service_role`. Verify `0007_catalogue_ingestion_tiers.sql` reports zero null licences/provenance on locations/hotels/activities/service patterns/excursions, route licence fields are paired with `source_url`, deep-detail triggers reject non-`full` rows, downgrade guards block lowering a detailed destination, and the trigger helper functions have no `anon`/`authenticated` execute grant. Verify `0008_catalogue_highlights.sql` added the `highlights` jsonb column with the `locations_highlights_valid` array/6-item check, that all expansion rows have 3 highlights and 2 attributed images each, that all 53 `standard` rows have non-null `best_season`/`ideal_days`/`budget_tier`/`avg_food_cost_per_day` with `last_verified_at: 2026-12-29` while remaining `details_limited: true` with empty deep arrays, and that the five pilot `full` rows (Amritsar, Varanasi, Udaipur, Jodhpur, Rishikesh) have reviewed season/duration/budget/food metadata plus their deep stays, activities, excursions and route links. Verify `/catalogue/locations/delhi/recommendations` returns public-cached near/similar results, unknown slugs return 404 without public caching, and all 83 slugs have non-empty nearby and similar recommendations.
6. Review **Security Advisor** and enable **Authentication → Sign In / Providers → Email → Prevent use of leaked passwords** if your plan supports it (currently Pro and above). On Free, enforce strong passwords/email confirmation and expect that informational advisor warning to remain. Re-run `0004_security_advisor_hardening.sql` if Supabase recreates `rls_auto_enable()` or advisor grants after dashboard automation.
7. **Catalogue data guardrails (free tier):** keep images as Wikimedia URLs/attribution metadata (no image blobs in PostgreSQL), keep transport depth as compact curated service patterns rather than full timetable dumps, and do not scrape IRCTC/RedBus/aggregators. Every curated location/detail/pattern/excursion must carry public `source_url`, `license_name`, `license_url` and `last_verified_at`; Phase 6B/6D hotel/activity/route details, the five-city pilot depth, 102 service windows, 60 excursions and all 53 standard-profile season/duration/budget/food planning values are reviewed editorial guidance (planning estimates, not live quotes). `service_patterns` are explicitly indicative frequency/time windows only—no operator names, train/flight numbers or live availability—and live provider integration remains disabled until an approved provider is available with server-side credentials, timeouts, bounded TTL cache, rate limits, safe errors and curated fallback.

**Scale, ingestion and coverage-tier guardrails:** the Phase 7 target is roughly 1,000-2,000 curated India destinations and 10,000-50,000 POIs/activities on free-tier services. Load imports with `scripts/ingest_catalogue.py` in dry-run first (optionally `--offline` for profiles-only or intra-import checks), review the JSON report, then use `--apply --chunk-size 500` (max 1000) with a fresh backup. Rows are capped at 32 KiB; JSONL/NDJSON/CSV fields and references are strictly checked; image blobs, timetable dumps, credentials in URLs, private/reserved hosts and non-public licences are rejected. `full` destinations may own verified hotels/activities/excursions; `standard`/`basic` render only available curated fields with a safe `details_limited`/coverage note and API/repository suppression of deep arrays, and PostgreSQL triggers enforce that only `full` owns deep rows. A failed later chunk leaves earlier idempotently committed chunks in place; rerun the same input after fixing the issue. The bundled expansion file (`supabase/seed/catalogue_expansion/locations.jsonl`) is already imported into the hosted project (currently 30 `full` + 53 `standard`, including the five pilot-promoted cities) with 174 sourced highlights, 116 attributed images and reviewed season/duration/budget/food planning metadata for all 53 standard rows; its five pilot rows are reconciled so rerunning it cannot downgrade them, and `supabase/seed/catalogue_pilot/` supplies their deep stays/activities/routes/excursions. See [reports/catalogue_metadata_review.md](reports/catalogue_metadata_review.md) for the metadata review table and verification notes. The expansion file itself adds no deep rows, routes, schedules or prices. Keep public list/map/suggestion/recommendation reads lightweight with public cache headers/CDN caching and heavy destination details lazy; auth/AI/nearest remain `private, no-store`. Use `scripts/catalogue_scale_check.py --report ...` for a rolled-back 1,500-destination/10,000-activity EXPLAIN/performance check before bulk load; no fixtures or timetable dumps are committed and Supabase Pro-only features are out of scope.

## 2. Deploy the backend (Render or Railway)

### Render

1. Push the repository to GitHub (confirm `.env`, `frontend/.env.local` and `frontend/.next` are not tracked).
2. In Render create a **Web Service** connected to the repository, or use **New → Blueprint** with the committed `render.yaml`. The Blueprint sets the free plan, Python 3.13, `/health` health check and prompts for `sync: false` variables.
3. Use:
   - **Runtime:** Python 3.13
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT --no-access-log` (or the `Procfile`). `--no-access-log` avoids duplicate plain-text Uvicorn access lines containing query strings; the app emits structured JSON access logs instead.
4. Environment variables:
   - `DATABASE_URL` — Supabase session pooler URI with SSL.
   - `SUPABASE_URL` — Supabase project URL (server-side bearer verification for AI).
   - `SUPABASE_ANON_KEY` — Supabase publishable/anon key (never service-role), used as the Auth verification `apikey`.
   - `GEMINI_API_KEY` — optional; enables grounded Gemini guides/notes.
   - `GEMINI_MODEL` — optional; default `gemini-3.5-flash-lite`.
   - Optional AI/scale bounds: `GEMINI_TIMEOUT_SECONDS`, `AI_CACHE_TTL_SECONDS`, `AI_RATE_LIMIT_REQUESTS`, `AI_IP_RATE_LIMIT_REQUESTS`, `AI_RATE_LIMIT_WINDOW_SECONDS`, `AI_DAILY_QUOTA`, `SUPABASE_AUTH_TIMEOUT_SECONDS`, `CATALOGUE_CACHE_TTL_SECONDS`.
   - `CORS_ORIGINS=https://<your-frontend-origin>` — comma-separated list; avoid `*` in production.
   - `FRONTEND_URL=https://<your-frontend-origin>` — makes the API root `307` redirect to the frontend.
5. Deploy and note the backend URL, e.g. `https://smart-trip-planner-api.onrender.com`. Check `/health` returns `{"status":"ok"}`, `/ready` returns `{"status":"ready","checks":{"database":"ok"}}`, responses include security headers and `X-Request-ID`, public catalogue responses include `Cache-Control: public, max-age=...`, and unauthenticated `POST /ai/itinerary` returns `401 AUTH_REQUIRED`.
6. Copy the Render **Deploy Hook URL** into the GitHub `RENDER_DEPLOY_HOOK_URL` secret so `.github/workflows/deploy.yml` can trigger deploys after CI passes. Use `/health` as the Render health check (keep it cheap and independent of the database); monitor `/ready` externally so a database outage is visible without causing restart loops.

### Railway

1. Connect the GitHub repository.
2. Add the same environment variables as above.
3. Railway can use the `Procfile`; otherwise set the start command to `uvicorn main:app --host 0.0.0.0 --port $PORT --no-access-log`.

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
8. Set GitHub repository **variables** `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and (after rollout) `SMOKE_API_URL`/`SMOKE_WEB_URL`; set **secrets** `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`. This enables the post-CI `Deploy` workflow and scheduled `Smoke` workflow. `Deploy` runs `vercel pull/build/deploy --prod` from `frontend/`; the Vercel project Root Directory must be `frontend`.

## Verify a deployment

1. Locally run `python config.py`, `python -m pytest`, the opt-in hosted integration tests (`RUN_DATABASE_INTEGRATION_TESTS=1 python -m pytest tests/test_postgres_integration.py`), and in `frontend/` run `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` and (with both servers running) `npm run test:e2e`.
2. Open the backend `/health` → `{"status":"ok"}` and `/ready` → `{"status":"ready","checks":{"database":"ok"}}`; check responses include `X-Request-ID` and security headers. Force a bad DB URL locally to confirm `/ready` returns `503` with no connection details.
3. Open the frontend landing page; confirm theme toggle persists light/dark/system and reduced-motion works.
4. Open `/plan`: confirm the map is populated with clustered markers, search finds a destination, and clicking opens the destination panel with attributed photos/source/public trips.
5. Plan a route with multiple destinations, return leg, mode preferences and budget; confirm all options load, mode-coloured map lines fit the viewport, budget/day breakdown renders, and JSON export downloads.
6. Test a budget below the minimum; confirm the error offers a one-click set-budget-and-retry action.
7. As a guest, plan a trip and click **Save trip**; confirm it prompts sign-in and preserves the pending snapshot (`stp-pending-trip`) across login.
8. Sign in (magic link or password); confirm `/auth/callback` completes and the planner resumes the pending save. Save the trip, open `/trips`, reopen `/trips/[id]`, toggle selected route option, make it public, copy the `/shared/<token>` link, and verify the link in a signed-out/incognito window shows the read-only trip. Delete a test trip and confirm removal.
9. Attempt to access another user's `/trips/[id]`/saved row and confirm RLS blocks it.
10. Confirm `/location-info/{name}?include_ai=false` returns quickly with `region`/`themes` metadata plus non-empty `hotels`, `activities` and `nearby_excursions` lists for a seeded hub such as Chennai; confirm `/service-patterns?from=Bengaluru&to=Hampi&mode=TRAIN` returns curated indicative pattern metadata with source/verification fields and that planned route legs show collapsible service windows with confirm-before-booking notes. Confirm `/location-info/{name}?include_ai=true` and `POST /ai/itinerary` return `401` without a Bearer token and work with a signed-in Supabase session. Generate an AI note/guide, verify structured days and grounding source links render as components, and confirm fallback works with `GEMINI_API_KEY` unset in staging.
11. Confirm the backend root `/` redirects `307` to your frontend URL, API/Next.js responses include the expected security headers, and `frontend` pages load map tiles/images under the CSP with no console errors.
12. Run `scripts/post_deploy_smoke.py` against the public URLs (see below) and confirm a CI run + `Deploy` workflow run succeed after a push to `main`.

## Post-deploy smoke tests

The stdlib script (`scripts/post_deploy_smoke.py`) never prints credentials or tokens and supports both guest and authenticated checks:

```powershell
# Guest/health/security/planning checks (no account required)
.\.venv\Scripts\python.exe scripts\post_deploy_smoke.py `
  --api-url https://<api-origin> --web-url https://<web-origin>
```

What the guest pass verifies: API `/health`, `/ready` database check, `/locations` (including niche destination plus region metadata), `/catalogue/locations` filtered/paginated lightweight summaries (`region=South India&theme=heritage&page=1&page_size=5`) and `/catalogue/facets` (25+ total, regions/themes/seasons/budget tiers), `/catalogue/suggest?q=ch&limit=5` top-N suggestions, plan-ready suggestion filtering (`plan_ready=true` includes full Mumbai and excludes standard Aurangabad), viewport-bounded `/catalogue/map?bbox=72.5,8,80.5,16&limit=10` markers, private `no-store` `/catalogue/nearest` lookup (including a plan-ready full hub near Aurangabad), public catalogue `Cache-Control` headers, curated `/service-patterns?from=Bengaluru&to=Hampi&mode=TRAIN` windows/provenance, public fast `/location-info/Chennai?include_ai=false` with curated hotel/activity/excursion lists, auth gating (`401 AUTH_REQUIRED`) for AI notes and `/ai/itinerary`, a multi-destination `/plan-trip` within budget with a recommended option, matching leg service patterns and `guidance`, an excess-budget/extra-day Chennai plan with recommended-budget and nearby-place guidance, overview-only Aurangabad returning `422 PLANNING_UNAVAILABLE` with nearby plan-ready alternatives, safe `404 CITY_NOT_FOUND`, and frontend security headers (`CSP`, `nosniff`, `DENY`, no `X-Powered-By`).

Authenticated checks (planning save/reopen/publish/anonymous share/RLS/cleanup plus AI grounding) require:

- `SUPABASE_URL` (or `NEXT_PUBLIC_SUPABASE_URL`) and `SUPABASE_ANON_KEY` (or `NEXT_PUBLIC_SUPABASE_ANON_KEY`) in the environment so the script can sign in via Supabase Auth and use PostgREST. Use only the anon/publishable key.
- Either an existing confirmed test account via `SMOKE_EMAIL`/`SMOKE_PASSWORD`, or signup mode via `SMOKE_SIGNUP_EMAIL`/`SMOKE_SIGNUP_PASSWORD` (or `--email/--password/--signup-email/--signup-password`). Add `--require-auth` to fail rather than skip when no account is configured. Signup mode requires the Supabase project to return a session immediately (email confirmation disabled/auto-confirmed for the test user); otherwise use a pre-confirmed test account. Signup mode creates a real auth user; use it on staging or clean it up via the Supabase dashboard/admin API.
- `--expect-fallback` on staging with `GEMINI_API_KEY` deliberately unset to prove `generated_by=planner_fallback` with a notice; `--expect-gemini` to require live Gemini; omit both in production to accept either grounded provider output or deterministic fallback.
- The script inserts one saved trip, verifies private rows are hidden from anonymous callers and the owner can reopen it, publishes it, checks anonymous `shared_trips` access, denied `user_id` column access, then deletes the trip in a `finally` block. It prints only status/check names.

The `Smoke` workflow runs the guest/authenticated checks (when `SMOKE_EMAIL`/`SMOKE_PASSWORD` secrets are set) every 30 minutes once `SMOKE_API_URL` and `SMOKE_WEB_URL` variables are configured. Configure a separate external uptime monitor on `/ready` (and optionally the frontend `/`) for alerting; the AI fallback path is covered by unit tests and stage `--expect-fallback` runs, while production smoke accepts either path.

## Backups, migrations and schema operations

- **Migrations:** files `supabase/migrations/0001`-`0008` are additive and safe to re-apply, and are **not tracked by a migration table**. Apply a new file once in order (first staging, then production) using Supabase SQL Editor or `psql "$DATABASE_URL" -f <file>`; do not treat the files as a rollback mechanism. Keep changes additive: add nullable columns/tables/policies first, deploy compatible code, then remove old fields in a later migration. Apply `0005_catalogue_depth.sql` before deploying code that reads the new location metadata or running the Phase 6A/6B seeder. Apply `0006_catalogue_scale.sql` before deploying Phase 7 code that calls the PostgreSQL search function/indexes or new `/catalogue/*` endpoints. Apply `0007_catalogue_ingestion_tiers.sql` before the updated seeder, ingestion tool or tier-aware API/UI; it backfills existing Wikipedia-derived rows as `CC BY-SA 4.0`, makes licence/provenance mandatory, and installs full-coverage-only deep-detail triggers and downgrade guards. Apply `0008_catalogue_highlights.sql` before importing highlights or deploying highlight-aware `/location-info`/destination-panel code; it adds the bounded `highlights` jsonb column and reloads the PostgREST schema cache.
- **Indexes/policies:** the migrations configure read-only RLS on catalogue/content tables, owner-only RLS plus a public-row select policy on `public.saved_trips`, column SELECT grants that omit `user_id`, and `public.shared_trips` as a `security_invoker` view exposing only `is_public = true` rows without `user_id`. `service_patterns` and `nearby_excursions` use read-only public RLS policies and `SELECT`-only grants; their composite unique constraints (`route_id, pattern_key` and `hub_location_id, slug`) also support route/hub lookups and foreign-key prefixes, avoiding redundant indexes flagged by the performance advisor. A partial `locations_nearest_hub_idx` supports future hub lookups of niche locations. Indexes cover location name search, route destination lookups/FKs, primary images, saved-trip owner/created ordering and share tokens; migration `0004` removes earlier redundant indexes. Phase 7A/7B migration `0006_catalogue_scale.sql` adds the immutable full-text prefix search helper (`public.location_search_vector(...)`, fixed `search_path`, execute only `service_role`) with a GIN search index plus region, budget tier, best-season, ideal-days, themes and coordinate indexes for server-side discovery, suggestions, viewport markers and nearest lookup. Phase 7C/7D migration `0007_catalogue_ingestion_tiers.sql` adds licence columns/constraints and security-definer trigger helpers (`search_path` fixed, execute revoked from `PUBLIC`/`anon`/`authenticated`) that reject deep rows for non-full destinations and block downgrades with existing details. Re-review indexes with EXPLAIN on a larger curated dataset before bulk scale-ups; `scripts/catalogue_scale_check.py` runs a rolled-back 1,500-destination/10,000-activity check and reports server execution times, plan nodes and zero residual rows. The integration test asserts these policies/indexes, view reloptions, column/function grants, trigger behavior, rollback/apply idempotency and owner/public RLS behavior; update it when adding schema objects, and verify new policies with owner, second-user and anonymous roles.
- **Advisor follow-up:** if Supabase's `ensure_rls` event trigger/helper is recreated, re-apply the `revoke execute on function public.rls_auto_enable()` block from `0004` (the trigger continues to work for owner DDL). Leaked-password protection is an Auth dashboard toggle, not SQL, and requires a Pro plan or above.
- **Backups:** before every production migration, seed or bulk operation, take an export. Supabase plan backups/PITR depend on the project plan and are not guaranteed on the free tier; if unavailable, run `pg_dump "$DATABASE_URL" --format=custom --no-owner --no-privileges --file=<encrypted-backup>.dump`, store the backup encrypted outside the repository and define an RPO/RTO. Never commit dumps or `.env` files. For bulk ingestion, dry-run and review the capped report first; `--apply` commits validated chunks separately, so back up before first apply and remember a mid-run failure can leave earlier idempotent chunks committed.
- **Restore drill:** restore to a fresh Supabase project/database (never overwrite production), keep the required `auth` schema/extensions/grants and run migrations if restoring only `public`, then run `config.py`, the catalogue read-only checks and a guest smoke test. Document the restore date/result; a backup is not trusted until restored once.
- **Test data hygiene:** run the hosted integration tests with `RUN_DATABASE_INTEGRATION_TESTS=1` (transactional writes are explicitly rolled back, and the CLI commit check deletes its temporary location row in a `finally` block), and remove disposable smoke/Playwright users and trips after verification. Check `auth.users`, `public.saved_trips` and `public.locations` for leftovers.

## Logs, health checks and monitoring

- `GET /health` is a cheap liveness check with no database dependency; `GET /ready` runs a bounded `select 1` (`connect_timeout=5`) and returns `200 {"status":"ready","checks":{"database":"ok"}}` or `503 {"status":"not_ready","checks":{"database":"error"}}` without leaking errors/connection strings.
- Each request emits a JSON access log event `http_request` on logger `stp.access` with UTC timestamp, request ID, method, path (no query string), status and duration. Incoming `X-Request-ID` is accepted only if it matches `[A-Za-z0-9._-]{1,64}`, otherwise generated; the response echoes `X-Request-ID`. Authorization headers, bodies, tokens and query strings are never logged. The app attaches a JSON-line handler for standalone runs and disables Uvicorn's plain-text access log (`--no-access-log`/`access_log=False`) so query strings do not leak into duplicate provider log lines.
- Use the platform log drain/dashboard; provider failures are logged server-side by exception class only where relevant. Do not add secret/env values to logs or error responses.
- Point Render health checks at `/health` and an external uptime monitor at `/ready`, frontend `/`, and the scheduled `Smoke` workflow at both origins. Alert on repeated `/ready` 503s, frontend failures or smoke failures. The in-process AI/catalogue cache, quota and rate-limit state is per instance; a CDN can serve public `Cache-Control` responses, while multi-instance stateful quotas need a shared store, so keep the free single API instance until then.

## Local quality checks reference

```powershell
# Backend (unit/contract, plus opt-in transactional hosted integration)
.\.venv\Scripts\python.exe -m pytest -q
$env:RUN_DATABASE_INTEGRATION_TESTS = "1"
.\.venv\Scripts\python.exe -m pytest -q tests\test_postgres_integration.py

# Phase 7C/7D catalogue ingestion dry-run and rolled-back scale check
.\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input <file-or-directory> --dry-run --report reports\ingest-dry-run.json
.\.venv\Scripts\python.exe scripts\catalogue_scale_check.py --report reports\scale-check.json

# Frontend checks and component tests
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build

# Playwright (API :8000 and frontend :3000 must be running)
$env:E2E_BASE_URL = "http://127.0.0.1:3000"
# Optional: $env:E2E_BROWSER_CHANNEL = "chrome"
# Optional: $env:E2E_EMAIL / $env:E2E_PASSWORD for authenticated specs
# Optional: $env:E2E_TEST_AI = "1" for live Gemini guide spec
npm run test:e2e
```

Current local verification: backend `194 passed, 6 skipped` including plan-ready coverage guards, `PLANNING_UNAVAILABLE` alternatives, excess-budget/extra-day guidance and unchanged `DATA_INCOMPLETE`; hosted PostgreSQL integration `6 passed` with rollback/cleanup, including `0006` search/suggestion/facets/map/nearest checks, the 83-destination catalogue (30 `full` + 53 `standard`), complete reviewed planning metadata on all 53 standard profiles, applied five-city pilot metadata/food estimates/deep rows, nearby/similar recommendation ranking, 174 sourced highlights, 166 attributed images, `0007` licence/trigger/downgrade plus `0008` highlights constraint, and chunked ingestion idempotency/JSONB highlights plus CLI commit persistence; frontend `35 passed` across 7 Vitest files including plan-ready picker filtering, disabled overview-only actions and guidance rendering; typecheck/lint/build pass; rolled-back scale check loaded 1,500 destinations and 10,000 activities with slowest `EXPLAIN ANALYZE` query `11.397 ms` and zero residual rows. A live coverage check confirmed all 83/83 destinations have non-empty nearby and similar recommendations. Earlier browser/local Playwright verification covered 5 journeys; the latest local guest smoke passed all 26 guest checks (authenticated journey skipped) including plan-ready filtering, guidance, excess-budget/extra-day guidance and overview-only planning rejection. Public rollout, authenticated hosted smoke and a full emailed magic-link click-through remain pending as noted above.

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

- **Dev login page stays on “Checking your session…” / HMR WebSocket fails / React does not hydrate:** Next 16 dev blocks unknown dev origins. `frontend/next.config.ts` allowlists `127.0.0.1` via `allowedDevOrigins`, so both `http://localhost:3000` and `http://127.0.0.1:3000` work after restarting `npm run dev`. If you see `Blocked cross-origin request to Next.js dev resource /_next/hmr`, restart the frontend dev server after config changes (or open `http://localhost:3000`); production `npm run start`/Vercel builds are unaffected. Make sure the API is also running for planner/AI requests.

- **503 configuration error:** `DATABASE_URL` is missing/malformed, or `GEMINI_MODEL` is invalid. Run `python config.py` with the same environment.
- **Database connection errors:** use the Supabase session pooler host/port 5432 with `sslmode=require`; URL-encode special password characters; ensure network access.
- **`relation "public.locations" ... does not exist`:** apply `0001_initial_catalogue.sql`.
- **`relation "public.location_images" ... does not exist`:** apply `0002_content_and_public_trips.sql`.
- **Missing Phase 6A/6B columns/tables or empty destination detail (`region`, `themes`, `service_patterns`, `nearby_excursions`, `hotels`, `activities`):** apply `0005_catalogue_depth.sql`, then re-run `python seed_db.py` so all 25 base full-coverage destination profiles, 50 hotel details, 100 activity details, route guidance and 50 nearby excursions are populated. If the catalogue shows only 25 destinations, import the 58-city expansion with `python scripts/ingest_catalogue.py --input supabase/seed/catalogue_expansion/locations.jsonl --kind locations --apply`, then apply the five-city pilot with `python scripts/ingest_catalogue.py --input supabase/seed/catalogue_pilot --apply` (expected hosted total: 83 locations, 30 `full` + 53 `standard`, 298 routes, 60 hotels, 120 activities, 60 excursions). If seeding rejects `catalogue_enrichment.json`, the error names the invalid record/field; ensure every location has a profile and every detail/pattern/excursion has a public `source_url` and `last_verified_at`.
- **Saved trips/shared links fail:** apply `0003_saved_trips.sql` and then `0004_security_advisor_hardening.sql`; check `NEXT_PUBLIC_SUPABASE_URL` and anon key are set in the frontend deployment (redeploy after adding build-time env vars). If public shares fail after `0004`, confirm the `Public can read shared trips` RLS policy, the `security_invoker=true` view option, and `SELECT` column grants (including `is_public`) on `saved_trips`; do not revert to a definer view.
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
- **500 errors:** inspect platform logs; API responses intentionally omit internal details. JSON request logs include `request_id` (also returned as `X-Request-ID`) and status/latency without tokens.
- **413 `Request body is too large`:** request bodies over 64 KiB are rejected before parsing to protect free-tier resources; planner/AI JSON payloads should be far smaller, so check for unexpectedly large client payloads or a proxy adding body data.
- **Readiness `/ready` returns 503:** database is unreachable or `DATABASE_URL` is missing/malformed; check the API logs for the exception class (no connection strings are logged), Supabase project status/network and pooler settings. `/health` staying `200` while `/ready` is `503` points to a database/configuration issue rather than a dead process.
- **CI skips integration/e2e or Deploy skips providers:** required GitHub repository secrets/variables are not configured (see the table in section 0). Integration/e2e require `DATABASE_URL` plus Supabase env secrets; Deploy requires the Render hook and `VERCEL_*` secrets; Smoke requires `SMOKE_API_URL`/`SMOKE_WEB_URL` variables.
- **Playwright specs skip or fail:** install Chromium (`npx playwright install chromium`) or set `E2E_BROWSER_CHANNEL=chrome`; ensure both servers are running and the frontend was built with the intended `NEXT_PUBLIC_*` env values. Authenticated tests skip without `E2E_EMAIL`/`E2E_PASSWORD`, and live AI requires `E2E_TEST_AI=1`. Traces/screenshots are written to `frontend/test-results/` on failures (gitignored).
- **Smoke script fails on `cleanup_delete_saved_trip` or login:** inspect the printed check name only (it does not print secrets); confirm the test account is confirmed, `SUPABASE_URL`/anon key match the deployment project and the saved trip was not left behind; delete leftover smoke trips/users as needed. `smoke_supabase_env_present` fails when the script's environment lacks `SUPABASE_URL`/`NEXT_PUBLIC_SUPABASE_URL` or the anon key.
- **Backup/restore or RLS policy check fails:** verify migrations `0001`-`0008` were applied in order in the target project and re-run `RUN_DATABASE_INTEGRATION_TESTS=1 python -m pytest -q tests/test_postgres_integration.py`. Do not disable RLS to work around policy errors. If `saved_trips` or `shared_trips` was restored from an older snapshot, re-apply `0004_security_advisor_hardening.sql` and run `notify pgrst, 'reload schema'`; for missing Phase 6A tables/columns, re-apply `0005_catalogue_depth.sql` and re-run `python seed_db.py`. For missing Phase 7 search/filter indexes or `function public.location_search_vector(...) does not exist`, re-apply `0006_catalogue_scale.sql` and verify `/catalogue/locations`, `/catalogue/suggest`, `/catalogue/map` and `/catalogue/nearest` response headers/limits. For missing licence columns, `null value in column "license_name"` / `license_url`, violation of `catalogue_details_require_full_coverage`, violation of `locations_details_block_coverage_downgrade`, or licence-pair/check errors, re-apply `0007_catalogue_ingestion_tiers.sql`; downgrade only after deleting/moving the destination's deep hotel/activity/excursion rows. If `column "highlights" does not exist`, `locations_highlights_valid` constraint errors occur, or standard-city places-to-explore cards are missing, re-apply `0008_catalogue_highlights.sql`, re-run `python scripts/ingest_catalogue.py --input supabase/seed/catalogue_expansion/locations.jsonl --kind locations --apply` and `python image_pipeline.py --sync-db --scope expansion`. For ingestion validation failures, run a dry-run report and fix only the named field/row (reports never include credentials or raw row values); see README.md for stable keys and field rules.
- **Limited-details notice for a destination:** `coverage_level` is `standard` or `basic` (or missing/unknown normalizes to `basic`). Deep hotels/activities/excursions are intentionally hidden and empty with `details_limited: true`; available photos and sourced highlights still render in "Places to explore". Planner actions are disabled for these profiles and `POST /plan-trip` returns `PLANNING_UNAVAILABLE` with nearby plan-ready alternatives; use `/catalogue/suggest?plan_ready=true` or `/catalogue/nearest?plan_ready=true` in planners. Add verified provenance/licence-checked rows and promote to `full` only after removing the tier restriction is justified. Do not bypass the trigger by faking full coverage without real details.
