# Smart Trip Planner

An AI-assisted planner for multi-city trips. The current prototype explores destinations on a map, finds a route through a graph of transport options, compares route alternatives, allocates a trip budget to hotels and activities, and asks Google Gemini to write descriptive content.

> **Project status:** working prototype, Phases 0–1 complete, **Phase 2 in progress** (Supabase/PostgreSQL storage migration complete; content expansion next), **not yet publicly deployed**. The current HTML frontend still exposes only the recommended plan; transport preferences and alternative comparison are implemented in the API and ready for the Phase 3 frontend.

_Last updated: 23 December 2026._

## Current status

| Area | Status | What exists today |
|---|---|---|
| Backend API | Phase 1 complete | FastAPI serves the UI and validated planning, location-information and AI-itinerary endpoints. |
| Route planning | Phase 1 complete | Dijkstra graph search, Held-Karp destination ordering (up to 8 destinations), configurable return leg, mode filters and route alternatives. |
| Budget allocation | Phase 1 complete | Nights = days, exact day allocation, cheapest hotel/food, preference-filtered activities, 5% contingency and a strict budget cap. |
| Storage | Phase 2 in progress | Supabase PostgreSQL catalogue schema, migration, idempotent seed and repository. Live-verified against Supabase; no local database installation required. |
| Frontend | Working prototype | Single-page HTML/CSS/JS with Leaflet map, planner form, route display and result cards for the recommended option only. |
| AI content | Working prototype | Gemini generates a short place pitch and a day-by-day itinerary. |
| Data | Small demo set | SQL migration and idempotent seed for 4 cities; an optional enrichment script can add 11 more. |
| Authentication | Not started | No login, users, saved trips or shared previous trips. |
| Themes and responsive UI | Not started | Dark-only desktop-oriented layout. |
| Deployment preparation | Prepared, not deployed | Single-service serving, `/health`, relative API URLs, `Procfile`, pinned dependencies and environment validation. |

### Work completed

- **Planning backend:** FastAPI routes backed by a PostgreSQL repository; `/plan-trip` computes optimized routes, alternatives and budget breakdowns, `/location-info/{name}` returns a description, and `/generate-itinerary` returns AI-written HTML.
- **Map UI:** Leaflet/OpenStreetMap interface with a planner form, route lines/markers and information panel.
- **Storage migration:** Supabase PostgreSQL schema for locations, transport routes, hotels and activities; SQL migration with constraints, indexes and read-only RLS policies; idempotent non-destructive seed; PostgreSQL graph-snapshot repository; optional enrichment pipeline updated to PostgreSQL. Live-verified on Supabase on 23 December 2026: migration succeeded, the 4-city seed completed (10 routes, 8 hotels, 9 activities), and `/plan-trip` plus `/location-info/Chennai` returned 200.
- **Removed:** Neo4j dependency, driver and Cypher scripts; ChromaDB, local vector database files and unused `seed_rag.py`.
- **Deployment preparation:** `index.html` is served at `/`, API calls use relative URLs, CORS and `PORT` are environment-driven, and `/health` is available.
- **Phase 0 baseline:** pinned/split dependencies, Python version file, safer `.gitignore`, validated environment settings in `config.py`, initial smoke/configuration tests, accurate README and deployment notes.
- **Phase 1 planning engine:** routing and budgeting extracted into the `planner/` package; validated API schemas; round trips; mode preferences; cheapest/fastest/mode alternatives; exact destination ordering; strict day/night and budget allocation; explicit domain errors; broad automated tests.

### Known limitations

- The current frontend does not yet expose mode preferences, the return-leg toggle or the alternatives returned by the API. Phase 3 covers this UI.
- The seed still contains only 4 cities, so the Rameshwaram example is verified with test fixtures rather than the seeded catalogue. Static costs are illustrative estimates, not live prices.
- The budget model treats each allocated destination day as one night and does not subtract travel time from the requested days.
- The map has no clickable locations until after a trip is planned. There are no real place photos, saved trips or previous-user trips.
- AI output is inserted as raw HTML, and AI endpoints are not authenticated or rate-limited.
- A Supabase/PostgreSQL project is required for the catalogue data; the unit tests use in-memory fixtures and do not require one. The live Supabase check covered the migration, 4-city seed, `/plan-trip` and `/location-info`; the automated suite still runs against fixtures.

The action plan below covers all remaining gaps.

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
   |  routing.py
   |  budgeting.py
   |  schemas.py
   v
PostgresPlanningRepository  --->  Supabase PostgreSQL
                                  (locations, transport_routes,
                                   hotels, activities)

Google Gemini API (place pitch, AI itinerary)
```

Data scripts (`supabase/migrations`, `seed_db.py`, optional `data_pipeline.py`) write the catalogue into the same Supabase PostgreSQL database.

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
│   ├── schemas.py               # Pydantic requests, responses, transport modes
│   ├── domain.py                # Internal domain models
│   ├── errors.py                # Domain errors and API error payloads
│   ├── routing.py               # Dijkstra paths + Held-Karp order optimization
│   ├── budgeting.py             # Days, hotels, food, activities, contingency
│   ├── repository.py            # PostgreSQL graph snapshot loader
│   └── service.py               # Planning use case and alternative assembly
├── supabase/
│   └── migrations/
│       └── 0001_initial_catalogue.sql
├── seed_db.py                   # Idempotent PostgreSQL demo seed (4 cities)
├── data_pipeline.py             # Optional enrichment script (adds 11 cities)
├── requirements.txt             # Runtime dependencies
├── requirements-dev.txt         # Runtime + test tooling
├── requirements-data.txt        # Runtime + data-pipeline dependencies
├── tests/                       # Routing, budgeting, API, repository and config tests
├── DEPLOY.md                    # Deployment notes
└── info.txt                     # Original project brief
```

## Local development

### Prerequisites

- Python **3.13** (verified version; see `.python-version`)
- A Supabase project (free tier is sufficient) — **no local PostgreSQL or Neo4j installation is required**
- Optional: a Google Gemini API key for AI descriptions and itineraries

You can also use any other PostgreSQL connection URL; the migration uses standard PostgreSQL with Row Level Security policies suited to Supabase.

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

Install the data dependencies only if you plan to run `data_pipeline.py`:

```bash
pip install -r requirements-data.txt
```

### 2. Configure the environment

Copy `.env.example` to `.env` and fill in the values. Never commit `.env`.

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL/Supabase connection string. Copy **Connect → Session pooler** from Supabase (port 5432) with SSL enabled. |
| `GEMINI_API_KEY` | No | Enables Gemini-generated place pitches and AI itineraries. Without it, fallbacks are shown. |
| `PORT` | No | Server port, default `8000`. |
| `CORS_ORIGINS` | No | `*` for local development or comma-separated production origins. |

Validate the configuration before starting the server:

```bash
python config.py
```

### 3. Create the database schema

In Supabase, open **SQL Editor**, create a new query, paste the contents of `supabase/migrations/0001_initial_catalogue.sql`, and run it.

Alternatively, if you have `psql` installed:

```bash
psql "$DATABASE_URL" -f supabase/migrations/0001_initial_catalogue.sql
```

The migration creates the catalogue tables, constraints, indexes and public read-only RLS policies. It is safe to re-run.

### 4. Seed a database

```bash
python seed_db.py
```

`seed_db.py` is **idempotent and non-destructive**: it upserts the four demo cities, routes, hotels and activities without deleting existing rows. Running it again updates those records in place.

Optional enrichment (needs internet access and `requirements-data.txt`; appends 11 more cities with Wikipedia descriptions, geocoded coordinates and generated hotels/activities/routes):

```bash
python data_pipeline.py
```

### 5. Run the app

```bash
python main.py
```

Open <http://127.0.0.1:8000>. Do not open `index.html` directly from disk: the frontend uses relative API URLs that need the FastAPI server.

### 6. Run checks

```bash
python -m pytest
```

The 56-test suite covers Dijkstra routing, mode constraints, round trips, destination optimization, budgeting, activity selection, the planning API, PostgreSQL row mapping, configuration validation and error handling. Tests use fixtures and do not require a live database.

## Planning API and algorithms

### Request

`POST /plan-trip`

```json
{
  "source": "Hyderabad",
  "destinations": ["Chennai", "Rameshwaram", "Ooty"],
  "days": 6,
  "budget": 30000,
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

### Budget allocation

- Every destination receives at least one day; remaining days are assigned to the destination with the cheapest daily hotel + food cost, so the total days always equals the request and every day is counted once.
- `nights` equals the allocated `days` at each stop; the cheapest valid accommodation is chosen.
- Food cost is the destination's daily food estimate × allocated days.
- Activities matching the preference are chosen cheapest-first within remaining budget and an 8-hour-per-day per-city capacity.
- A 5% contingency is added and rounded up to the next rupee.
- The total includes transport + accommodation + food + activities + contingency and is **never allowed to exceed the requested budget**. If no feasible plan exists, the API returns 422 with `code: "BUDGET_TOO_LOW"` and the `minimum_budget` required to cover transport, lodging, food and contingency (before optional activities).

### Response and errors

The response keeps the original top-level `total_cost`, `travel_route` and `itinerary` fields for the existing frontend, now pointing at the recommended option. It adds `budget`, `recommended_option_id` and `options[]`, where each option has the same route/itinerary structure plus its label and modes.

| Status | Code | Meaning |
|---|---|---|
| 422 | FastAPI validation | Invalid request shape, duplicates, bad days/budget or too many destinations. |
| 404 | `CITY_NOT_FOUND` | One or more requested cities are not in the catalogue. |
| 404 | `NO_ROUTE` | No route connects the stops with the allowed modes. |
| 422 | `DATA_INCOMPLETE` | A required city is missing coordinates, food cost or accommodation data. |
| 422 | `BUDGET_TOO_LOW` | The budget is below `minimum_budget`; no over-budget plan is returned. |
| 503 | Configuration error | `DATABASE_URL` or another setting is missing or invalid. |
| 500 | — | Unexpected failure; details are logged server-side, not returned to the client. |

### Legacy AI and location endpoints

- **Location information:** the description is read from the PostgreSQL `locations` table and sent to Gemini for a short travel pitch.
- **AI itinerary:** the calculated plan is sent to Gemini, which returns HTML that the frontend inserts into the page. Rendering and security hardening are planned for Phase 4.

All costs are illustrative estimates, not live prices.

## Deployment

See [DEPLOY.md](DEPLOY.md) for the current single-service Render/Railway setup. Deployment is prepared but has not yet been completed or verified.

The target deployment uses Vercel for the Next.js frontend, Render or Railway for FastAPI, and Supabase for PostgreSQL, Auth, Storage and backups. No Neo4j, ChromaDB or local database service is needed.

## Data, attribution and privacy

- Map tiles are provided by OpenStreetMap via Leaflet; attribution is shown on the map.
- Placeholder location images currently come from `picsum.photos` and are not real photos of the destination.
- The optional pipeline reads Wikipedia content and uses Nominatim geocoding. Production ingestion will use documented APIs, caching, rate limits and licence/attribution metadata.
- Catalogue tables have read-only RLS policies for anonymous/authenticated clients; writes go through the owner connection used by scripts and the backend.
- The demo has no user accounts or personal trip data. Future shared trips must be explicitly made public by their owner.
- AI-generated text can be inaccurate. Calculated routes and costs must remain authoritative over model output.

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

### Phase 2 — Supabase/PostgreSQL storage and trustworthy content 🚧 In progress

- [x] Replace Neo4j storage with Supabase PostgreSQL tables for locations, transport routes, hotels and activities.
- [x] Add SQL migration with uniqueness constraints, indexes, source/price-date fields and public read-only RLS policies.
- [x] Make seeding and enrichment idempotent and non-destructive; remove destructive reset behaviour.
- [x] Remove Neo4j, ChromaDB, local vector database files and the unused RAG seed script.
- [ ] Build the India-first catalogue: Rameshwaram, the rest of the Tamil Nadu circuit, Andaman options, attractions/famous places, more accommodation tiers, activities and realistic multi-modal corridors.
- [ ] Explicitly label costs as estimates with currency and date. Do not scrape booking sites or present static prices as live.
- [ ] Fetch licensed images through documented APIs such as Wikimedia Commons; cache results and store attribution/licence data.
- [ ] Replace random placeholder images with real, attributed destination photos.
- [ ] Add public/demo previous-user trips; make real trips visible only with user consent.
- [ ] Verify the Tamil Nadu circuit and Andaman flight/ferry comparison produce credible options with the seeded catalogue.

**Exit criteria:** every seeded location has validated coordinates, description, attributed images and sufficient planning data, and the example journeys work against the seeded Supabase database.

### Phase 3 — Frontend, map experience and authentication

- [ ] Migrate to Next.js + TypeScript + Tailwind CSS + Framer Motion, retaining Leaflet through React Leaflet.
- [ ] Build `/` landing/login, `/plan` and saved-trip pages.
- [ ] Create an animated login/landing experience with distinctive typography and route-line visuals, reduced-motion support and a usable mobile layout.
- [ ] Add light, dark and system themes with persisted preference and accessible contrast.
- [ ] Populate the map before planning with clustered, searchable locations.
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
- [ ] Keep Gemini calls server-side with a configurable, currently supported model.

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
