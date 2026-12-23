# Smart Trip Planner

AI-assisted, transport-aware multi-city trip planning for India. Explore destinations on an interactive map, plan a complete round trip from a starting city, compare budget-safe flight/train/ferry/bus/road alternatives, and save or share the itinerary.

> **Project status:** Phases 0–3 complete, including live hosted-Supabase Auth, guest-save resume, owner-only RLS, saved-trip management and public-share browser verification. Phase 4 (grounded AI and security hardening) is next. The app is not yet publicly deployed.
>
> _Last updated: 23 December 2026._

## What exists today

| Area | Status | What exists |
|---|---|---|
| Backend API | Complete | FastAPI serves `/health`, `/locations`, `/location-info/{name}` (with optional `?include_ai=false`), `/public-trips`, `/plan-trip`, `/generate-itinerary`, static destination images, and an API-metadata/redirect root. |
| Route planning | Complete | Dijkstra graph search, Held-Karp destination ordering (up to 8 destinations), return-to-source leg, mode filters, intermediate/famous stops and comparable route alternatives. |
| Budget allocation | Complete | Exact day allocation, cheapest valid hotel/food, preference-filtered activities, 5% contingency and a strict budget cap. Insufficient budgets return `minimum_budget`. |
| Storage | Complete | Hosted Supabase PostgreSQL stores catalogue data, attributed images, public/demo trips and user saved trips. Additive idempotent SQL migrations; no local PostgreSQL, Neo4j or ChromaDB needed. |
| Catalogue | Complete | India-first catalogue: 20 destinations, 202 directed route rows across air/rail/ferry/bus/road, 40 hotel tiers, 80 activities, 40 attributed Wikimedia Commons photos and 6 demo public trips. |
| Frontend | Phase 3 | Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4, Framer Motion, React Leaflet and clustered markers in `frontend/`. |
| Interactive map | Phase 3 | Pre-populated clustered map, map destination search, clickable marker/card details, photo carousel with attribution/licence/source links, public trip ideas, and **Add stop** / **Plan from here** actions. |
| Planner | Phase 3 | Source/destination autocomplete, destination chips, date/days/budget controls, travel style, mode toggles, return-leg toggle, quick routes, browser geolocation fallback to the nearest catalogue hub, validation, minimum-budget retry and stale-plan warnings. |
| Results | Phase 3 | Mode-coloured route lines, option comparison for all alternatives, budget breakdown, day allocation, itinerary details, save, share and JSON export. |
| Accounts and sharing | Phase 3 (live verified) | Supabase Auth (magic link and password), owner-only `saved_trips` RLS, guest planning with sign-in only on save, post-login resume of pending saves, `/trips`, `/trips/[id]`, public/private sharing and anonymous `/shared/[token]` view. |
| Themes and accessibility | Phase 3 | Light/dark/system themes with persisted preference and no flash, keyboard-friendly comboboxes/dialogs, focus handling, reduced-motion support and responsive mobile layouts. |
| AI content | Working prototype | Gemini generates optional destination notes and a legacy day-by-day itinerary. Destination info loads without AI by default in the new UI and requests an optional note explicitly. Phase 4 covers grounded structured output and hardening. |
| Deployment | Prepared, not deployed | Split deployment target: Next.js on Vercel, FastAPI on Render/Railway, Supabase PostgreSQL/Auth. See [DEPLOY.md](DEPLOY.md). |

### Recent verification

- Backend tests pass (85 tests covering routing, budgeting, API contracts, content endpoints, repository mapping, seed data, image licensing and configuration).
- Frontend `npm run typecheck`, `npm run lint` and `npm run build` pass.
- Browser smoke tests passed for landing, light/dark themes, clustered/searchable map, destination panel fast load with attribution/public trips, adding stops, quick routes, mode toggles, planning, budget-too-low recovery with one-click minimum budget retry, all route options, mode-coloured polylines fitting the map viewport, JSON export, guest save sign-in prompt, mobile layout without horizontal overflow, and reduced-motion emulation.
- Unconfigured auth-facing pages (`/trips`, `/trips/[id]`, `/shared/[token]`) show clear Supabase configuration states.
- Migration `0003_saved_trips.sql` was applied to the hosted Supabase project; live checks confirmed `public.saved_trips`, `public.shared_trips` and owner-only policies exist.
- Live hosted-Supabase browser verification passed for password sign-in, guest plan → save → sign-in → restored save dialog, saving and reopening `/trips/[id]`, persisted route-option selection, `/trips` listing on desktop, public/private toggle, anonymous `/shared/<token>` read-only view and immediate share revocation after making a trip private. Test users and trips were removed after verification.
- Live RLS checks passed with two authenticated users and anonymous requests: another user could not read, update, delete or spoof-insert an owner's trip; anonymous requests could not read `saved_trips`; public shares exposed only through `shared_trips` without `user_id`.
- Signing out from `/trips` or `/trips/[id]` returns home cleanly; direct signed-out visits still redirect to sign-in with a `next` destination.
- Magic-link request UI, rate-limit error handling and invalid `/auth/callback` recovery were verified. A full emailed magic-link click-through remains a deployment check because Supabase's hosted default email sender is rate-limited (use a real inbox or custom SMTP).

## Architecture

```text
Next.js frontend (frontend/)
  |  React Leaflet + marker clustering, planner/results UI, Supabase Auth client
  |  REST (NEXT_PUBLIC_API_BASE_URL)          Supabase JS (anon key + RLS)
  v                                          v
FastAPI API (main.py)                    Supabase Auth + PostgreSQL/PostgREST
  |  planner/ service                         |  saved_trips (owner-only RLS)
  |  routing + budgeting                      |  shared_trips (public rows only view)
  v                                          v
Supabase PostgreSQL catalogue  <-------------+
  (locations, transport_routes, hotels,
   activities, location_images, public_trips)

Google Gemini API (optional destination notes and legacy itinerary)
```

- The API root `/` returns API metadata JSON, or a `307` redirect to `FRONTEND_URL` when configured.
- The legacy root `index.html` was removed; the Next.js app is the only frontend.
- Supabase is the single data platform: PostgreSQL stores catalogue data and saved/shared trips; Auth manages sessions. Routing stays in Python for testability and deterministic results.
- Guests can plan, compare and export without an account. Saving requires sign-in: the pending trip is stored in `sessionStorage` (`stp-pending-trip`) and restored after `/login?next=/plan?resumeSave=1`.

## Project structure

```text
.
├── main.py                         # FastAPI app, routes and error handling
├── config.py                       # Environment loading and validation
├── planner/                        # Routing, budget allocation, schemas, repository, service
├── frontend/
│   ├── src/app/                    # Next.js pages: /, /login, /plan, /trips, /shared/[token], /auth/callback
│   ├── src/components/             # Map, destination panel, planner, results, saved/shared views, theme/auth
│   ├── src/lib/                    # API client, types, constants, Supabase client, export helpers, utils
│   ├── package.json / lockfile
│   └── .env.example                # Public frontend variables template
├── supabase/
│   ├── migrations/
│   │   ├── 0001_initial_catalogue.sql
│   │   ├── 0002_content_and_public_trips.sql
│   │   └── 0003_saved_trips.sql
│   └── seed/location_images.json   # Cached Wikimedia Commons attribution metadata
├── seed_data.py / seed_db.py       # Catalogue validation and idempotent seeder
├── image_pipeline.py               # Wikimedia metadata refresh/sync
├── tests/                          # Backend test suite
├── requirements*.txt               # Python dependencies
├── README.md
├── DEPLOY.md
└── info.txt                        # Original project brief
```

## Local development

### Prerequisites

- Python **3.13** (verified; see `.python-version`)
- Node.js **20+** and npm
- A Supabase project (free tier is sufficient) for catalogue storage, Auth and saved trips
- Optional Google Gemini API key for AI notes/legacy itinerary

### 1. Install backend dependencies

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

### 2. Configure environment variables

Copy the examples; never commit `.env` or `frontend/.env.local`:

```powershell
Copy-Item .env.example .env
Copy-Item frontend\.env.example frontend\.env.local
```

Backend (`.env`):

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Yes | Supabase PostgreSQL connection string (session pooler, port 5432, SSL). |
| `GEMINI_API_KEY` | No | Enables optional destination notes and legacy AI itinerary. |
| `GEMINI_MODEL` | No | Gemini model with `generateContent` support; default `gemini-3.5-flash-lite`. |
| `PORT` | No | API port, default `8000`. |
| `CORS_ORIGINS` | Recommended | `*` for local testing or comma-separated browser origins in production. |
| `FRONTEND_URL` | No | Enables `307` redirect from the API root, e.g. `http://127.0.0.1:3000`. |

Frontend (`frontend/.env.local`):

| Variable | Required | Purpose |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | Recommended | FastAPI origin, e.g. `http://127.0.0.1:8000` (defaults to this locally). |
| `NEXT_PUBLIC_SUPABASE_URL` | For auth/saving | Supabase project URL. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | For auth/saving | Supabase anon/publishable key (never the service-role key). A `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` alias is also supported. |

Without Supabase variables, guest planning, map discovery, comparison and export still work; account/save surfaces display a configuration notice.

Validate backend configuration:

```bash
python config.py
```

### 3. Apply database migrations and seed data

In the Supabase SQL Editor run these in order (or use `psql "$DATABASE_URL" -f <file>`):

1. `supabase/migrations/0001_initial_catalogue.sql`
2. `supabase/migrations/0002_content_and_public_trips.sql`
3. `supabase/migrations/0003_saved_trips.sql` — creates `public.saved_trips`, owner-only RLS policies, `updated_at` trigger and the `public.shared_trips` view exposing only public rows without `user_id`.

Migrations are additive/idempotent and are not tracked by a migration table; re-apply only the new file when upgrading.

Seed the India-first catalogue (idempotent and non-destructive):

```bash
python seed_db.py
```

Optional image maintenance:

```bash
pip install -r requirements-data.txt
python image_pipeline.py --refresh-cache
python image_pipeline.py --sync-db
```

### 4. Run the API and frontend

Terminal 1 — API at `http://127.0.0.1:8000`:

```powershell
.\.venv\Scripts\python.exe main.py
```

Terminal 2 — Next.js at `http://127.0.0.1:3000`:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:3000>. To configure Supabase Auth redirects, add `http://localhost:3000/auth/callback` (and the production equivalent) to Supabase **Authentication → URL Configuration → Redirect URLs**.

### 5. Run checks

Backend:

```bash
python -m pytest
```

Frontend:

```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```

Tests use fixtures and do not need a live database; live auth/share checks require the frontend Supabase environment variables.

## Planning API

`POST /plan-trip`

```json
{
  "source": "Hyderabad",
  "destinations": ["Chennai", "Rameshwaram", "Ooty"],
  "days": 6,
  "budget": 100000,
  "preference": "any",
  "travel_modes": [],
  "return_to_source": true
}
```

- `destinations`: 1–8 unique cities, not containing the source; `days` must be at least the destination count and at most 60.
- `travel_modes`: `FLIGHT`, `TRAIN`, `FERRY`, `BUS`, `ROAD`; empty allows all.
- `return_to_source` defaults to `true`; `preference` filters activities by tag.
- Responses include `budget`, `recommended_option_id`, `options[]` (cheapest, fastest, mode-only and mode-including alternatives) plus top-level `total_cost`, `travel_route` and `itinerary` for backward compatibility.
- Planners never return a plan above budget. Insufficient budgets return HTTP 422 with `code: "BUDGET_TOO_LOW"` and `minimum_budget`; the UI offers a one-click retry with that budget.

### Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness: `{"status":"ok"}`. |
| `GET /` | API metadata JSON, or `307` redirect to `FRONTEND_URL`. |
| `GET /locations` | Destination cards with primary image, coordinates, description and public-trip count. |
| `GET /location-info/{name}` | Description, source link, attributed images, public trips, `price_checked_at`, `pricing_note` and optional `ai_pitch`. Pass `?include_ai=false` for the fast stored-data-only response. |
| `GET /public-trips` | Published demo editorial trips with ordered stops and highlights. |
| `POST /plan-trip` | Validate and plan comparable transport-aware options. |
| `POST /generate-itinerary` | Legacy Gemini day-by-day raw HTML itinerary (hardening planned in Phase 4). |

Errors are returned with non-sensitive messages; provider exception details are logged server-side. All costs are **indicative INR estimates reviewed on 23 December 2026**, not live quotes.

## Saved trips and sharing model

- `public.saved_trips`: `user_id` references `auth.users`; RLS restricts select/insert/update/delete to the owner (`auth.uid() = user_id`).
- `public.shared_trips`: a security-definer view selecting only rows with `is_public = true` and omitting `user_id`. Anonymous visitors may read only from this view, not the table.
- A saved snapshot includes `{ request, plan, selectedOptionId, startDate }` so trips can be reopened with their selected route option.
- Own trips can toggle private/public, copy the `/shared/<token>` link, export JSON or delete. Shared pages are read-only and offer **Plan your own**.
- Guest save flow stores the pending snapshot in `sessionStorage` before redirecting to sign-in; after login the planner restores it and opens the save dialog.

## Data, attribution and limitations

- Map tiles are OpenStreetMap via Leaflet with on-map attribution.
- Destination photos come from Wikimedia Commons via its documented API; every image stores author, licence name/URL and source page URL, linked in the UI. Free-licence filtering rejects unknown/restricted media.
- Descriptions are curated summaries with stored source links.
- Demo public trips are editorial (`is_demo = true`); real saved trips are private until their owner publishes them.
- Budget allocation treats each allocated destination day as one night and does not subtract travel time from requested days.
- Static prices are illustrative estimates, not availability or booking quotes.
- AI output is not yet grounded/structured/sanitised and legacy itinerary HTML is injected directly; Phase 4 addresses grounding, structured components, rate limits and security headers.
- Phase 3 live Auth/RLS/share verification passed with real Supabase credentials. Magic-link email delivery should be re-checked on staging with custom SMTP or a real inbox, since the hosted default sender is rate-limited.

## Action plan

### Phase 0 — Reproducible baseline — Done

- [x] Preserve deployment preparation in Git; robust `.gitignore`; pinned/split Python requirements; `.python-version`.
- [x] Validated settings with clear errors and no secret logging; health checks/tests without a database.
- [x] Rewrite README with accurate status and tracker; update deployment notes.

### Phase 1 — Correct routing, budgets and API contract — Done

- [x] Extract routing/budget logic into testable `planner/` modules; validated request/response models.
- [x] Configurable round-trip return leg; mode preferences; exact Held-Karp ordering (max 8 destinations).
- [x] Recommended plan plus comparable alternatives; never exceed budget; report `minimum_budget`.
- [x] Proper 4xx errors without leaking internals; automated tests for routes, modes, budgets, duplicates, unknown cities and example journeys.

### Phase 2 — Supabase/PostgreSQL storage and trustworthy content — Done

- [x] Replace Neo4j with Supabase PostgreSQL; additive migrations with constraints, indexes and read-only catalogue RLS.
- [x] Idempotent non-destructive seeding; remove Neo4j/ChromaDB/local vector files.
- [x] India-first catalogue with intermediate/famous stops, hotels, activities and multi-modal corridors.
- [x] Explicit estimate labelling with currency/date; no booking-site scraping.
- [x] Wikimedia Commons photo pipeline with attribution/licence cache and free-licence filtering; demo public trips.
- [x] Live verification of Tamil Nadu circuit, Andaman flight/ferry comparison and content endpoints.

### Phase 3 — Frontend, map experience and authentication — Done

- [x] Migrate to Next.js + TypeScript + Tailwind CSS + Framer Motion, retaining Leaflet through React Leaflet.
- [x] Build `/`, `/login`, `/plan`, `/trips`, `/trips/[id]`, `/shared/[token]` and `/auth/callback`.
- [x] Animated landing/login with distinctive typography/route visuals, reduced-motion support and mobile layouts.
- [x] Light/dark/system themes with persisted preference and accessible contrast.
- [x] Pre-populated clustered/searchable map with clickable destination cards, prefilled Plan-from-here action and urgent city search.
- [x] Destination side panel with photo carousel, description, attribution, public trips and Add stop/Plan actions.
- [x] Planner inputs: autocomplete, geolocation with manual/nearest-hub fallback, chips, dates/duration/budget, transport controls, return toggle and show-all-options.
- [x] Route alternatives, mode-coloured map lines, budget breakdown, day allocation, save/share/export and minimum-budget retry.
- [x] Supabase Auth integration, owner-only RLS migration, guest planning with sign-in only on save and pending-save resume flow.
- [x] Frontend typecheck/lint/build plus browser smoke coverage on desktop/mobile and unconfigured auth states.
- [x] Live verification with Supabase frontend credentials: password sign-in, guest save resume, owner-only RLS, saved-trip reopen/edit/delete, public share/revocation and signed-out redirects. Magic-link request/error UI and callback recovery verified; emailed-link click-through remains a deployment check due default email rate limits.

**Exit criteria:** met — discover a place on the map, sign in, plan within budget, compare transport modes, save the trip, share it and reopen it. Add an emailed magic-link click-through check on staging or with SMTP configured.

### Phase 4 — Grounded AI and security

- [ ] Generate itineraries from validated trip data and retrieved descriptions, with sources available to the user.
- [ ] Use structured output rendered as components; never inject model HTML or unsanitised database text.
- [ ] Add fallbacks, timeouts, quotas, caching and per-user/IP rate limits.
- [ ] Add auth checks, security headers, URL-safe slugs and safe error handling.
- [ ] Keep Gemini calls server-side with a supported configurable model.

**Exit criteria:** the planner remains useful without Gemini, and AI output cannot introduce markup, prices or destinations inconsistent with the calculated plan.

### Phase 5 — Quality, deployment and operations

- [ ] Add PostgreSQL integration tests, frontend component tests and Playwright journeys.
- [ ] Add GitHub Actions checks for linting, tests and builds.
- [ ] Configure staging/production environments with separated secrets, migrations, backups and PostgreSQL indexes/policies.
- [ ] Deploy frontend and backend separately with CORS restricted to real domains.
- [ ] Add structured logs, health/readiness checks and basic uptime monitoring.
- [ ] Run a post-deployment smoke test covering signup, planning, saving and AI failure fallback.
- [ ] Update README/DEPLOY with runtime URLs, screenshots, free-tier limitations and operational notes.

**Exit criteria:** a push to the main branch deploys after checks pass, and the public URL completes the main journeys.

## Original brief

The initial product idea and notes are preserved in [info.txt](info.txt).
