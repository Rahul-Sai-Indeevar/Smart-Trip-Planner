# Smart Trip Planner

An AI-assisted planner for multi-city trips. The current prototype explores destinations on a map, finds a route through a graph of transport options, allocates a trip budget to hotels and activities, and asks Google Gemini to write descriptive content.

> **Project status:** working early-stage prototype, Phase 0 (reproducible baseline) complete, **not yet publicly deployed**. The planner has known routing, budgeting and UX limitations listed below and in the [action plan](#action-plan).

_Last updated: 22 December 2026._

## Current status

| Area | Status | What exists today |
|---|---|---|
| Backend API | Working prototype | FastAPI serves the UI and provides planning, location information and AI itinerary endpoints. |
| Route planning | Partial | Neo4j graph search plus destination-order permutation. Return leg, transport preferences and route alternatives are still missing. |
| Budget allocation | Partial | Greedy hotel/activity selection; it does not yet guarantee the final cost stays within budget. |
| Frontend | Working prototype | Single-page HTML/CSS/JS with Leaflet map, planner form, route display and result cards. |
| AI content | Working prototype | Gemini generates a short place pitch and a day-by-day itinerary. |
| Data | Small demo set | Destructive seed script for 4 cities, a pipeline that can add 11 more, and an unused local Chroma seed. |
| Authentication | Not started | No login, users, saved trips or shared previous trips. |
| Themes and responsive UI | Not started | Dark-only desktop-oriented layout. |
| Deployment preparation | Prepared, not deployed | Single-service serving, `/health`, relative API URLs, `Procfile`, pinned dependencies and environment validation. |

### Work completed

- **Planning backend:** Neo4j graph of locations, travel routes, accommodations and activities; `/plan-trip` computes a route and budget breakdown, `/location-info/{name}` returns a description, and `/generate-itinerary` returns AI-written HTML.
- **Map UI:** Leaflet/OpenStreetMap interface with a planner form, route lines/markers and information panel.
- **Data scripts:** initial graph seed, supplementary Wikipedia/geocoding pipeline, and a local Chroma seed (not used by the running app).
- **Deployment preparation:** `index.html` is served at `/`, API calls use relative URLs, CORS and `PORT` are environment-driven, and `/health` is available.
- **Phase 0 baseline:** pinned/split dependencies, Python version file, safer `.gitignore`, validated environment settings in `config.py`, lazy Neo4j connection, initial smoke/configuration tests, accurate README and deployment notes.

### Known limitations

- The calculated trip does not return to the starting city, and city itinerary cards are shown in input order rather than the optimized visit order.
- Transport preference is not part of the API; only one route is returned, so flight/ferry alternatives cannot be compared.
- Total cost can exceed the requested budget, remainder days can be lost, and a missing hotel is treated as free.
- Input validation, destination limits and proper 4xx responses need work. Large destination lists cause factorial work.
- The map has no clickable locations until after a trip is planned. There are no real place photos, saved trips or previous-user trips.
- AI output is inserted as raw HTML, and AI endpoints are not authenticated or rate-limited.
- Static costs are placeholders, not live or reliably sourced prices. ChromaDB is seeded but not queried by the application.

The action plan below covers all of these gaps.

## Architecture

### Current

```text
Browser (index.html, Leaflet, CDN assets)
        |
        v
FastAPI (main.py + config.py)
   |                         |
   v                         v
Neo4j                 Google Gemini API
(locations, routes,   (place pitch, AI itinerary)
 hotels, activities)

Offline data scripts: seed_db.py, data_pipeline.py, seed_rag.py
```

### Target

```text
Next.js frontend (Vercel)
        |
        v
FastAPI backend (Render or Railway)
   |            |                |
   v            v                v
Neo4j Aura   Supabase         Gemini API
(graph data) (auth, Postgres, (structured, grounded
              Storage)        itineraries only)
```

Neo4j remains the graph store for routing. Supabase will own user accounts, saved/shared trips and image storage. ChromaDB will be retired unless vector search is later justified; Supabase `pgvector` is the preferred option if needed.

## Project structure

```text
.
├── main.py                 # FastAPI app, endpoints and current planning logic
├── config.py               # Environment loading and validation
├── index.html              # Current Leaflet frontend
├── seed_db.py              # Destructive Neo4j demo seed (4 cities)
├── data_pipeline.py        # Optional enrichment script (adds cities via public APIs)
├── seed_rag.py             # Optional local Chroma seed (unused at runtime)
├── requirements.txt        # Runtime dependencies
├── requirements-dev.txt    # Runtime + test tooling
├── requirements-data.txt   # Runtime + data-pipeline dependencies
├── tests/                  # Smoke and configuration tests
├── DEPLOY.md               # Deployment notes
└── info.txt                # Original project brief
```

## Local development

### Prerequisites

- Python **3.13** (verified version; see `.python-version`)
- A Neo4j database — local Neo4j Desktop/Community or a Neo4j AuraDB instance
- Optional: a Google Gemini API key for AI descriptions and itineraries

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

Install the data dependencies only if you plan to run `data_pipeline.py` or `seed_rag.py`:

```bash
pip install -r requirements-data.txt
```

### 2. Configure the environment

Copy `.env.example` to `.env` and fill in the values. Never commit `.env`.

| Variable | Required | Purpose |
|---|---|---|
| `NEO4J_URI` | Yes | Neo4j connection URI, e.g. `bolt://localhost:7687` or an Aura `neo4j+ssc://...` URI. |
| `NEO4J_USER` | Yes | Neo4j username. |
| `NEO4J_PASSWORD` | Yes | Neo4j password. |
| `GEMINI_API_KEY` | No | Enables Gemini-generated place pitches and AI itineraries. Without it, fallbacks are shown. |
| `PORT` | No | Server port, default `8000`. |
| `CORS_ORIGINS` | No | `*` for local development or comma-separated production origins. |

Validate the configuration before starting the server:

```bash
python config.py
```

### 3. Seed a database

> **Warning:** `seed_db.py` runs `MATCH (n) DETACH DELETE n` and erases the target Neo4j database. Only run it against a local/demo database.

```bash
python seed_db.py
```

Optional enrichment (needs internet access and `requirements-data.txt`; currently appends 11 more cities and generates placeholder hotels/activities/routes):

```bash
python data_pipeline.py
```

`seed_rag.py` creates a local Chroma collection in `chroma_db/` but is **not used by the running application**.

### 4. Run the app

```bash
python main.py
```

Open <http://127.0.0.1:8000>. Do not open `index.html` directly from disk: the frontend uses relative API URLs that need the FastAPI server.

### 5. Run checks

```bash
python -m pytest
```

The current tests cover the home page, health endpoint, environment validation, CORS/port parsing and configuration-error handling. They do not require a live Neo4j instance.

## How the prototype works

- **Travel path:** for each required pair of cities, Cypher looks for a `TRAVEL_ROUTE` path of 1–3 hops ordered by total edge cost.
- **Destination order:** `itertools.permutations` tries destination orders and keeps the cheapest total travel cost. It does not close the loop back to the source.
- **Budget allocation:** the remaining budget is split evenly by destination. The cheapest hotel is chosen, food cost is added, and activities are added cheapest-first while the city allowance lasts. This is a prototype heuristic and is not guaranteed to stay within the overall budget.
- **Location information:** the description is read from Neo4j and sent to Gemini for a short travel pitch. Chroma is not part of this path.
- **AI itinerary:** the calculated plan is sent to Gemini, which returns HTML that the frontend inserts into the page.
- **Transport modes represented:** flights, trains, ferries and road/bus routes, depending on what has been seeded.

All costs are illustrative estimates, not live prices.

## Deployment

See [DEPLOY.md](DEPLOY.md) for the current single-service Render/Railway setup. Deployment is prepared but has not yet been completed or verified.

The target deployment uses Vercel for the Next.js frontend, Render or Railway for FastAPI, Neo4j Aura for the graph and Supabase for auth, PostgreSQL and storage.

## Data, attribution and privacy

- Map tiles are provided by OpenStreetMap via Leaflet; attribution is shown on the map.
- Placeholder location images currently come from `picsum.photos` and are not real photos of the destination.
- The optional pipeline reads Wikipedia content and uses Nominatim geocoding. Production ingestion will use documented APIs, caching, rate limits and licence/attribution metadata.
- The demo has no user accounts or personal trip data. Future shared trips must be explicitly made public by their owner.
- AI-generated text can be inaccurate. Calculated routes and costs must remain authoritative over model output.

## Action plan

This section is the project tracker. Each phase is updated as work is completed.

### Phase 0 — Reproducible baseline ✅ Done

- [x] Preserve the existing deployment preparation in Git.
- [x] Add robust `.gitignore` coverage for secrets, virtual environments, caches and build output.
- [x] Pin dependencies and split runtime, development/test and data-pipeline requirements.
- [x] Record the verified Python version in `.python-version`.
- [x] Validate environment variables (`NEO4J_*`, `PORT`, `CORS_ORIGINS`) with clear errors and no secret logging.
- [x] Create the Neo4j driver lazily so health checks and tests work without a database connection.
- [x] Add initial smoke/configuration tests runnable with `python -m pytest`.
- [x] Rewrite the README with accurate current-state documentation and this action plan; update deployment notes.

**Exit criteria:** a fresh clone can be configured, started and tested using only the documented commands, and documentation no longer overstates implemented features.

### Phase 1 — Correct routing, budgets and API contract 🔜 Next

- [ ] Extract routing and budget logic from FastAPI/database code so it can be tested with fixtures.
- [ ] Define validated request/response models: unique destinations, source not duplicated, destination limit, valid days and budget.
- [ ] Add a configurable return-to-source leg, enabled by default, and build city cards in optimized visit order.
- [ ] Accept travel preferences: any suitable mode, one specific mode, or multiple allowed modes.
- [ ] Return a recommended plan plus comparable alternatives (cheapest, fastest, flight-only, ferry-enabled, etc.).
- [ ] Replace unrestricted permutation generation with bounded exact optimization and a clear limit/fallback for larger requests.
- [ ] Count accommodation by nights, allocate every day exactly once, and include transport, hotels, food, activities and contingency in the budget.
- [ ] Never return a plan above budget; report the minimum required budget when infeasible. Missing hotel/price data must be explicit, not free.
- [ ] Return proper 4xx responses without leaking internal error details.
- [ ] Add automated tests for round trips, mode choices, budget failures, day allocation, duplicates, unknown cities and the Hyderabad → Chennai → Rameshwaram → Ooty → Hyderabad example.

**Exit criteria:** every returned plan is within budget, uses the requested days, visits destinations in the displayed order, and optionally returns to the source; tests cover the edge cases above.

### Phase 2 — Trustworthy content and coverage

- [ ] Define a graph schema with uniqueness constraints, indexes, source URLs and “price checked at” dates.
- [ ] Build an India-first catalogue (global schema): cities, attractions/famous places, several accommodation tiers, activities and realistic multi-modal corridors.
- [ ] Explicitly label costs as estimates with currency and date. Do not scrape booking sites or present static prices as live.
- [ ] Fetch descriptions and licensed images through APIs such as the MediaWiki API; cache results and store attribution/licence data.
- [ ] Replace random placeholder images.
- [ ] Make ingestion idempotent, resumable and non-destructive; keep destructive resets as an explicit local-only command.
- [ ] Add public/demo previous-user trips initially; make real trips visible only with user consent.
- [ ] Verify the Tamil Nadu circuit and Andaman flight/ferry comparison produce credible options.

**Exit criteria:** every seeded location has validated coordinates, description, images and sufficient planning data, with reproducible and attributed content.

### Phase 3 — Frontend, map experience and authentication

- [ ] Migrate to Next.js + TypeScript + Tailwind CSS + Framer Motion, retaining Leaflet through React Leaflet.
- [ ] Build `/` landing/login, `/plan` and saved-trip pages.
- [ ] Create an animated login/landing experience with distinctive typography and route-line visuals, reduced-motion support and a usable mobile layout.
- [ ] Add light, dark and system themes with persisted preference and accessible contrast.
- [ ] Populate the map before planning with clustered, searchable locations.
- [ ] Add a side panel with photo carousel, description, attribution, public trips through that place and a prefilled **Plan Trip** action.
- [ ] Build planner inputs: autocomplete, browser geolocation with manual fallback, multi-destination chips, dates/duration, budget range, transport controls and “show all options”.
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

- [ ] Add backend unit/integration tests, frontend component tests and Playwright journeys.
- [ ] Add GitHub Actions checks for linting, tests and builds.
- [ ] Configure staging and production environments with separated secrets, migrations, backups and Neo4j indexes.
- [ ] Deploy the frontend and backend separately with CORS restricted to real domains.
- [ ] Add structured logs, health/readiness checks and basic uptime monitoring.
- [ ] Run a post-deployment smoke test covering signup, planning, saving and AI failure fallback.
- [ ] Update README/DEPLOY with runtime URLs, screenshots, free-tier limitations and operational notes.

**Exit criteria:** a push to the main branch deploys after checks pass, and the public URL completes the main journeys.

## Original brief

The initial product idea and notes are preserved in [info.txt](info.txt).
