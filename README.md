# Smart Trip Planner

AI-assisted, transport-aware multi-city trip planning for India. Explore destinations on an interactive map, plan a complete round trip from a starting city, compare budget-safe flight/train/ferry/bus/road alternatives, and save or share the itinerary.

> **Project status:** Phases 0–4 are complete and live-verified against hosted Supabase and Gemini. Phase 5 quality automation, observability and deployment tooling are implemented and locally verified, including hosted-PostgreSQL integration tests, Vitest component tests, Playwright journeys, structured request logs, `/ready`, CI/deploy/smoke workflows and a post-deploy smoke script. Phase 6A (catalogue depth schema, provenance fields and validated enrichment pipeline), Phase 6B (25-destination curated catalogue with verified hotel/activity/route detail, 50 nearby excursions, five underrated destinations and enriched destination panels) and Phase 6C (region/theme/season/budget discovery filters, improved search, facets and paginated catalogue APIs with map/list pagination) and Phase 6D (102 provenance-checked indicative flight/train/bus/ferry service patterns exposed through `/service-patterns` and plan legs with safe UI disclosures) are implemented; 6A/6B/6D are applied to the hosted database and 6C/6D/6E are locally verified. No live schedule provider is enabled pending an approved provider. Phase 6E scale hardening (bounded in-process TTL caching with public Cache-Control headers, a 64 KiB request-body limit and index/query-bound review) is implemented and locally verified. Phase 7A/7B catalogue scale work (PostgreSQL-side search/filter/facets/pagination, lightweight summary DTOs, top-N suggestions, viewport map markers, lazy destination details and nearest-hub lookup; migration `0006_catalogue_scale.sql`) is implemented and locally verified, with the migration applied to the hosted Supabase project. Phase 7C/7D catalogue ingestion and coverage-tier enforcement is implemented and locally verified, with migration `0007_catalogue_ingestion_tiers.sql` applied to hosted Supabase: mandatory public licence/provenance fields, full-coverage-only deep-detail triggers and downgrade guards, bounded streamed JSONL/CSV ingestion with dry-run reports, and limited-details rendering for `standard`/`basic` destinations. The hosted catalogue now includes 58 additional licensed `standard` city profiles imported through that pipeline (83 destinations total: 25 `full` + 58 `standard`), all with public provenance and licence metadata. The five-city enrichment pilot was approved and applied on 2026-12-27 (Amritsar, Varanasi, Udaipur, Jodhpur and Rishikesh now `full`; hosted catalogue is 30 `full` + 53 `standard`), exposing verified season/duration/budget/food estimates and public cached Nearby/Similar recommendations in destination inspection. Planner guardrails (2026-12-29) now reject overview-only cities with nearby plan-ready alternatives and add deterministic recommended-budget and extra-day guidance without inventing catalogue data. **Public deployment is pending:** Vercel/Render provider credentials and CLIs are not available in this build environment, so there are no public URLs or hosted Actions runs yet. See [DEPLOY.md](DEPLOY.md) for the required repository secrets and go-live steps.
>
> _Last updated: 29 December 2026._

## What exists today

| Area | Status | What exists |
|---|---|---|
| Backend API | Complete | FastAPI serves `/health` (liveness), `/ready` (safe database readiness), `/locations` (legacy full cards), lightweight server-filtered `/catalogue/locations`, `/catalogue/facets`, `/catalogue/suggest` (top-N autocomplete), `/catalogue/map` (viewport bounds), `/catalogue/nearest` (private geolocation lookup) and `/catalogue/locations/{slug}/recommendations` (public cached nearby + similar destinations), `/service-patterns` (curated indicative windows/facets), `/location-info/{name}` (`?include_ai=false` public fast path), `/public-trips`, `/plan-trip` (legs include matching indicative service patterns), auth-gated `/ai/itinerary` (structured JSON), deprecated alias `/generate-itinerary`, static destination images, and an API-metadata/redirect root. Structured JSON access logs include a validated/generated `X-Request-ID`. |
| Route planning | Complete | Dijkstra graph search, Held-Karp destination ordering (up to 8 destinations), return-to-source leg, mode filters, intermediate/famous stops and comparable route alternatives. |
| Budget allocation | Complete | Exact day allocation, cheapest valid hotel/food, preference-filtered activities, 5% contingency and a strict budget cap. Insufficient budgets return `minimum_budget`. |
| Storage | Complete | Hosted Supabase PostgreSQL stores catalogue data, attributed images, public/demo trips and user saved trips. Additive idempotent SQL migrations; no local PostgreSQL, Neo4j or ChromaDB needed. |
| Catalogue | Complete | India-first catalogue: 83 destinations (30 `full` profiles including the five-city pilot Amritsar, Varanasi, Udaipur, Jodhpur and Rishikesh plus niche Hampi, Karaikudi, Orchha, Bhubaneswar and Guwahati, and 53 `standard` major-city profiles), 298 directed route rows across air/rail/ferry/bus/road for the full network, 60 stay-category tiers, 120 activities, 166 attributed Wikimedia Commons photos (50 base + 116 expansion), 60 nearby excursions and 6 demo public trips. |
| Catalogue depth | Phase 6B–6D (6A/6B/6D hosted; 6C/6D/6E locally verified) | Migration `0005` adds location metadata (`region`, `themes`, `coverage_level`, `best_season`, `ideal_days`, `budget_tier`, `nearest_hub_id`, `last_verified_at`), hotel/activity/route detail columns, and read-only `service_patterns`/`nearby_excursions` tables with provenance/verification constraints. `supabase/seed/catalogue_enrichment.json` carries 25 validated full profiles, 50 hotel details, 100 activity details, 122 directional route notes, 50 nearby excursions and 102 curated indicative service patterns (flight/train/bus and Port Blair–Havelock ferry; no train/flight/operator numbers, no live timetables, no unknown rows). Phase 6C adds pure catalogue filtering/facets/pagination and JSON contracts (`q`, region, theme, exact best-season, budget tier, optional max days). Phase 6D exposes `/service-patterns` and attaches matching patterns to each planned leg; the React results view renders collapsible cadence/window, notes and safe source links with an explicit confirm-before-booking warning. Phase 6E caches static public reads in-process with a bounded TTL and sends public Cache-Control headers. Phase 7A/7B adds `0006_catalogue_scale.sql` (PostgreSQL full-text prefix search function/GIN index plus region, budget, season, ideal-days, themes and coordinate indexes), lightweight `LocationSummary` DTOs for list/map/suggestion responses, server-side pagination/search/facets through the repository, viewport-bounded map markers and private nearest-hub lookup. Destination panels load curated hotels/activities/excursions/images only when opened; the landing page fetches at most its six fixed spotlight destinations and no planner/map component calls legacy `/locations`, so long map/list data no longer requires loading every heavy card into browser or API memory. Phase 7C/7D adds `0007_catalogue_ingestion_tiers.sql` (mandatory public licence fields with Wikipedia-sourced existing rows backfilled to CC BY-SA 4.0, paired route provenance/licence constraints, full-coverage-only hotel/activity/excursion triggers and downgrade guards), source/licence fields on API DTOs, and bounded streamed JSONL/CSV ingestion (`scripts/ingest_catalogue.py`) for chunked validated idempotent upserts. Non-`full` destinations expose only core curated fields and empty deep lists with `details_limited`/`coverage_note`; the destination panel shows a clear limited-details notice and keeps the public route/description/image basics useful. `supabase/seed/catalogue_expansion/locations.jsonl` adds 58 licensed `standard` major-city profiles through the same validated ingestion pipeline (no invented hotels, activities, routes, schedules or prices). The 102 service patterns stay clearly labelled indicative planning windows; no live schedule provider is enabled. The hosted five-city enrichment pilot adds 10 generic stay categories, 20 activities, 22 directed routes, 10 nearby excursions, metadata and food/day estimates for Amritsar, Varanasi, Udaipur, Jodhpur and Rishikesh (hosted catalogue 30 `full` + 53 `standard`). Public cached `/catalogue/locations/{slug}/recommendations` returns nearby (distance-ranked) and similar (shared theme/activity-tag) destinations, and `avg_food_cost_per_day` plus `slug` are exposed to the UI alongside verified season/duration/budget fields. |
| Frontend | Phase 3 | Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4, Framer Motion, React Leaflet and clustered markers in `frontend/`. |
| Interactive map | Phase 3 + 6B/6C depth | Pre-populated clustered map, searchable/paginated destination discovery with region/theme/season/budget filters, clickable marker/card details, photo carousel with attribution/licence/source links, public trip ideas, nearby-escape cards with distance/time/season, curated things-to-do and stay-style guidance, and **Add stop** / **Plan from here** actions. |
| Planner | Phase 3 + guidance | Plan-ready-only source/destination autocomplete, destination chips, date/days/budget controls, travel style, mode toggles, return-leg toggle, quick routes, browser geolocation fallback to the nearest `full` plan-ready hub, validation, minimum-budget retry and stale-plan warnings. Overview-only (`standard`/`basic`) cities keep their browse actions disabled and are rejected with `PLANNING_UNAVAILABLE` plus nearby plan-ready alternatives. |
| Results | Phase 3 + 6D + guidance | Mode-coloured route lines, option comparison for all alternatives, budget breakdown, day allocation, itinerary details, collapsible per-leg indicative service windows/cadence (clearly not live schedules, with source links where safe), recommended-budget/excess-surplus and spare-day/nearby-place guidance, save, share and JSON export. |
| Accounts and sharing | Phase 3 (live verified) | Supabase Auth (magic link and password), owner-only `saved_trips` RLS, guest planning with sign-in only on save, post-login resume of pending saves, `/trips`, `/trips/[id]`, public/private sharing and anonymous `/shared/[token]` view. |
| Themes and accessibility | Phase 3 | Light/dark/system themes with persisted preference and no flash, keyboard-friendly comboboxes/dialogs, focus handling, reduced-motion support and responsive mobile layouts. |
| AI content | Phase 4 (live verified) | Server-side Gemini returns schema-constrained JSON validated against the recomputed route: structured day cards, trusted accommodation/activities, visible grounding sources, plain-text React rendering, one transient retry, cache, per-user/IP sliding windows and daily quota. Deterministic planner fallback works without a key, when quota is exhausted or when Gemini fails/returns invalid content. |
| Quality and operations | Phase 5 + 6C-6E + 7A-7D + guidance (locally verified; cloud pending) | 194 backend unit/contract tests, 6 opt-in transactional hosted-PostgreSQL integration tests, 35 Vitest frontend unit/component tests, Playwright guest/auth/mobile journeys, GitHub Actions `CI`/`Deploy`/`Smoke` workflows, Render Blueprint, `/ready` + structured JSON request logging, and `scripts/post_deploy_smoke.py` covering planning, budget/time guidance, overview-only planning rejection, plan-ready filters, save/share/delete, auth gating, PostgreSQL catalogue filters/facets, lightweight suggestion/viewport/nearest endpoints, destination recommendations, curated service patterns, curation metadata, pilot full-profile depth, AI fallback verification, public/private cache headers and oversized-request rejection. |
| Deployment | Configuration ready; public rollout pending | Split deployment target: Next.js on Vercel, FastAPI on Render/Railway, Supabase PostgreSQL/Auth. CI runs checks, then a `workflow_run` deploy workflow triggers the Render hook and Vercel production CLI when repository secrets are configured. Actual provider projects and public URLs remain pending because no Vercel/Render credentials are available in this environment. See [DEPLOY.md](DEPLOY.md). |

### Recent verification

- Backend tests pass (`194 passed, 6 skipped` normally; `python -m pytest -q` covers routing, budgeting, plan-ready coverage guards and guidance payloads, API contracts, PostgreSQL-backed catalogue filtering/facets/pagination, lightweight list/map/suggest responses, plan-ready suggestion/nearest filtering, nearest-hub/cache privacy, nearby/similar destination recommendations, food-cost/season/duration exposure, curated service-pattern filtering/plan attachment/safe failure fallback, readiness, structured logs, content endpoints, repository mapping, seed/enrichment/expansion/pilot validation, image licensing, configuration, AI auth, structured validation/fallbacks, AI caching, quotas/rate limits, bounded catalogue TTL cache/Cache-Control, request-body limits, safe slugs, security headers, and Phase 7C/7D ingestion validation/apply/chunking/tier-guard contracts). The six opt-in hosted PostgreSQL integration tests also pass with `RUN_DATABASE_INTEGRATION_TESTS=1`, verifying catalogue snapshot counts including the 83-destination expansion and applied five-city pilot (30 `full` + 53 `standard`), tables, RLS enablement, policies, indexes, the security-invoker shared view, column-level `user_id` protection, owner-only saved-trip RLS, `0005` read-only catalogue grants, service-pattern/excursion `updated_at` triggers, the `0006` search/suggestion/facets/map/nearest repository queries and search-function grants/indexes, curated Phase 6B hotel/activity/excursion detail and 102 hosted service patterns, pilot metadata/food estimates and deep rows, complete reviewed planning metadata on all 53 `standard` profiles, recommendation ranking, `0007` licence constraints/full-coverage triggers/function privilege hardening, idempotent chunked ingestion with rollback verification, and CLI `--apply` commit behavior with cleanup of its temporary row.
- Frontend `npm run typecheck`, `npm run lint`, `npm test` (`35 passed` across 7 Vitest files, including standard/basic `DestinationPanel` limited-details notices and disabled planning actions, plan-ready picker filtering, food-estimate display, budget/time guidance rendering, Nearby/Similar recommendation rendering and click-to-inspect) and `npm run build` pass.
- Phase 7C/7D scale check (`scripts/catalogue_scale_check.py`) loaded and rolled back 1,500 synthetic destinations and 10,000 synthetic activities against hosted PostgreSQL; representative `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` queries completed in `0.046-11.397 ms` server execution time (slowest: filtered search page at `11.397 ms`), with zero residual fixture rows after rollback. Ingest/update timing and query plans are printed in a JSON report; no synthetic rows were committed.
- Browser smoke tests passed for landing, light/dark themes, clustered/searchable map, destination panel fast load with attribution/public trips, adding stops, quick routes, mode toggles, planning, budget-too-low recovery with one-click minimum budget retry, all route options, mode-coloured polylines fitting the map viewport, JSON export, guest save sign-in prompt, mobile layout without horizontal overflow, and reduced-motion emulation.
- Unconfigured auth-facing pages (`/trips`, `/trips/[id]`, `/shared/[token]`) show clear Supabase configuration states. Migrations `0003_saved_trips.sql` and `0004_security_advisor_hardening.sql` were applied to the hosted Supabase project; live checks confirmed `public.saved_trips`, the security-invoker `public.shared_trips` view, owner/public RLS policies, column grants hiding `user_id`, and removed execute privileges on `public.rls_auto_enable()`.
- Live hosted-Supabase browser verification passed for password sign-in, guest plan → save → sign-in → restored save dialog, saving and reopening `/trips/[id]`, persisted route-option selection, `/trips` listing on desktop, public/private toggle, anonymous `/shared/<token>` read-only view and immediate share revocation after making a trip private. Test users and trips were removed after verification.
- Live RLS checks passed with two authenticated users and anonymous requests: another user could not read an owner's private trip or update, delete or spoof-insert it; anonymous requests could read only explicitly public rows and could not select `user_id`; public shares exposed only through `shared_trips` without `user_id`.
- Signing out from `/trips` or `/trips/[id]` returns home cleanly; direct signed-out visits still redirect to sign-in with a `next` destination.
- Magic-link request UI, rate-limit error handling and invalid `/auth/callback` recovery were verified. A full emailed magic-link click-through remains a deployment check because Supabase's hosted default email sender is rate-limited (use a real inbox or custom SMTP).
- Phase 4 live checks passed with real Supabase Auth and Gemini: unauthenticated `/ai/itinerary` and `include_ai=true` return `401 AUTH_REQUIRED`; signed-in guide generation returns grounded structured JSON with three stored sources, then a `cached: true` hit; destination AI notes return grounded plain text; API and Next.js headers include CSP, HSTS, frame/content-type/referrer/permissions policies and no `X-Powered-By`; browser checks passed under CSP for OSM tiles, guest AI sign-in prompts in panel/results, password sign-in, component-rendered guide cards with source links, signed-in AI note rendering and zero console/page errors. Temporary test users were removed.
- Phase 5 local verification: repo Playwright suite passed (`5 passed`) for landing security headers/themes, guest destination discovery + map tiles + quick planning + AI sign-in prompts, mobile no-overflow, signed-in plan/save/list/delete, and signed-in live grounded guide rendering. `scripts/post_deploy_smoke.py --require-auth` passed against the local frontend/API with real Gemini (`21` checks including private-row RLS, save, publish, anonymous shared view, denied owner-column access and cleanup); a second API instance with `GEMINI_API_KEY` blank passed with `--expect-fallback`, proving deterministic AI failure fallback in the same smoke flow. Temporary test users and trips were removed afterward (`public_trips = 6`).
- Hosted Supabase security-advisor hardening (migration `0004`): verified `shared_trips` is `security_invoker`, `saved_trips` column grants hide `user_id` from `anon`/`authenticated`, `rls_auto_enable()` execute is revoked from public roles while owner DDL still auto-enables RLS, and redundant indexes were removed. Transactional integration tests and the 21-check live smoke passed after applying it.
- Phase 6A catalogue depth (migration `0005`): applied to hosted Supabase and re-seeded 20 validated location profiles (`region`, `themes`, `coverage_level`, `best_season`, `ideal_days`, `budget_tier`, `last_verified_at`); `service_patterns` and `nearby_excursions` are read-only to `anon`/`authenticated`, owner-writable for seeding, and initially empty until curated content was added. Hosted integration tests pass `3 passed`; existing `saved_trips` and the real auth account were left untouched.
- Phase 6B curated depth and niche places (hosted applied and seeded): added Hampi, Karaikudi, Orchha, Bhubaneswar and Guwahati with sources, 10 stay tiers, 20 activities, 74 directed route rows and 10 attributed Wikimedia Commons photos. Filled provenance-checked enrichment for all 25 location profiles, 50 hotel details, 100 activity details, 122 directional route notes and 50 nearby excursions covering every catalogue hub; hosted counts verified as `25 locations, 276 routes, 50 hotels, 100 activities, 50 images, 50 nearby excursions, 6 public trips, 0 service patterns, 0 saved trips` and the seeder was run twice with identical counts and the real auth user untouched. API/repository/UI expose the new metadata, nearby escapes, activities and stay styles, and all 141 unique enrichment source URLs were checked for public HTTP availability.
- Phase 6D curated service windows (hosted seeded and locally verified): populated 102 indicative patterns across 28 flight, 42 rail, 30 bus and 2 Port Blair–Havelock ferry route directions from existing route-detail provenance, deliberately excluding the long Chennai–Port Blair sea crossing; re-seeded hosted Supabase (`25 locations, 276 routes, 50 hotels, 100 activities, 50 images, 102 service patterns, 50 nearby excursions, 6 demo trips`), ran hosted integration tests (`3 passed`) and added `/service-patterns` filtering/serialization/error-hiding tests plus plan-leg attachment and enrichment-failure degradation tests. The React route leg list shows a collapsed disclosure per leg with daytime/planning windows, approximate cadence, notes, confirm-before-booking warning and only safe HTTP(S) source links. No operator/train/flight numbers are present and no live schedule calls are made.
- Phase 6C discovery UX (local): `/catalogue/locations` accepts `q`, `region`, `theme`, `season` (exact best-season value), `budget_tier`, `max_days`, `page` and `page_size` (1–50) with validation errors and safe generic 500s; `/catalogue/facets` returns stable region/theme/season/budget options over the full 25-destination catalogue. The map overlay now debounces search, exposes region/theme/season/budget filters with reset controls, shows paginated result metadata (`1–6 of N`, Prev/Next), and limits map markers to the active matching page while keeping unfiltered exploration complete. Empty/error/loading states and clear-all are covered by `DiscoveryPanel` tests. Landing copy and city marquee include the destination list (now all 83 cities after the expansion below).
- Phase 6E scale hardening (local): added bounded thread-safe in-process TTL cache (`planner/cache.py`, 512 keys) for static public catalogue cards, planning snapshot, filtered service patterns, public trips and fast `include_ai=false` location info, configured by `CATALOGUE_CACHE_TTL_SECONDS` (default `300`, range `0`-`86400`, `0` disables caching) and exposed with public `Cache-Control: public, max-age=<ttl>, stale-while-revalidate=min(ttl, 60)`; signed-in/AI location info is `private, no-store`. Rejects request bodies over 64 KiB with `413` before parsing or database work while preserving security headers and request logs. Reviewed existing indexes: composite keys/unique constraints already cover joins and lookups, so no new migration was required. Added bounded-cache/config/API tests and extended local smoke checks; hosted data remains unchanged (suite now `152 passed, 3 skipped` after Phase 7A/7B).
- Phase 7A/7B catalogue scale (migration `0006_catalogue_scale.sql` applied to hosted Supabase): added PostgreSQL full-text prefix search over curated metadata with a GIN index (plus region, budget, season, ideal-days, themes and coordinate indexes), repository browse/facets/suggest/map/nearest queries, lightweight `LocationSummary` responses (`/catalogue/locations`, `/catalogue/suggest`, `/catalogue/map`, `/catalogue/nearest`), viewport-bounded map markers and private `no-store` nearest responses. `/locations` remains for compatibility; `/location-info` still loads heavy hotel/activity/excursion/image content only when a destination is opened. Discovery/picker components now use server-side search/suggestions (debounced picker with scrollable top-25 list) and the map fetches markers for the current viewport bounds while keeping route lines and selected-stop pinning responsive; the landing page requests only its six fixed spotlight destinations and never downloads the full `/locations` catalogue. Unit/contract/repository/API tests and hosted integration coverage were added at that phase (`152 passed, 3 skipped`; hosted 3 passed).
- Phase 7C/7D ingestion and coverage tiers (local + hosted schema verification): applied `0007_catalogue_ingestion_tiers.sql` to hosted Supabase and verified backfill/constraints/triggers in rolled-back integration tests. Added public `license_name`/`license_url` fields and validation across seed data, migrations and ingestion; all 25 base locations and their enrichment rows carry CC BY-SA 4.0 licence metadata (the 58 expansion rows added later carry the same licence). Added `scripts/ingest_catalogue.py` for streamed bounded JSONL/NDJSON/CSV imports (dry-run default, `--apply` chunked idempotent upserts, 32 KiB row limit, 1–1000 chunk size, strict field/forbidden-blob checks, stable keys, reference checks across database plus same import, mandatory public provenance/licence/`last_verified_at`, full-coverage-only deep rows, indicative notes on service patterns, safe reports and no secret output); added 17 ingestion tests. Non-`full` `LocationDetails` and `/location-info` suppress deep lists and return `details_limited`/`coverage_note`; `DestinationPanel` renders the note and hides any stale deep payload. Added migration guard, licence/coverage repository/API/UI tests and a rolled-back 1,500-destination/10,000-activity EXPLAIN scale check (`scripts/catalogue_scale_check.py`, slowest query `11.397 ms`, residuals `0`). Current checks: backend `182 passed, 6 skipped`, hosted integration `6 passed`, frontend `30 passed`; typecheck/lint/build pass.

- Catalogue expansion (hosted applied): added `supabase/seed/catalogue_expansion/locations.jsonl` with 58 licensed `standard` city profiles across all six mainland regions, including Amritsar, Chandigarh, Shimla, Manali, Srinagar, Leh, Rishikesh, Haridwar, Lucknow, Varanasi, Jodhpur, Udaipur, Jaisalmer, Ahmedabad, Surat, Pune, Nashik, Mahabaleshwar, Kolkata, Darjeeling, Puri, Konark, Patna, Bodh Gaya, Gangtok, Shillong, Imphal, Tirupati, Visakhapatnam, Kodaikanal, Thiruvananthapuram, Alappuzha, Madikeri, Udupi, Gokarna, Badami and more. Each row carries a Wikipedia `source_url`, `CC BY-SA 4.0` licence metadata, coordinates and `last_verified_at: 2026-12-26`, with no fabricated hotels, activities, excursions, routes, schedules or prices; all render as honest `standard` profiles with the limited-details notice. Imported with `scripts/ingest_catalogue.py --apply` (58 inserted, then dry-run showed 58 update candidates), bringing the hosted catalogue to 83 locations (25 full + 58 standard). Fixed the CLI's own connection to use autocommit so each validated chunk actually commits (previously an implicit transaction was rolled back on close), and added a hosted integration test that proves persistence and cleans up its temporary row.
- Phase 7 enrichment for honest standard cities (hosted applied): applied `0008_catalogue_highlights.sql`, adding a bounded `highlights` jsonb array (0–6 curated objects) to `public.locations`. Updated all 58 expansion profiles with 174 Wikipedia-sourced "places to explore" highlights (3 per city, each with name/category/description/public `source_url`) and added `supabase/seed/catalogue_expansion/image_selection.json` plus 116 attributed Wikimedia Commons image rows in `location_images.json`, synced into hosted PostgreSQL (hosted images now 166 = 50 base + 116 expansion). The ingestion CLI validates nested highlights (strict keys, public HTTP(S) source URLs, unique names, bounded text, max 6) and writes them with `Jsonb`; `/location-info` and `DestinationPanel` render licensed photos and "Places to explore" cards with safe source links for `standard` profiles while continuing to hide unverified hotels/activities/excursions and show the limited-details notice. The `image_pipeline.py` `--scope base|expansion|all` option refreshes/syncs both image caches.
- Five-city catalogue pilot and destination recommendations (hosted applied 2026-12-27): the 67-row pilot bundle in `supabase/seed/catalogue_pilot/` passed dry-run and was applied (`5 locations` promoted to `full`, `10` generic stay categories, `20` activities, `22` directed route links, `10` nearby excursions; hosted catalogue now `30 full + 53 standard`). Amritsar, Varanasi, Udaipur, Jodhpur and Rishikesh now carry sourced season/duration/budget/food estimates (`avg_food_cost_per_day` added to `/location-info` and catalogue summary/card DTOs), verified highlights (including Rishikesh bridge-access caveats) and deep details; all five rows were reconciled into `supabase/seed/catalogue_expansion/locations.jsonl` so rerunning expansion ingestion cannot downgrade them. Added public cached `/catalogue/locations/{slug}/recommendations` (`limit` 1–8, default 4) returning the location plus distance-ranked `nearby` places (with haversine distance) and `similar` places ranked by shared themes and activity tags; missing slugs return 404 and private/error responses stay `no-store`. `DestinationPanel` now shows best season, ideal stay, budget style and food/day estimate (or an explicit not-yet-verified note for limited profiles), plus "Recommended places" with Nearby and Similar cards showing distance, shared tags/activity tags, loading/error/retry states and click-to-inspect via the existing panel flow.
- Planning metadata coverage for standard profiles (hosted applied 2026-12-29): reviewed and applied conservative season windows, ideal stay durations, relative budget tiers and per-person food/day planning estimates for all 53 remaining `standard` profiles in `supabase/seed/catalogue_expansion/locations.jsonl` (58-row dry-run: 58/58 valid, 58 update candidates; apply: 1 chunk, 58 updated, 0 inserted, 0 errors). All 53 rows retain their Wikipedia `source_url`/CC BY-SA 4.0 provenance and now carry `last_verified_at: 2026-12-29`. Hosted verification: 83/83 locations (30 `full` + 53 `standard`) have complete non-null planning metadata and coordinates; 53/53 remain `standard` with empty deep arrays, licensed photos and sourced highlights, so no hotels/activities/excursions/schedules/prices were invented. A live coverage check also confirmed all 83/83 slugs return non-empty nearby and similar recommendations. Methods, caveats and the full table are in [reports/catalogue_metadata_review.md](reports/catalogue_metadata_review.md).
- Planner guardrails and budget/time guidance (2026-12-29): non-`full` destinations can still be browsed, but `/plan-trip` now returns HTTP 422 `PLANNING_UNAVAILABLE` with up to three nearby validated `full` alternatives (for Aurangabad, nearest plan-ready hubs include Mumbai) instead of a missing-accommodation error; `full` profiles with missing deep data still return `DATA_INCOMPLETE`. New `guidance` payloads always accompany fresh plans: `budget` recommends the highest calculated option cost, reports the requested-budget surplus and adds a note when the surplus is at least ₹5,000 and 10% of the recommendation; `time` sums destination `ideal_days`, reports extra days and suggests up to three plan-ready places within 750 km (catalogue metadata and distance only, no invented costs). `/catalogue/suggest` and `/catalogue/nearest` accept `plan_ready=true`; the picker and geolocation use it, overview-only destination actions are disabled, and results show the guidance card. No database migration or invented catalogue data was required. Local guest smoke against the hosted database and local frontend passed all 26 guest checks (authenticated journey skipped), including plan-ready filtering, guidance, excess-budget/extra-day guidance and overview-only planning rejection.
- Phase 5 CI/deploy/smoke YAML parsed locally; GitHub Actions execution and public deployment remain pending push and provider secrets (no Vercel/Render credentials exist in this build environment).

## Architecture

```text
Next.js frontend (frontend/)
  |  React Leaflet + marker clustering, planner/results UI, Supabase Auth client
  |  REST (NEXT_PUBLIC_API_BASE_URL)          Supabase JS (anon key + RLS)
  v                                          v
FastAPI API (main.py)                    Supabase Auth + PostgreSQL/PostgREST
  |  planner/ routing + budgeting + grounded AI   |  saved_trips (owner-only RLS)
  |  server-side bearer checks via Auth /user     |  shared_trips (security-invoker view, no user_id)
  v                                               v
Supabase PostgreSQL catalogue  <-----------------+
  (locations, transport_routes, hotels, activities,
   location_images, public_trips, service_patterns,
   nearby_excursions)

Google Gemini API (server-side only; structured JSON, strict validation + fallbacks)
```

- The API root `/` returns API metadata JSON, or a `307` redirect to `FRONTEND_URL` when configured.
- The legacy root `index.html` was removed; the Next.js app is the only frontend.
- Supabase is the single data platform: PostgreSQL stores catalogue data and saved/shared trips; Auth manages sessions. Routing stays in Python for testability and deterministic results.
- Guests can plan, compare and export without an account. Saving requires sign-in: the pending trip is stored in `sessionStorage` (`stp-pending-trip`) and restored after `/login?next=/plan?resumeSave=1`.
- Optional AI guides/notes require sign-in so per-user quotas and limits apply. Guests see an informational sign-in prompt in the guide card and destination panel; all non-AI planning and stored content remain available. Saved/shared trip pages also include the AI guide card using the saved request snapshot.

## Project structure

```text
.
├── main.py                         # FastAPI app, routes and error handling
├── config.py                       # Environment loading and validation
├── planner/                        # Routing, budget allocation, schemas, auth, grounded AI, repository, service
├── .github/workflows/              # CI, post-CI Deploy, scheduled/manual Smoke
├── scripts/
│   ├── ingest_catalogue.py         # Phase 7C chunked validated JSONL/CSV ingestion (dry-run default)
│   ├── catalogue_scale_check.py    # Rolled-back 1k–2k destination / 10k+ activity EXPLAIN check
│   └── post_deploy_smoke.py        # Stdlib smoke checks (planning, auth, save/share, AI fallback)
├── render.yaml                     # Render Blueprint for the FastAPI API
├── frontend/
│   ├── src/app/                    # Next.js pages: /, /login, /plan, /trips, /shared/[token], /auth/callback
│   ├── src/components/             # Map, destination panel, planner, results, saved/shared views, theme/auth
│   ├── src/lib/                    # API client, types, constants, Supabase client, export helpers, utils
│   ├── tests/e2e/                  # Playwright guest/mobile and opt-in authenticated journeys
│   ├── vitest.config.mts           # Vitest/jsdom component test configuration
│   ├── playwright.config.ts
│   ├── package.json / lockfile
│   └── .env.example                # Public frontend variables template
├── supabase/
│   ├── migrations/
│   │   ├── 0001_initial_catalogue.sql
│   │   ├── 0002_content_and_public_trips.sql
│   │   ├── 0003_saved_trips.sql
│   │   ├── 0004_security_advisor_hardening.sql
│   │   ├── 0005_catalogue_depth.sql
│   │   ├── 0006_catalogue_scale.sql
│   │   ├── 0007_catalogue_ingestion_tiers.sql
│   │   └── 0008_catalogue_highlights.sql
│   └── seed/
│       ├── location_images.json     # Cached 50 base-city Wikimedia Commons attribution rows
│       ├── catalogue_enrichment.json # Phase 6A/6B location metadata, curated details and excursions
│       └── catalogue_expansion/
│           ├── locations.jsonl      # 58 licensed expansion profiles (5 pilot full + 53 standard with planning metadata and sourced highlights)
│           ├── image_selection.json # Curated 2-image subject selection per expansion city
│           └── location_images.json # Cached 116 expansion Wikimedia Commons attribution rows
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
- Optional Google Gemini API key for AI guides/notes; without it, deterministic fallbacks remain useful
- The backend needs the Supabase project URL and publishable/anon key too, solely to verify browser bearer tokens server-side for AI endpoints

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
| `SUPABASE_URL` | For AI | Supabase project URL used server-side to verify bearer tokens via `/auth/v1/user`. Same project URL as the frontend. |
| `SUPABASE_ANON_KEY` | For AI | Publishable/anon key sent as `apikey` to Supabase Auth verification. Never use the service-role key. |
| `GEMINI_API_KEY` | No | Server-side Gemini key for optional guides/notes. Without it, deterministic planner summaries are returned. |
| `GEMINI_MODEL` | No | Model with `generateContent` support; default `gemini-3.5-flash-lite`. |
| `GEMINI_TIMEOUT_SECONDS` | No | Per-attempt Gemini timeout, `0.5`–`60` (default `12`). |
| `AI_CACHE_TTL_SECONDS` | No | In-memory response cache TTL, `0`–`86400` (default `3600`; `0` disables caching). |
| `CATALOGUE_CACHE_TTL_SECONDS` | No | In-process TTL cache and public `Cache-Control` max-age for static catalogue, service-pattern, public-trip and fast location-info reads, `0`–`86400` seconds (default `300`; `0` disables server caching and sends `no-store`). |
| `AI_RATE_LIMIT_REQUESTS` | No | Per-user sliding-window request limit (default `12`). |
| `AI_IP_RATE_LIMIT_REQUESTS` | No | Per-client-IP sliding-window request limit (default `60`). |
| `AI_RATE_LIMIT_WINDOW_SECONDS` | No | Sliding-window length for both limits (default `300`). |
| `AI_DAILY_QUOTA` | No | Per-user daily provider call quota in UTC (default `25`). |
| `SUPABASE_AUTH_TIMEOUT_SECONDS` | No | Token-verification request timeout, `0.5`–`30` (default `5`). |
| `PORT` | No | API port, default `8000`. |
| `CORS_ORIGINS` | Recommended | `*` for local testing or comma-separated browser origins in production. |
| `FRONTEND_URL` | No | Enables `307` redirect from the API root, e.g. `http://127.0.0.1:3000`. |

Frontend (`frontend/.env.local`):

| Variable | Required | Purpose |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | Recommended | FastAPI origin, e.g. `http://127.0.0.1:8000` (defaults to this locally). Also added to the CSP `connect-src` at build time. |
| `NEXT_PUBLIC_SUPABASE_URL` | For auth/saving | Supabase project URL. Also added to the CSP `connect-src` at build time. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | For auth/saving | Supabase anon/publishable key (never the service-role key). A `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` alias is also supported. |

Frontend security headers are defined in `frontend/next.config.ts`: CSP (with `connect-src` derived from the public API/Supabase URLs at build time), HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy` and `Cross-Origin-Opener-Policy`, with `X-Powered-By` disabled. Rebuild/redeploy after changing public env URLs so the CSP origin list stays accurate.

Without Supabase variables, guest planning, map discovery, comparison and export still work; account/save surfaces display a configuration notice.

Validate backend configuration:

```bash
python config.py
```

### 3. Apply database migrations and seed data

In the Supabase SQL Editor run these in order (or use `psql "$DATABASE_URL" -f <file>`):

1. `supabase/migrations/0001_initial_catalogue.sql`
2. `supabase/migrations/0002_content_and_public_trips.sql`
3. `supabase/migrations/0003_saved_trips.sql` — creates `public.saved_trips`, owner-only RLS policies, `updated_at` trigger and the `public.shared_trips` view.
4. `supabase/migrations/0004_security_advisor_hardening.sql` — makes `shared_trips` a security-invoker view backed by public-row RLS and column grants that hide `user_id`, restricts execute on Supabase's auto-RLS helper, and drops redundant indexes.
5. `supabase/migrations/0005_catalogue_depth.sql` — adds Phase 6A location metadata, hotel/activity/route detail and verification columns, read-only `service_patterns` and `nearby_excursions` tables, provenance constraints and `updated_at` triggers.
6. `supabase/migrations/0006_catalogue_scale.sql` - adds the Phase 7A immutable full-text search helper, GIN search index and filter/map indexes on `public.locations` for PostgreSQL-side discovery, suggestions and viewport markers.
7. `supabase/migrations/0007_catalogue_ingestion_tiers.sql` — adds public licence fields to all six catalogue tables (backfilling existing Wikipedia-sourced rows as CC BY-SA 4.0), makes location/hotel/activity provenance and licences mandatory, pairs route provenance/licence, and adds full-coverage-only deep-detail triggers plus a downgrade guard.
8. `supabase/migrations/0008_catalogue_highlights.sql` — adds the bounded `public.locations.highlights` jsonb array (0–6 curated objects) used for sourced "places to explore" cards and reloads the schema cache.

Migrations are additive and safe to re-apply; they are not tracked by a migration table. Re-apply only the new file when upgrading.

Phase 7A/7B requires `supabase/migrations/0006_catalogue_scale.sql` after `0005`: it adds the immutable `location_search_vector(...)` helper (fixed `search_path`, execute granted only to `service_role`), a GIN full-text index and filter/map indexes on `public.locations`. It uses only free-tier PostgreSQL features (no PostGIS or external search service). Apply it before deploying the Phase 7 API/code; existing `/locations` remains compatible. Phase 7C/7D requires `0007_catalogue_ingestion_tiers.sql` after `0006`; apply it before running the updated seeder/ingestion or deploying tier-aware API/UI code. Phase 7 standard-city enrichment requires `0008_catalogue_highlights.sql` after `0007`; apply it before importing the expansion highlights or deploying highlight-aware API/UI code.

Seed the India-first catalogue and enrichment layer (idempotent and non-destructive):

```bash
python seed_db.py
```

Fresh seed summary: `25 locations, 276 directed routes, 50 hotels, 100 activities, 50 images, 102 service patterns, 50 nearby excursions, 6 demo trips (21 stops)`. The enrichment layer lives in `supabase/seed/catalogue_enrichment.json` and is validated before any write. To load the bundled 58-city expansion after seeding, run:

```powershell
.\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input supabase\seed\catalogue_expansion\locations.jsonl --kind locations --apply
```

That brings the catalogue to 83 locations (30 `full` + 53 `standard` after the applied five-city pilot; the pilot rows in the canonical expansion file are kept in sync so rerunning this command cannot downgrade them), including the curated highlights and reviewed season/duration/budget/food planning metadata for the 53 standard profiles, and is idempotent and safe to rerun. To sync the checked-in expansion Wikimedia image cache (or both base and expansion caches) into PostgreSQL after importing:

```powershell
.\.venv\Scripts\python.exe image_pipeline.py --sync-db --scope expansion
.\.venv\Scripts\python.exe image_pipeline.py --sync-db --scope all
```

#### Catalogue enrichment and provenance (Phase 6A schema, Phase 6B/6D content)

- `catalogue_enrichment.json` is versioned (`schema_version: 1`, `data_version`, `verified_at`, `provenance_note`) and validated against the base catalogue by `validate_catalogue_enrichment()` / `python seed_db.py`.
- Every location has a profile with `region`, `themes`, `coverage_level`, `last_verified_at`, and all 83 now carry `best_season`, `ideal_days`, `budget_tier` and `avg_food_cost_per_day` (the 53 standard profiles were reviewed on 2026-12-29 as editorial planning estimates). Phase 6B adds full profiles for Hampi, Karaikudi, Orchha, Bhubaneswar and Guwahati; `nearest_hub_slug` links Hampi → Bengaluru, Karaikudi → Madurai and Orchha → Agra, with reference/cycle checks.
- `hotels` covers all 50 demo stay categories with an area, indicative amenities (marked `(confirm)`), a booking note explaining these are not specific properties and a source/verification date. `activities` covers all 100 activities with descriptions, categories, booking cautions and sources. `routes` holds 122 directional route-guidance entries for key corridors and every route touching a new 6B destination. `nearby_excursions` holds 50 curated day/overnight escapes across all 25 destination hubs with distance, travel time, ideal duration, season and source. `service_patterns` holds 102 curated indicative frequency/time-window records derived from non-road route detail (flight/train/bus plus Havelock ferry), each with notes, `source_url` and `last_verified_at`; long Chennai–Port Blair sea crossings are intentionally left without a cadence pattern. No timetables, operator brands or train/flight numbers are fabricated.
- Required provenance: each hotel/activity/route/service-pattern/excursion entry must reference an existing base row and include a public HTTP(S) `source_url` and `last_verified_at`; excursions must reference a catalogue hub and avoid slug collisions with locations. `seed_db.py` upserts enrichment fields, resolves `nearest_hub_id`, and inserts/updates details and excursions without deleting user trips or unrelated data.
- Free-tier guardrails: 50 images stay as attributed Wikimedia URLs/metadata (no blobs), transport depth is compact service-pattern metadata rather than full timetable dumps, and ingestion never scrapes IRCTC/RedBus/aggregators. `last_verified_at` records editorial review dates; all hotel/activity/route/service-pattern/excursion guidance is indicative planning content, not live availability, timetables, fares, safety guarantees or booking quotes. Every base destination and enrichment row carries public `license_name`/`license_url`; current Wikipedia-derived editorial rows are attributed `CC BY-SA 4.0`. The 102 service patterns are explicitly approximate planning windows; a live provider is only to be added after approval and must use server-side credentials, bounded caching/TTL, timeouts, rate limits, safe errors and fallback to these curated windows.

#### Catalogue ingestion and coverage tiers (Phase 7C/7D)

`full`, `standard` and `basic` tiers keep sparse destinations honest:

| Tier | Base profile fields | Deep hotels/activities/excursions |
|---|---|---|
| `full` | All profile fields, coordinates, food estimate and curated core fields | Allowed; provenance/licence/verification required per row. |
| `standard` | Curated core fields plus region/themes, licensed photos, up to six sourced highlights and reviewed season/days/budget/food planning metadata (all 53 currently populated; fields remain optional for future sparse rows) | Not allowed; API returns empty deep lists, `details_limited: true` and a standard-coverage note. |
| `basic` | Slug, name, state/country, coordinates, description, licence/provenance and other available core fields/photos/highlights | Not allowed; API returns empty deep lists, `details_limited: true` and a basic-coverage note. |

- PostgreSQL triggers reject inserts/updates of hotels, activities or nearby excursions for non-`full` destinations, and reject lowering a destination with existing deep rows below `full`. Delete/move those rows first; never fabricate deep details.
- `/location-info` always returns the core description/source/licence/images/highlights/public trips and hides deep arrays for non-`full` destinations, even if a stale row were somehow present. `DestinationPanel` displays `Standard coverage · details limited` / `Basic coverage · details limited` with the safe coverage note, shows licensed photos, a "Places to explore" section for sourced highlights and reviewed season/duration/budget/food/day planning metadata (or an explicit note when these estimates are missing), and hides deep sections. It also loads public cached Nearby and Similar recommendations from `/catalogue/locations/{slug}/recommendations` and lets users inspect a recommended destination directly. Guests can still browse/search/filter; because planning requires a `full` profile, overview-only (`standard`/`basic`) cities disable their planner actions and `POST /plan-trip` returns `PLANNING_UNAVAILABLE` with nearby plan-ready alternatives instead of inventing a hotel or activity. A broken `full` profile still returns `DATA_INCOMPLETE`.
- Use `scripts/ingest_catalogue.py` for larger curated imports. One entity kind per file (`.jsonl`, `.ndjson` or `.csv`), or a directory containing standard files such as `locations.jsonl`, `hotels-*.csv` and `routes.jsonl`. Dry-run is the default and needs no writes:
  ```powershell
  .\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input data\locations.jsonl --kind locations --report reports\locations-dry-run.json
  .\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input data\import --offline --report reports\import-dry-run.json
  .\.venv\Scripts\python.exe scripts\ingest_catalogue.py --input data\import --chunk-size 500 --apply --report reports\import-apply.json
  ```
  A single-file dry-run checks references against the database when `DATABASE_URL`/`--database-url` is configured; `--offline` validates only intra-import references. `--apply` requires a database URL and applies validated rows in chunks (default `500`, max `1000`). Rows are capped at 32 KiB, JSON/CSV columns are schema-checked (unknown and blob/timetable-dump fields rejected), and every row needs a public `source_url`, `license_name`, `license_url` and non-future ISO `last_verified_at`. Locations may include an optional `highlights` list of 0–6 objects with only `name`, `category`, `description` and a public `source_url`; names must be unique and strings bounded. Deep hotel/activity/excursion rows require a `full` target; service patterns require an indicative note and matching route. Stable keys are slug; location+name; origin+destination+mode; response value route+pattern key; hub+slug. Reports cap at 100 errors and show only structural messages (never raw row values or credentials). If a later chunk fails, previously committed chunks remain and the report says so; rerunning the same input is idempotent and resumes the upsert safely.
- Optional rolled-back scale check (free-tier safe; never commits fixtures) loads 1,500 synthetic destinations and 10,000 synthetic activities by default, runs representative `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` queries, verifies zero residual rows after rollback and fails if any query exceeds `--max-query-ms` (default 1500):
  ```powershell
  .\.venv\Scripts\python.exe scripts\catalogue_scale_check.py --report reports\scale-check.json
  ```
  Local result: fixture insert `421.6 ms` (locations) and `819.4 ms` (activities); query server execution `0.046-11.397 ms` (slowest filtered search page `11.397 ms`); zero residual rows. On 1,500 rows the planner reasonably chooses sequential scans for some unfiltered map/nearest/facet paths; at 10k–50k rows, re-run this check and review indexes before raising volume. Public reads remain bounded, served with public cache headers/CDN-friendly `Cache-Control` and never load image blobs or timetable dumps.

Optional image maintenance (`--scope` defaults to `base`; use `expansion` or `all` for the 58-city cache or both):

```bash
pip install -r requirements-data.txt
python image_pipeline.py --refresh-cache
python image_pipeline.py --sync-db
python image_pipeline.py --refresh-cache --scope expansion
python image_pipeline.py --sync-db --scope all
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

Open <http://127.0.0.1:3000> (or <http://localhost:3000>). Next.js 16 treats `127.0.0.1` as an extra dev origin, so `allowedDevOrigins` in `frontend/next.config.ts` allowlists it for dev resources/HMR; without that, a dev build opened via `127.0.0.1` stays unhydrated. To configure Supabase Auth redirects, add `http://localhost:3000/auth/callback` (and the production equivalent) to Supabase **Authentication → URL Configuration → Redirect URLs**.

### 5. Run checks

Backend (unit/contract tests use fixtures and need no live database):

```bash
python -m pytest
```

Hosted-PostgreSQL integration tests (opt-in; all writes run inside a transaction that is rolled back and their assertions may take ~45s against the hosted pooler):

```bash
RUN_DATABASE_INTEGRATION_TESTS=1 python -m pytest tests/test_postgres_integration.py
```

PowerShell: `$env:RUN_DATABASE_INTEGRATION_TESTS='1'; .\.venv\Scripts\python.exe -m pytest tests/test_postgres_integration.py`.

Frontend:

```bash
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

Playwright journeys require the API (`:8000`) and frontend (`:3000`) running; install Chromium once with `npx playwright install chromium` (or set `E2E_BROWSER_CHANNEL=chrome` to use system Chrome):

```bash
cd frontend
npm run test:e2e
```

Guest/mobile specs always run. Authenticated specs skip unless `E2E_EMAIL` and `E2E_PASSWORD` point to a confirmed disposable test account; live AI generation skips unless `E2E_TEST_AI=1`. For local Playwright runs, load `SUPABASE_URL`/`SUPABASE_ANON_KEY` into the API process from `.env`, and ensure `NEXT_PUBLIC_*` values are present when building the frontend. `scripts/post_deploy_smoke.py` and CI workflows are documented in [DEPLOY.md](DEPLOY.md).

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
- Responses include `budget`, `recommended_option_id`, `options[]` (cheapest, fastest, mode-only and mode-including alternatives) plus top-level `total_cost`, `travel_route` and `itinerary` for backward compatibility, and `guidance`.
- `guidance.budget` contains `requested`, `recommended` (the highest calculated option cost including premium modes/activities), `surplus = max(0, requested - recommended)` and an optional `note`. The note appears only when `surplus >= max(5000, 10% of recommended)` and points out that the calculated budget is sufficient, with optional ideas for the spare amount (upgraded stays, dining/recreation or a nearby side trip). The selected plan can be cheaper than the recommended amount; the strict requested-budget cap is unchanged.
- `guidance.time` contains `requested_days`, `ideal_days` (sum of destination `ideal_days`), `extra_days = max(0, requested_days - ideal_days)`, an optional `note` when extra days exist, and `nearby_places`. Suggestions are capped at three validated plan-ready `full` destinations within 750 km with coordinates and outbound routes; each carries only catalogue metadata (`name`, `slug`, `state`, `distance_km`, `ideal_days`, `nearest_to`) and no invented costs. Old saved trips remain compatible because the frontend treats `guidance` as optional.
- Planners never return a plan above budget. Insufficient budgets return HTTP 422 with `code: "BUDGET_TOO_LOW"` and `minimum_budget`; the UI offers a one-click retry with that budget. Planning a `standard`/`basic` source or destination returns HTTP 422 `code: "PLANNING_UNAVAILABLE"` with `city`, `coverage_level` and `suggested_destinations`; inspecting data for a `full` profile still returns `DATA_INCOMPLETE` if required fields are missing.

`POST /ai/itinerary` (plus deprecated alias `POST /generate-itinerary`)

Requires `Authorization: Bearer <Supabase access token>`. Body:

```json
{
  "request": {
    "source": "Hyderabad",
    "destinations": ["Chennai", "Rameshwaram", "Ooty"],
    "days": 6,
    "budget": 100000,
    "preference": "any",
    "travel_modes": [],
    "return_to_source": true
  },
  "option_id": "cheapest"
}
```

- `option_id` is optional (defaults to the recommended option); unknown options return `404 OPTION_NOT_FOUND`.
- The API verifies the bearer token with hosted Supabase (`/auth/v1/user`) using `SUPABASE_URL` and `SUPABASE_ANON_KEY`, then recomputes and validates the plan server-side before calling Gemini. It never trusts costs, activities or destinations supplied by a browser.
- Gemini receives only validated route facts and sanitized stored destination descriptions, and must return JSON matching a minimal schema. The server validates city/day alignment, the trusted accommodation, an in-plan subset of planned activities, plain text with no HTML/URLs/prices, and no known out-of-plan catalogue city. Provider output can never add fields, booking links, prices or destinations.
- Response fields: `option_id`, `option_label`, `source_city`, `headline`, `overview`, structured `days[]` (`day`, `city`, `title`, `summary`, `activities`, `tip`, `accommodation`), user-visible `sources[]` (`city`, `label`, URL) from stored destination references, `generated_by: "gemini" | "planner_fallback"`, `cached`, `notice`, `pricing_note`.
- Fallback summaries are rendered when Gemini is unconfigured, quota is exhausted, the provider times out/fails (one retry is attempted for transient 5xx/provider errors), or output is rejected. Fallbacks still show trusted route days, activities/stays and stored source links.
- Successful Gemini guides are cached in memory by model/request/option/context fingerprint for `AI_CACHE_TTL_SECONDS`. Cache hits do not consume quota. Per-user/IP limits return `429 AI_RATE_LIMITED` with JSON `retry_after_seconds` and a `Retry-After` header. `401 AUTH_REQUIRED` includes `WWW-Authenticate: Bearer`.
- Error responses are structured and non-sensitive; provider exception text and tokens are never returned or logged with secrets.

### Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness: `{"status":"ok"}`. |
| `GET /` | API metadata JSON, or `307` redirect to `FRONTEND_URL`. |
| `GET /locations` | Legacy full destination cards with primary image, coordinates, description, public-trip count, and Phase 6A metadata (`region`, `themes`, `coverage_level`, `best_season`, `ideal_days`, `budget_tier`, `last_verified_at`). Retained for compatibility; new clients use the lightweight paginated endpoints below. |
| `GET /catalogue/locations` | Server-side filtered, paginated discovery with `q` (max 80 chars, sanitized prefix full-text search in PostgreSQL), `region`, `theme`, `season`, `budget_tier` (`budget`/`midrange`/`premium`), `max_days` (1-60), `page` (default 1) and `page_size` (default 12, max 50). Returns `{items, page, page_size, total, total_pages}` where items are lightweight `LocationSummary` records (no description, hotel/activity, or image payload). Public cache headers. |
| `GET /catalogue/facets` | Stable filter choices derived in PostgreSQL: `{total, regions, themes, seasons, budget_tiers}`. Cached within the bounded catalogue TTL; public cache headers. |
| `GET /catalogue/suggest` | Top-N lightweight autocomplete: optional `q` (max 80 chars), `limit` (default 12, max 25) and `plan_ready` (default `false`; `true` limits results to `coverage_level = 'full'`). Exact/prefix city-name matches rank first, all words must match, and no heavy detail fields are returned. Public cache headers. |
| `GET /catalogue/map` | Viewport-bounded lightweight markers: required `bbox=min_lon,min_lat,max_lon,max_lat` (validated WGS84 bounds) and `limit` (default 250, max 500). Returns `{items, total, limit, truncated}` ordered with fuller coverage tiers first. Public cache headers. |
| `GET /catalogue/nearest` | Nearest catalogue hub for query `lat`/`lon`, with optional `plan_ready` (default `false`; `true` limits to `full` hubs for planner geolocation) via server-side equirectangular search and no full catalogue in browser. Returns a lightweight destination summary; always `Cache-Control: private, no-store`, including errors. |
| `GET /service-patterns` | Curated indicative service windows, optional filters `from`, `to` (city names) and `mode` (`FLIGHT`/`TRAIN`/`BUS`/`FERRY`); each record includes `pattern_key`, `service_name`, frequency/departure-window fields, `operating_days`, notes, `source_url`, `last_verified_at`, `license_name` and `license_url`. These are planning estimates, not live schedules. |
| `GET /location-info/{name}` | Description, source/licence metadata, attributed images, sourced `highlights`, public trips, `price_checked_at`, Phase 6A/6B location metadata, curated `hotels`, `activities` and `nearby_excursions` with provenance/licences, `details_limited`, `coverage_note`, `pricing_note`, optional `ai_pitch` and `ai_notice`. `include_ai` defaults to `true` and requires a Bearer token; pass `?include_ai=false` for the fast public stored-data response. `standard`/`basic` destinations return empty deep lists with `details_limited: true` and a safe coverage note while still exposing available photos/highlights. The UI always loads `include_ai=false` first and requests an AI note only on an explicit signed-in action. |
| `GET /public-trips` | Published demo editorial trips with ordered stops and highlights. |
| `POST /plan-trip` | Validate and plan comparable transport-aware options; each leg includes matching curated `service_patterns` (empty when none are available) so results can show indicative windows without claiming live availability. Fresh responses include deterministic `guidance` for excess budget and extra days; overview-only cities return `PLANNING_UNAVAILABLE` with nearby plan-ready alternatives. |
| `POST /ai/itinerary` | Auth-gated structured grounded Gemini guide with visible sources, caching, quotas and safe fallback. |
| `POST /generate-itinerary` | Deprecated alias for `/ai/itinerary`; returns the same structured JSON and never raw HTML. |

API responses include security headers (`Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`, HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `X-Permitted-Cross-Domain-Policies`). CORS allows only `GET`, `POST`, `OPTIONS` and the `Accept`, `Authorization`, `Content-Type` headers.

All costs are **indicative INR estimates reviewed on 23 December 2026**, not live quotes. Slugs exposed by API schemas are constrained to URL-safe lowercase hyphenated values (`^[a-z0-9]+(?:-[a-z0-9]+)*$`, max 80), and seed validation enforces the same rule.

## Saved trips and sharing model

- `public.saved_trips`: `user_id` references `auth.users`; owner RLS policies restrict full-row select/insert/update/delete to `auth.uid() = user_id`, while a separate select policy allows public rows (`is_public = true`). Column-level `SELECT` grants exclude `user_id` for both `anon` and `authenticated`, so no API caller can read the owner UUID through the table or REST API.
- `public.shared_trips`: a `security_invoker` view selecting only rows with `is_public = true` and omitting `user_id` (backed by the public-row RLS policy and column grants above). Both anonymous and signed-in visitors can read public rows without inheriting the view owner's privileges.
- Supabase Advisor hardening (`0004_security_advisor_hardening.sql`): `public.rls_auto_enable()` execute is revoked from `PUBLIC`/`anon`/`authenticated` (the `ensure_rls` event trigger still works for owner DDL), and redundant unused indexes were removed while retaining constraint, foreign-key, share-token and owner-listing indexes.
- A saved snapshot includes `{ request, plan, selectedOptionId, startDate }` so trips can be reopened with their selected route option.
- Own trips can toggle private/public, copy the `/shared/<token>` link, export JSON or delete. Shared pages are read-only and offer **Plan your own**.
- Guest save flow stores the pending snapshot in `sessionStorage` before redirecting to sign-in; after login the planner restores it and opens the save dialog.

### Supabase security advisor notes

- **Leaked password protection** is an Auth setting, not a SQL migration: enable **Authentication → Sign In / Providers → Email → Prevent use of leaked passwords** and save. Supabase currently offers this check on Pro plans and above; on the Free plan the advisor warning remains, so use a strong password policy and keep email confirmation enabled. The UI already requires passwords of at least 8 characters.
- **Advisor warnings** can lag behind changes or reflect low local traffic (for example, retained indexes on small tables or the optional password-protection check). Re-run the Security and Performance advisors after applying migrations and reloading the database schema; do not disable RLS to silence a lint warning.

## Data, attribution and limitations

- Map tiles are OpenStreetMap via Leaflet with on-map attribution.
- Destination photos (166 total: 50 across the 25 base locations plus 116 across the 58 expansion cities) come from Wikimedia Commons via its documented API; every image stores author, licence name/URL and source page URL, linked in the UI. Free-licence filtering rejects unknown/restricted media (the one GODL-India candidate was replaced before caching).
- Descriptions are curated summaries with stored source links. Phase 6B hotel/activity/route/excursion detail likewise carries `source_url`, `license_name`/`license_url` and `last_verified_at`; hotel names remain demo stay categories, not specific properties or live room quotes.
- Phase 6A/6B metadata (`themes`, `best_season`, `ideal_days`, `budget_tier`, `avg_food_cost_per_day`, nearby excursions, activity cautions, etc.) is editorial planning guidance reviewed on `last_verified_at`; it is not a live availability, fare, weather or safety guarantee. The 53 standard profiles' season/duration/budget/food values are reviewed planning estimates, not live quotes. Every location/hotel/activity/route/service-pattern/excursion entry carries a public source URL, public licence metadata and verification date (the 25 full-coverage base locations and their enrichment rows, plus the 58 expansion-city profiles and their 174 highlights, are CC BY-SA 4.0 from Wikipedia; each highlight also carries its own source URL). The 102 `service_patterns` describe indicative frequency/time windows rather than live timetables, and no approved live schedule provider is enabled. Non-full destinations never expose unverified deep details; UI and API explain that details are limited instead of inventing schedules, prices, operators or availability.
- Demo public trips are editorial (`is_demo = true`); real saved trips are private until their owner publishes them.
- Budget allocation treats each allocated destination day as one night and does not subtract travel time from requested days.
- Static prices are illustrative estimates, not availability or booking quotes.
- AI guides/notes are optional provider-assisted editorial layers, not booking or safety advice. Output uses structured schemas/plain text components, is grounded in validated plan/data facts and cannot inject markup or links; invalid output falls back to deterministic planner summaries. Stored destination descriptions remain the source of truth.
- Phase 3 live Auth/RLS/share verification passed with real Supabase credentials. Magic-link email delivery should be re-checked on staging with custom SMTP or a real inbox, since the hosted default sender is rate-limited.
- Rate limits and caches/quotas are in-process for this single-instance phase (no Redis); restarting the API clears them, and horizontal scaling would need shared storage in a later phase. Static public GET reads use a bounded 512-key TTL cache (default 300s; private/AI responses excluded) plus CDN-friendly `Cache-Control`, and the 64 KiB request-body cap complements provider/proxy limits.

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

### Phase 4 — Grounded AI and security — Done

- [x] Generate itineraries from validated trip data and retrieved descriptions, with user-visible sources.
- [x] Use structured output rendered as plain React components; reject raw HTML, URLs/prices/out-of-plan destinations and unsanitized DB descriptions rather than injecting HTML.
- [x] Add deterministic fallbacks, timeout/transient retry, daily quotas, TTL caching and per-user/per-IP rate limits.
- [x] Add Supabase bearer auth checks for AI endpoints, security headers on API and Next.js, URL-safe slug validation and non-sensitive error handling.
- [x] Keep Gemini calls server-side with a supported configurable model and minimal schema constraints; live verified guide generation/cache, AI notes, auth gating and browser flows.
- [x] Document environment variables, security model and operational limits.

**Exit criteria:** met — the planner remains useful without Gemini, and AI output cannot introduce markup, prices or destinations inconsistent with the calculated plan.

### Phase 5 — Quality, deployment and operations — Quality/ops code locally verified; public rollout pending provider credentials

- [x] Add opt-in hosted PostgreSQL integration tests, Vitest frontend component/unit tests and Playwright guest/mobile/authenticated journeys.
- [x] Add GitHub Actions checks for backend tests, frontend typecheck/lint/tests/build, optional transactional database integration and browser e2e; add a post-CI Deploy workflow and scheduled/manual Smoke workflow.
- [x] Add structured JSON request logs with request IDs, `/health` liveness, `/ready` database readiness and safe error handling.
- [x] Add deploy configuration and runbooks (`render.yaml`, Vercel CLI steps, separate secrets/CORS/backups/migrations/index-policy audit/monitoring docs) and `scripts/post_deploy_smoke.py` supporting signup or sign-in, planning, saving, public sharing, owner RLS, cleanup, Gemini checks and `--expect-fallback`.
- [x] Locally verify backend/frontend tests, hosted-PostgreSQL integration tests, Playwright journeys, live smoke with Gemini and live smoke with AI fallback; confirm hosted database remains clean afterward.
- [ ] Configure hosted staging/production provider projects with separated secrets, SMTP, backups and real CORS domains. Existing PostgreSQL migrations already include RLS policies and indexes; repository runbooks are complete, but Vercel/Render accounts or tokens are not available here.
- [ ] Deploy frontend and backend separately and record public runtime URLs/screenshots. Deployment workflow is ready but requires `VERCEL_*` and `RENDER_DEPLOY_HOOK_URL` repository secrets.
- [ ] Run the post-deploy smoke script against the public URLs (including staging signup/SMTP and `--expect-fallback`), activate external uptime monitoring and update this file with runtime URLs/screenshots. Free-tier limitations, local smoke evidence and operational notes are documented now.

**Exit criteria:** not yet met publicly — quality gates, hosted-DB integration verification, deploy automation and smoke checks are implemented and verified locally, but no public URL exists until hosting provider credentials/accounts are supplied and the deploy workflow runs against real URLs.

### Phase 6 — Catalogue depth, discovery, service patterns and scale

#### Phase 6A — Catalogue depth schema and enrichment pipeline — Done (hosted database applied)

- [x] Add `0005_catalogue_depth.sql`: location metadata and provenance columns, hotel/activity/route detail and verification columns, `service_patterns` and `nearby_excursions` tables, constraints, `updated_at` triggers and read-only RLS/grant policies.
- [x] Add versioned `supabase/seed/catalogue_enrichment.json` with profiles for all 20 destinations and strict validation of references, metadata, source URLs and verification dates; keep schedule/place arrays empty until verified content is available.
- [x] Extend `seed_db.py` to upsert enrichment fields, resolve nearest hubs, and seed hotel/activity/route details, service patterns and nearby excursions idempotently without deleting user data.
- [x] Expose new location metadata through repository/API/TypeScript contracts; add unit, API, repository and hosted transactional integration tests; apply migration and seed to hosted Supabase.
- [x] **6B — Curated depth and niche places — Done (hosted database seeded):** enrich existing destinations with verified stay/activity/route detail, nearby escapes coverage for all hubs, and add Hampi, Karaikudi, Orchha, Bhubaneswar and Guwahati with sources, routes, stays, activities and attributed Commons images; surface the depth in `/location-info` and the destination panel.
- [x] **6C — Discovery UX — Done (local):** add region/theme/season/budget filters, search improvements and paginated catalogue APIs with stable facets and validated page sizes.
- [x] **6D — Curated service patterns — Done (hosted seeded and locally verified):** add 102 provenance-checked indicative flight/train/bus/ferry frequency and time-window patterns, expose `/service-patterns`, attach them to planned legs and render safe collapsible disclosures in results.
- [ ] **6D — Approved live schedule provider — Pending external approval:** no provider API credentials, approved free-tier terms or reliable India-wide schedule coverage were available to evaluate/integrate live in this environment; see the evaluation note below. Static indicative patterns and fallbacks work without live calls.
- [x] **6E — Scale hardening — Done (local):** add bounded TTL caching and public Cache-Control headers for static public reads, a 64 KiB request-body limit preserving security headers/logging, bounded query/pagination limits, cache/config/API tests and an index review (existing indexes suffice; no new migration needed).

#### Live schedule provider evaluation (Phase 6D status)

- **Decision:** do not make live schedule calls or advertise real-time availability. No approved provider account/API key, free-tier quota/terms or validated India-wide train/flight/bus coverage was available in this environment, and scraping IRCTC/RedBus/aggregators is prohibited.
- **Current behaviour:** 102 curated indicative windows provide transparent planning guidance with explicit approximation notes, provenance links and verification dates; `/plan-trip` attaches them when known and silently degrades (logged, no secret leakage) if enrichment is unavailable.
- **Integration requirements if approved later:** server-side credential storage only; provider-backed adapter with strict timeouts, bounded TTL caching, per-user/IP rate limits and quotas, schema validation/normalization, safe error messages/URLs, explicit freshness metadata and deterministic fallback to curated patterns. Keep free-tier limits intact and never expose provider keys or scrape unauthorized sources.

### Phase 7 - Catalogue and map scale plan (7A–7D implemented and locally verified; hosted rollout pending)

**Capacity target and current boundary:** the current hosted catalogue and UI comfortably support roughly 100-250 rich destinations (currently 83 destinations: 30 full profiles with 298 routes, 60 hotels, 120 activities, 50 base images, 102 indicative service patterns and 60 nearby excursions, plus 53 standard city profiles with curated core fields, reviewed season/duration/budget/food planning metadata and sourced highlights; 174 sourced highlights and 166 licensed images overall). The Phase 7 target is roughly 1,000-2,000 curated India destinations plus 10,000-50,000 POIs/activities on free-tier infrastructure, with safe fallbacks and no fabricated coverage. The expanded 83-city catalogue is sufficient for broad discovery and curated planning across the full-coverage network, while standard profiles remain honest about limited details rather than claiming India-wide production booking coverage. No live schedule provider is enabled.

**Phase 7A - PostgreSQL catalogue discovery (Done locally; migration 0006 applied to hosted Supabase):**
- [x] Move catalogue search, filter, facet, sort and pagination work into PostgreSQL instead of loading every full `LocationCard` into API/browser memory. Add `0006_catalogue_scale.sql` with a fixed-`search_path` immutable `location_search_vector(...)` helper, GIN full-text prefix index over curated metadata (`name`, `slug`, `state`, `region`, `description`, `best_season`, `budget_tier`, `themes`) and targeted region/budget/season/ideal-days/themes/coordinate indexes.
- [x] Add lightweight `LocationSummary` DTOs and repository methods plus `/catalogue/suggest` (top-N autocomplete with exact/prefix ranking), `/catalogue/map` (validated viewport `bbox` markers, bounded limit, coverage-tier priority and truncation metadata) and `/catalogue/nearest` (server-side nearest-hub lookup with `private, no-store` including errors).
- [x] Keep public cache headers for public catalogue reads; keep authenticated, AI and geolocation-derived nearest responses `private, no-store`; retain all validation, safe errors and provenance fields (`source_url`, `last_verified_at`) in records.

**Phase 7B - Lazy details and scalable map/list loading (Done locally):**
- [x] Keep full hotels/activities/excursions/images/description in `/location-info` and load them lazily: destination panels request them on open, while the landing page requests at most its six fixed spotlight destinations. Discovery cards, picker suggestions and map markers render summaries only, and no planner/map component calls legacy `/locations`.
- [x] Drive map markers from viewport bounds (`TripMap` reports `moveend` bounds; planner and trip viewer debounce and fetch `/catalogue/map`) with bounded results and selected-place pinning for responsive detail panels. Preserve route lines/polylines from the calculated plan.
- [x] Replace picker's in-memory catalogue list with debounced server suggestions while keeping the scrollable list, outside-press/Escape close behavior and full selection handling. Resolve typed starting cities and browser geolocation through `/catalogue/nearest` instead of shipping all destinations to the browser.

**Phase 7C/7D - Content scale and coverage tiers (Done locally; migration 0007 applied to hosted Supabase):**
- [x] Add chunked validated JSONL/CSV ingestion (`scripts/ingest_catalogue.py`) with 32 KiB row limits, 1–1000 row chunks (dry-run default, idempotent upserts with `--apply`), strict schema/forbidden-field checks, reference checks against the database plus same import, mandatory public provenance/licence/`last_verified_at`, stable keys, full-coverage-only deep rows, indicative service-pattern notes, safe error reports and no blob/timetable-dump storage. No scraping or live provider calls.
- [x] Enforce `full`/`standard`/`basic` coverage tiers in schema, seed validation, repository and API: migration `0007` adds mandatory public licence fields (existing Wikipedia-derived rows backfilled as CC BY-SA 4.0), paired route provenance/licence constraints, full-coverage-only hotel/activity/excursion triggers and downgrade guards; non-full `/location-info` returns empty deep lists, `details_limited: true` and `coverage_note`; `DestinationPanel` shows a clear limited-details notice and hides stale deep payloads. The 102 service patterns remain clearly labelled indicative planning windows.
- [x] Keep public catalogue cache headers and private/no-store auth/AI/nearest behavior; add per-read caching/CDN guidance in README/DEPLOY, a rolled-back synthetic 1k–2k destination/10k+ activity EXPLAIN scale check (`scripts/catalogue_scale_check.py`; 1,500/10,000 fixtures, slowest query `11.397 ms`, zero residuals), and bounded server-side pagination/summaries so long discovery lists never require heavy catalogue downloads. Free-tier constraints and Supabase Pro-only features remain out of scope.

**Phase 7 standard-city enrichment (Done; migration 0008 applied to hosted Supabase):**
- [x] Added additive migration `0008_catalogue_highlights.sql` with a bounded jsonb `highlights` column (array, at most 6 items). Extended the ingestion schema with strict nested highlight validation and JSONB upserts; every highlight carries its own public source URL and inherits the location's licence/provenance metadata.
- [x] Populated all 58 expansion cities with 3 sourced highlights each (174 total) and 2 licensed Wikimedia Commons images each (116 total, static cache in `supabase/seed/catalogue_expansion/location_images.json`), initially keeping them `standard` so hotels/activities/excursions remained hidden. `/location-info` and `DestinationPanel` expose the highlights as "Places to explore" with safe external links alongside the existing limited-details notice. Five pilot cities were later promoted to `full` (see below) while retaining their sourced highlights and images.

**Five-city pilot and recommendations (Done; hosted applied 2026-12-27):**
- [x] Applied the 67-row `supabase/seed/catalogue_pilot/` bundle (Amritsar, Varanasi, Udaipur, Jodhpur, Rishikesh): full profiles with verified season/duration/budget/food estimates, 10 generic stay categories, 20 activities, 22 directed hub route links and 10 nearby excursions, all with Wikipedia/CC BY-SA 4.0 provenance; Rishikesh highlights carry bridge-closure caveats. Reconciled the five full rows into `supabase/seed/catalogue_expansion/locations.jsonl` so canonical expansion reruns preserve them; hosted catalogue is now 30 `full` + 53 `standard`.
- [x] Exposed `slug` and `avg_food_cost_per_day` in `/location-info` and catalogue summary/card DTOs; `DestinationPanel` shows best season, ideal stay, budget style and food/day estimate (with an honest not-yet-verified message for limited profiles). Discovery cards surface season/days/food where available.
- [x] Added public cached `GET /catalogue/locations/{slug}/recommendations` (`location`, `nearby`, `similar`; limit 1–8 default 4; public cache headers on success, private/no-store errors, 404 for unknown slugs) using haversine distance for nearby and shared themes/activity tags for similar. Destination inspection renders "Recommended places" with Nearby and Similar sections, distance/tag reasons, loading/error/retry/empty states and click-to-inspect wiring. Tests cover repository SQL, API contract/cache/404, ingestion reconciliation and frontend rendering/callback.

**Planning metadata coverage for standard profiles (Done; hosted applied 2026-12-29):**
- [x] Reviewed and applied `best_season`, `ideal_days`, `budget_tier` and `avg_food_cost_per_day` for all 53 `standard` profiles in `supabase/seed/catalogue_expansion/locations.jsonl` without changing their `standard` tier or adding unsupported deep rows. Hosted verification confirms 83/83 locations now have complete non-null planning metadata and coordinates; standard profiles retain their Wikipedia/CC BY-SA 4.0 source URLs, highlights, licensed photos and `last_verified_at: 2026-12-29`. A live coverage check confirmed all 83/83 slugs return both nearby and similar recommendation results. See [reports/catalogue_metadata_review.md](reports/catalogue_metadata_review.md) for the table and methodology.

**Planner coverage guardrails and budget/time guidance (Done; local, 2026-12-29):**
- [x] Require `coverage_level = 'full'` for every source and destination before planning. Overview-only cities return `PLANNING_UNAVAILABLE` (city, coverage level, up to three nearby validated full alternatives using catalogue metadata only) while remaining browsable; missing required data on a `full` profile still returns `DATA_INCOMPLETE`.
- [x] Added `/catalogue/suggest?plan_ready=true` and `/catalogue/nearest?plan_ready=true` filters; planner autocomplete and geolocation use plan-ready results, destination panels show an overview-only notice with planning/add actions disabled, and discovery browsing stays unfiltered.
- [x] Added always-present fresh-plan `guidance`: the recommended budget is the highest calculated option cost with surplus notes at `max(5000, 10%)`, and duration guidance uses summed destination `ideal_days`, extra-day notes, extra budget implications and up to three plan-ready nearby places within 750 km. No migration, live provider, invented prices or unsupported deep data was added.
- [x] Updated backend/frontend tests, README/DEPLOY notes and post-deploy smoke assertions. Local checks: backend `194 passed, 6 skipped`; frontend `35 passed`; typecheck/lint/build pass. Hosted integration and live smoke remain opt-in/pending provider configuration.

**Phase 7E - Verification and operations (local checks done; public/hosted rollout pending):**
- [x] Extend unit/repository/API/integration tests for lightweight payloads, plan-ready suggestion/nearest filtering, planning coverage errors/guidance, suggestion ranking/limits, bbox validation/viewport markers, nearest privacy headers, public cache headers, destination recommendations, pilot metadata/cost visibility, index/function privilege checks, licence/tier constraints, full-coverage triggers, downgrade guards, chunked ingestion idempotency/rollback, validated expansion/pilot data and highlights/images. Current checks: backend `194 passed, 6 skipped`, hosted integration `6 passed` (last hosted run before planner guardrail changes; no schema migration needed), frontend `35 passed`, typecheck/lint/build pass, rolled-back scale check passed; local guest smoke passed all 26 guest checks (authenticated journey skipped without credentials).
- [ ] Re-run hosted integration tests, scheduled smoke and browser journeys after deploying Phase 7 code and after loading larger curated chunks; record capacity metrics and any provider credentials/limits. Public Vercel/Render rollout remains blocked by missing provider secrets, and authenticated hosted smoke/magic-link click-through and live-provider integration remain constrained as documented in [DEPLOY.md](DEPLOY.md).

## Original brief

The initial product idea and notes are preserved in [info.txt](info.txt).
