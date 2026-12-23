# Smart Trip Planner

An AI-assisted planner for multi-city trips. The current prototype explores destinations on a map, finds a route through a graph of transport options, compares route alternatives, allocates a trip budget to hotels and activities, shows attributed destination photos and demo traveller itineraries, and can ask Google Gemini for grounded travel notes and a day-by-day itinerary.

> **Project status:** working prototype, **Phases 0–2 complete; Phase 3 next**, not yet publicly deployed. The HTML frontend now shows real attributed destination photos, stored descriptions, demo public trips and estimate labels. It still exposes only the recommended plan; transport preferences, return-leg controls and the full alternatives list are implemented in the API and ready for the Phase 3 frontend.

_Last updated: 23 December 2026._

## Current status

| Area | Status | What exists today |
|---|---|---|
| Backend API | Phase 2 complete | FastAPI serves the UI, `/plan-trip`, `/locations`, `/location-info/{name}`, `/public-trips`, `/generate-itinerary` and `/health`. |
| Route planning | Phase 1 complete | Dijkstra graph search, Held-Karp destination ordering (up to 8 destinations), configurable return leg, mode filters and route alternatives. |
| Budget allocation | Phase 1 complete | Nights = days, exact day allocation, cheapest valid hotel/food, preference-filtered activities, 5% contingency and a strict budget cap. |
| Storage | Phase 2 complete | Supabase PostgreSQL stores locations, routes, hotels, activities, attributed images and public/demo trips. Additive SQL migrations, idempotent seed and read-only RLS policies. No local database installation required. |
| Catalogue data | Phase 2 complete | India-first catalogue: 20 destinations, 101 symmetric route pairs (202 directed route rows) across air/rail/ferry/bus/road, 40 hotel tiers, 80 activities, 40 attributed Wikimedia Commons photos and 6 demo public trips. |
| Frontend | Working prototype | Single-page HTML/CSS/JS with Leaflet map, planner form, route display, recommended plan card, price-estimate note and a destination panel with photos, attribution, source, AI note and public trips. |
| AI content | Working prototype | Gemini generates a short destination note and a day-by-day itinerary using a configurable, currently supported model (`GEMINI_MODEL`). Stored descriptions remain available without Gemini. |
| Authentication | Not started | No login, users, saved trips or real user-contributed trips. |
| Themes and responsive UI | Not started | Dark-only desktop-oriented interface; light/dark themes, animated login and mobile layouts are planned for Phase 3. |
| Deployment preparation | Prepared, not deployed | Single-service serving, `/health`, relative API URLs, `Procfile`, pinned dependencies and environment validation. |

### Work completed

- **Phase 2 content and API:** `/locations` returns destination cards with a primary photo and public-trip count; `/location-info/{name}` returns stored descriptions, source links, a list of attributed images, relevant public trips, currency, price-review date and the estimate disclaimer; `/public-trips` lists published trips with ordered stops and highlights.
- **Trustworthy images:** `image_pipeline.py` fetches image metadata through the documented Wikimedia Commons API, filters to free licences, caches metadata in `supabase/seed/location_images.json`, and stores author, licence, licence URL and source page for every photo. Placeholder `picsum.photos` images were removed.
- **Estimate labelling:** costs are explicitly illustrative INR estimates reviewed on `PRICE_ESTIMATE_DATE` (23 December 2026). API responses expose `price_checked_at` and `pricing_note`; the UI renders the note. No booking site is scraped.
- **Demo public trips:** six editorially written itineraries are seeded with `is_demo = true` and `is_published = true`. Schema defaults keep real trips unpublished until their owner publishes them.
- **Live verification (23 December 2026):** migration `0002` was applied to the Supabase project and `python seed_db.py` completed (`20 locations, 202 routes, 40 hotels, 80 activities, 40 images, 6 demo trips, 21 stops`). Live checks confirmed `/locations`, `/public-trips` and `/location-info/Rameshwaram` returned 200, and `/plan-trip` returned a credible Tamil Nadu circuit (via Madurai and Coimbatore, returning to Hyderabad) plus a Port Blair comparison where cheapest uses flight + ferry and fastest is all-flight. Gemini location notes and `/generate-itinerary` also returned 200 with the configured model. The non-destructive seed preserved three legacy hotel rows and four legacy activity rows from the earlier four-city seed, so the live database contains 43 hotels and 84 activities overall.
- **Phase 1 planning engine:** routing and budgeting extracted into the `planner/` package; validated API schemas; round trips; mode preferences; cheapest/fastest/mode alternatives; exact destination ordering; strict day/night and budget allocation; explicit domain errors; automated tests.
- **Storage migration:** Neo4j, ChromaDB and local vector files were removed. Supabase PostgreSQL is the single store, accessed with `psycopg` (`prepare_threshold=None` for pooler compatibility). Migration `0001` creates the planning catalogue tables; `0002` adds images and public trips.
- **Phase 0 baseline:** pinned/split dependencies, Python version file, safer `.gitignore`, validated settings in `config.py`, initial smoke tests and deployment notes.

### Known limitations

- The current frontend does not yet expose mode preferences, the return-leg toggle or the alternatives returned by the API. Phase 3 covers this UI.
- The map has no clickable locations until after a trip is planned, and there is no search, clustering or pre-planned **Plan Trip** action from a destination card. Phase 3 covers the interactive map experience.
- There are no user accounts, saved trips, real user-contributed trips, light/dark themes or animated login yet. Public trips are labelled demo editorial examples.
- The budget model treats each allocated destination day as one night and does not subtract travel time from requested days.
- Static costs are indicative estimates, not live availability or quotes.
- AI itinerary output is inserted as raw HTML, lacks citations and is not authenticated or rate-limited. Destination AI notes are optional and swallow provider errors server-side. Phase 4 covers grounding and security hardening.
- Automated tests use in-memory fixtures and do not require a live database; the live checks above were run separately against the Supabase project.

The action plan below tracks all remaining work.

## Architecture

### Current

```text
Browser (index.html, Leaflet, CDN assets)
        |
        v
FastAPI (main.py + config.py)
        |
        v
planner service
   |  routing.py + budgeting.py
   |  schemas.py + domain.py + content.py
   v
PostgresPlanningRepository  --->  Supabase PostgreSQL
                                  (locations, transport_routes,
                                   hotels, activities, location_images,
                                   public_trips, public_trip_stops)

Seed/content scripts (seed_data.py, seed_db.py, image_pipeline.py)
        |
        v
Supabase PostgreSQL + cached image metadata in supabase/seed/

Google Gemini API (optional destination note, AI itinerary)
```

### Target

```text
Next.js frontend (Vercel)
        |
        v
FastAPI backend (Render or Railway)
   |                         |
   v                         v
Supabase PostgreSQL     Google Gemini API
+ Auth + Storage        (structured, grounded
(catalogue, users,       itineraries only)
 trips, images)
```

Supabase is the single data platform: PostgreSQL stores the catalogue, user accounts and saved/shared trips; Auth handles sessions; Storage holds licensed destination images. Routing remains in Python, where it is fast for this data size and easy to test.

## Project structure

```text
.
├── main.py                      # FastAPI app and endpoint wiring
├── config.py                    # Environment loading and validation
├── index.html                   # Current Leaflet frontend
├── planner/
│   ├── content.py               # Shared price-review date and estimate note
│   ├── schemas.py               # Pydantic requests, responses, transport modes
│   ├── domain.py                # Internal domain models
│   ├── errors.py                # Domain errors and API error payloads
│   ├── routing.py               # Dijkstra paths + Held-Karp order optimization
│   ├── budgeting.py             # Days, hotels, food, activities, contingency
│   ├── repository.py            # PostgreSQL snapshot/content queries and builders
│   └── service.py               # Planning use case and alternative assembly
├── supabase/
│   ├── migrations/
│   │   ├── 0001_initial_catalogue.sql
│   │   └── 0002_content_and_public_trips.sql
│   └── seed/location_images.json # Cached attributed Wikimedia Commons metadata
├── seed_data.py                 # Validated 20-city catalogue and demo trips
├── seed_db.py                   # Idempotent, non-destructive PostgreSQL seeder
├── image_pipeline.py            # Wikimedia Commons metadata fetch/cache/DB sync
├── requirements.txt             # Runtime dependencies
├── requirements-dev.txt         # Runtime + test tooling
├── requirements-data.txt        # Optional image-pipeline refresh dependency
├── tests/                       # Routing, budgeting, API, repository, seed and config tests
├── DEPLOY.md                    # Deployment notes
└── info.txt                     # Original project brief
```

## Local development

### Prerequisites

- Python **3.13** (verified version; see `.python-version`)
- A Supabase project (free tier is sufficient) — **no local PostgreSQL, Neo4j or ChromaDB installation is required**
- Optional: a Google Gemini API key for AI notes and itineraries

You can also use any other PostgreSQL connection URL; the migrations use standard PostgreSQL with Row Level Security policies suited to Supabase.

### 1. Create a virtual environment and install

Windows (PowerShell):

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

Install the optional image-cache dependency only if you plan to refresh Wikimedia metadata with `image_pipeline.py --refresh-cache`:

```bash
pip install -r requirements-data.txt
```

### 2. Configure the environment

Copy `.env.example` to `.env` and fill in the values. Never commit `.env`.

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL/Supabase connection string. Copy **Connect → Session pooler** from Supabase (port 5432) with SSL enabled. |
| `GEMINI_API_KEY` | No | Enables Gemini-generated destination notes and AI itineraries. Without it, stored descriptions and fallbacks are shown. |
| `GEMINI_MODEL` | No | Gemini model that supports `generateContent` for your account. Default: `gemini-3.5-flash-lite`. `config.py` validates the model ID. |
| `PORT` | No | Server port, default `8000`. |
| `CORS_ORIGINS` | No | `*` for local development or comma-separated production origins. |

Validate the configuration before starting the server:

```bash
python config.py
```

### 3. Create the database schema

In Supabase, open **SQL Editor** and run the migrations **in order**:

1. `supabase/migrations/0001_initial_catalogue.sql`
2. `supabase/migrations/0002_content_and_public_trips.sql`

Each migration is safe to re-run (`if not exists` / `drop policy if exists`). Or, with `psql`:

```bash
psql "$DATABASE_URL" -f supabase/migrations/0001_initial_catalogue.sql
psql "$DATABASE_URL" -f supabase/migrations/0002_content_and_public_trips.sql
```

### 4. Seed the catalogue

```bash
python seed_db.py
```

`seed_db.py` is **idempotent and non-destructive**: it upserts the curated locations, routes, hotels, activities, attributed images and demo trips without deleting existing rows. It validates the catalogue and image cache first. Image seeding keeps exactly one primary photo per destination. Demo-trip seeding refreshes only its own stops. On a fresh database the summary reports `20 locations, 202 routes, 40 hotels, 80 activities, 40 images, 6 demo trips (21 stops)`.

Optional image maintenance:

```bash
pip install -r requirements-data.txt
python image_pipeline.py --refresh-cache   # re-fetch Wikimedia Commons metadata
python image_pipeline.py --sync-db         # upsert cached metadata into PostgreSQL
```

### 5. Run the app

```bash
python main.py
```

Open <http://127.0.0.1:8000>. Do not open `index.html` directly from disk: the frontend uses relative API URLs that need the FastAPI server. Click a route marker on the map to open the destination panel with its attributed photos, description, AI note (when configured) and demo traveller trips.

### 6. Run checks

```bash
python -m pytest
```

The **83-test** suite covers Dijkstra routing, mode constraints, round trips, destination optimization, budgeting, activity selection, the planning API, content endpoints, repository row mapping and builders, the India-first seed catalogue, image-licence filtering, configuration validation and safe error handling. Tests use fixtures and do not require a live database or Gemini key.

## Planning API and algorithms

### Request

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

- `source` and `destinations` are trimmed and resolved case-insensitively; unknown cities return 404.
- `destinations` must contain 1–8 unique cities, must not include the source, and `days` must be between the number of destinations and 60.
- `travel_modes` accepts `FLIGHT`, `TRAIN`, `FERRY`, `BUS`, or `ROAD`. An empty list allows every mode; one or more values restrict the search.
- `return_to_source` defaults to `true`, adding the final leg back to the source.
- `preference` filters activities by tag; `any` allows all activities.

### Routing

1. The PostgreSQL repository loads a snapshot of locations, routes, hotels and activities.
2. Dijkstra runs over `(city, used-required-mode)` states. Paths may use intermediate cities, are not limited to three hops, and block unvisited requested stops from being used as shortcuts.
3. Held-Karp dynamic programming chooses the optimal visit order in `O(N² × 2^N)` time for up to 8 destinations. It supports minimizing cost or time.
4. Candidate alternatives are generated and deduplicated:
   - **Cheapest** — lowest total travel cost using any allowed mode.
   - **Fastest** — lowest total travel time using any allowed mode.
   - **Mode only** — e.g. *Flight only* or *Ferry only*.
   - **Includes mode** — e.g. *Includes ferry*, allowing other modes for the remaining legs.
5. A **recommended** option is selected as the lowest-cost feasible plan. Every option includes its route, modes, timing and budget breakdown.

With the seeded catalogue, Hyderabad → Chennai → Rameshwaram → Ooty includes Madurai and Coimbatore as named intermediate stops on its own, and the Port Blair comparison exposes both a flight-only itinerary and a cheaper flight-plus-ferry itinerary.

### Budget allocation

- Every destination receives at least one day; remaining days are assigned to the destination with the cheapest daily hotel + food cost, so the total days always equals the request and every day is counted once.
- `nights` equals the allocated `days` at each stop; the cheapest valid accommodation is chosen.
- Food cost is the destination's daily food estimate × allocated days.
- Activities matching the preference are chosen cheapest-first within remaining budget and an 8-hour-per-day per-city capacity.
- A 5% contingency is added and rounded up to the next rupee.
- The total includes transport + accommodation + food + activities + contingency and is **never allowed to exceed the requested budget**. If no feasible plan exists, the API returns 422 with `code: "BUDGET_TOO_LOW"` and the `minimum_budget` required to cover transport, lodging, food and contingency (before optional activities).

### Content endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness check: `{"status":"ok"}`. |
| `GET /locations` | Catalogue cards with slug, state, coordinates, stored description, primary image with attribution fields, and `public_trip_count`. |
| `GET /location-info/{name}` | Stored description, source URL, all destination images, `image_url` (primary thumbnail), relevant public trips, `price_checked_at`, `currency`, `pricing_note` and optional `ai_pitch`. |
| `GET /public-trips` | Published trips with title, author label, summary, days, indicative budget, modes and ordered stops/highlights. |

Each image object includes `url`, `thumb_url`, `alt_text`, `caption`, `author`, `license_name`, `license_url`, `source_page_url`, `attribution`, `is_primary` and `sort_order`. Public trips include `is_demo` so clients can distinguish editorial examples from real user trips. `/location-info` falls back to stored text when Gemini is unavailable and never returns provider exception details.

### Planning response and errors

The response keeps the original top-level `total_cost`, `travel_route` and `itinerary` fields for the existing frontend, now pointing at the recommended option. It adds `budget`, `recommended_option_id` and `options[]`, where each option has the same route/itinerary structure plus its label and modes.

| Status | Code | Meaning |
|---|---|---|
| 422 | FastAPI validation | Invalid request shape, duplicates, bad days/budget or too many destinations. |
| 404 | `CITY_NOT_FOUND` | One or more requested cities (or an unknown location-info name) are not in the catalogue. |
| 404 | `NO_ROUTE` | No route connects the stops with the allowed modes. |
| 422 | `DATA_INCOMPLETE` | A required city is missing coordinates, food cost or accommodation data. |
| 422 | `BUDGET_TOO_LOW` | The budget is below `minimum_budget`; no over-budget plan is returned. |
| 503 | Configuration error | `DATABASE_URL` or another setting is missing or invalid. |
| 500 | — | Unexpected failure; details are logged server-side, not returned to the client. |

### Legacy AI itinerary endpoint

`POST /generate-itinerary` accepts a calculated plan and asks Gemini for raw HTML day-by-day content using the configured `GEMINI_MODEL`. The existing frontend inserts that HTML directly; structured output, sanitisation and grounding are planned for Phase 4. Provider errors return a generic message and are logged server-side.

All prices are **indicative INR estimates reviewed on 23 December 2026**, not live quotes or booking availability.

## Deployment

See [DEPLOY.md](DEPLOY.md) for the current single-service Render/Railway setup. Deployment is prepared but has not yet been completed or verified on a hosting provider.

The target deployment uses Vercel for the Next.js frontend, Render or Railway for FastAPI, and Supabase for PostgreSQL, Auth, Storage and backups. No Neo4j, ChromaDB or local database service is needed.

## Data, attribution and privacy

- Map tiles are provided by OpenStreetMap via Leaflet; attribution is shown on the map.
- Destination photos are fetched from **Wikimedia Commons** through its documented API. Each stored image has author, licence name, licence URL and source page URL; the UI links to the licence and source. The cache allows review without hitting Commons on every seed. Free-licence filtering rejects unknown or restricted content.
- Descriptions are curated summaries with a Wikimedia/Wikipedia reference link stored in `source_url`.
- Costs are static indicative estimates with a review date; booking sites are not scraped and no price is presented as live.
- `public_trips` are all editorial demo itineraries (`is_demo = true`). The schema defaults `is_published = false` and RLS exposes only published trips, so future real trips must be explicitly published by their owner.
- Catalogue and content tables have public read-only RLS policies; writes go through the owner connection used by seed scripts and the backend. There are no user accounts or personal trips yet.
- AI-generated text can be inaccurate. Calculated routes and costs remain authoritative over model output, and destination notes are instructed to use only stored facts.

## Action plan

This section is the project tracker. Each phase is updated as work is completed.

### Phase 0 — Reproducible baseline ✅ Done

- [x] Preserve the existing deployment preparation in Git.
- [x] Add robust `.gitignore` coverage for secrets, virtual environments, caches and build output.
- [x] Pin dependencies and split runtime, development/test and data-pipeline requirements.
- [x] Record the verified Python version in `.python-version`.
- [x] Validate required environment variables and optional settings with clear errors and no secret logging.
- [x] Ensure health checks and tests work without connecting to the database.
- [x] Add smoke/configuration tests runnable with `python -m pytest`.
- [x] Rewrite the README with accurate current-state documentation and this action plan; update deployment notes.

### Phase 1 — Correct routing, budgets and API contract ✅ Done

- [x] Extract routing and budget logic from FastAPI/database code so it can be tested with fixtures.
- [x] Define validated request/response models: unique destinations, source not duplicated, destination limit, valid days and budget.
- [x] Add a configurable return-to-source leg, enabled by default, and build city cards in optimized visit order.
- [x] Accept travel preferences: any suitable mode, one specific mode, or multiple allowed modes.
- [x] Return a recommended plan plus comparable alternatives (cheapest, fastest, flight-only, ferry-enabled, etc.).
- [x] Replace unrestricted permutation generation with bounded exact Held-Karp optimization (maximum 8 destinations).
- [x] Count accommodation by nights, allocate every day exactly once, and include transport, hotels, food, activities and contingency in the budget.
- [x] Never return a plan above budget; report the minimum required budget when infeasible. Missing hotel/price data is explicit, not free.
- [x] Return proper 4xx responses without leaking internal error details.
- [x] Add automated tests for round trips, mode choices, budget failures, day allocation, duplicates, unknown cities and the Hyderabad → Chennai → Rameshwaram → Ooty → Hyderabad example.
- [x] Keep the existing frontend payload compatible while exposing the new alternatives in the API.

### Phase 2 — Supabase/PostgreSQL storage and trustworthy content ✅ Done

- [x] Replace Neo4j storage with Supabase PostgreSQL tables for locations, transport routes, hotels and activities.
- [x] Add SQL migration with uniqueness constraints, indexes, source/price-date fields and public read-only RLS policies.
- [x] Make seeding and enrichment idempotent and non-destructive; remove destructive reset behaviour.
- [x] Remove Neo4j, ChromaDB, local vector database files and the unused RAG seed script.
- [x] Build the India-first catalogue: Rameshwaram, the rest of the Tamil Nadu circuit, Andaman options, attractions/famous places, more accommodation tiers, activities and realistic multi-modal corridors.
- [x] Explicitly label costs as estimates with currency and date. Do not scrape booking sites or present static prices as live.
- [x] Fetch licensed images through documented APIs such as Wikimedia Commons; cache results and store attribution/licence data.
- [x] Replace random placeholder images with real, attributed destination photos.
- [x] Add public/demo previous-user trips; make real trips visible only with user consent.
- [x] Verify the Tamil Nadu circuit and Andaman flight/ferry comparison produce credible options with the seeded catalogue.

**Exit criteria met:** every seeded location has validated coordinates, description, at least two attributed Wikimedia images (one primary) and sufficient planning data; the example journeys and content endpoints work against the seeded Supabase database and automated tests.

### Phase 3 — Frontend, map experience and authentication

- [ ] Migrate to Next.js + TypeScript + Tailwind CSS + Framer Motion, retaining Leaflet through React Leaflet.
- [ ] Build `/` landing/login, `/plan` and saved-trip pages.
- [ ] Create an animated login/landing experience with distinctive typography and route-line visuals, reduced-motion support and a usable mobile layout.
- [ ] Add light, dark and system themes with persisted preference and accessible contrast.
- [ ] Populate the map before planning with clustered, searchable locations and clickable destination cards that offer a prefilled **Plan Trip** action.
- [ ] Add a side panel with photo carousel, description, attribution, public trips through that place and a prefilled **Plan Trip** action.
- [ ] Build planner inputs: autocomplete, browser geolocation with manual fallback, multi-destination chips, dates/duration, budget range, transport controls, return-leg toggle and “show all options”.
- [ ] Display route alternatives, map lines by transport mode, budget breakdown, day allocation and save/share/export actions.
- [ ] Integrate Supabase Auth with protected persistence, row-level security and guest planning that prompts sign-in only when saving.

**Exit criteria:** a new user can discover a place on the map, sign in, plan within budget, compare transport modes, save the trip and reopen it on desktop and mobile.

### Phase 4 — Grounded AI and security

- [ ] Generate itineraries from validated trip data and retrieved descriptions, with sources available to the user.
- [ ] Use structured output and render it as components; never inject model HTML or unsanitized database text.
- [ ] Add fallback templates when AI is unavailable, plus timeouts, quotas, caching and per-user/IP rate limits.
- [ ] Add authentication checks, security headers, URL-safe slugs and safe error handling.
- [ ] Keep Gemini calls server-side with a configurable, currently supported model (configuration introduced in Phase 2; grounding and hardening remain).

**Exit criteria:** the planner remains useful without Gemini, and AI output cannot introduce markup, prices or destinations inconsistent with the calculated plan.

### Phase 5 — Quality, deployment and operations

- [ ] Add PostgreSQL integration tests, frontend component tests and Playwright journeys.
- [ ] Add GitHub Actions checks for linting, tests and builds.
- [ ] Configure staging and production environments with separated secrets, migrations, backups and PostgreSQL indexes/policies.
- [ ] Deploy the frontend and backend separately with CORS restricted to real domains.
- [ ] Add structured logs, health/readiness checks and basic uptime monitoring.
- [ ] Run a post-deployment smoke test covering signup, planning, saving and AI failure fallback.
- [ ] Update README/DEPLOY with runtime URLs, screenshots, free-tier limitations and operational notes.

**Exit criteria:** a push to the main branch deploys after checks pass, and the public URL completes the main journeys.

## Original brief

The initial product idea and notes are preserved in [info.txt](info.txt).
