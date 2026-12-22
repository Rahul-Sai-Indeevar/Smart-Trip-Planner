# Deployment Guide

Smart Trip Planner is prepared to run as a single FastAPI service that serves both the backend API and the current frontend. The setup below is documented and ready to try, but it has **not yet been deployed or verified on a hosting provider**.

For the target production architecture (Next.js on Vercel, FastAPI on Render/Railway, Neo4j Aura and Supabase), see [README.md](README.md).

## What is prepared

| File | Purpose |
|---|---|
| `main.py` | Serves `index.html` at `/`, exposes `/health`, reads CORS and port settings from the environment, and creates the Neo4j driver lazily. |
| `config.py` | Loads `.env` and validates `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, optional Gemini key, `PORT` and `CORS_ORIGINS`. |
| `index.html` | Calls the API with relative URLs (`/plan-trip`, `/location-info/`, `/generate-itinerary`). |
| `requirements.txt` / `requirements-dev.txt` / `requirements-data.txt` | Pinned runtime, test and data-pipeline dependencies. |
| `.env.example` | Template for environment variables; the real `.env` is gitignored. |
| `.python-version` | Records the verified Python version (3.13.3). |
| `Procfile` | Starts Uvicorn with the platform-assigned `$PORT`. |

## Databases and external services

- **Neo4j:** Use a local instance or Neo4j AuraDB. Move the credentials into the hosting platform's environment variables.
- **ChromaDB:** Not used by the running application. It is only created by the optional local `seed_rag.py` script.
- **Gemini:** Optional. Add `GEMINI_API_KEY` to enable AI descriptions and itineraries; without it, the app falls back to stored text or a setup message.

## Option A — Render (recommended for the single-service prototype)

1. Push the code to GitHub (confirm `.env` is not tracked).
2. In Render, create a **Web Service** and connect the repository.
3. Use:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT` (or let the `Procfile` handle it)
4. Add environment variables in the Render dashboard:
   - `NEO4J_URI`
   - `NEO4J_USER`
   - `NEO4J_PASSWORD`
   - `GEMINI_API_KEY` (optional)
   - `CORS_ORIGINS=https://your-app.onrender.com` (recommended in production; `*` is for local testing)
5. Deploy. Render provides a URL such as `https://your-app.onrender.com`.

Free instances may sleep after inactivity, so the first request can be slow.

## Option B — Railway

1. Connect the GitHub repository to Railway.
2. Add the same environment variables listed above.
3. Railway can auto-detect the `Procfile`; otherwise set the start command to `uvicorn main:app --host 0.0.0.0 --port $PORT`.

## Seed the cloud database

Run seed scripts from your machine with a `.env` pointing at the target Neo4j instance.

```bash
pip install -r requirements.txt
python config.py
python seed_db.py
```

> **Warning:** `seed_db.py` clears all nodes and relationships in the configured Neo4j database before inserting demo data. Use it only with a demo/empty database, never against data you want to keep.

Optional enrichment needs the data dependencies and internet access:

```bash
pip install -r requirements-data.txt
python data_pipeline.py   # adds more cities, placeholder hotels/activities and routes
```

Current scripts are prototype tools: `data_pipeline.py` does not persist Wikipedia descriptions, and `seed_rag.py` only writes local Chroma data that the app does not query.

## Verify a deployment

1. Locally run `python config.py` and `python -m pytest` (48 routing, budget, API and configuration tests).
2. Open the deployed URL.
3. Fill in source, destinations, days, budget and preference, then click **Plan My Trip**.
4. Confirm the response returns a plan in optimized order, a return leg to the source, and a total at or below the budget.
5. Click a route marker to test location information.
6. Click **Generate AI Day-by-Day Itinerary** to test Gemini integration.
7. Confirm `/health` returns `{"status":"ok"}`.

## Troubleshooting

- **503 with a configuration message:** one or more `NEO4J_*` variables are missing or invalid. Compare the platform environment variables with `.env.example`.
- **CORS errors:** set `CORS_ORIGINS` to the deployed frontend origin (comma-separated for multiple origins), or leave it as `*` only during testing.
- **404 `CITY_NOT_FOUND` or `NO_ROUTE`:** verify the seeded city names and transport edges, or relax `travel_modes`.
- **422 `DATA_INCOMPLETE`:** the response names the city and missing field (coordinates, food cost or accommodation). Seed complete planning data for every destination.
- **422 `BUDGET_TOO_LOW`:** the response includes `minimum_budget`; increase the budget or reduce days/destinations. No over-budget plan is returned.
- **500 on `/plan-trip`:** the response deliberately omits internals. Check the platform logs; the underlying error is logged as `Unexpected error while planning a trip`. Verify the Neo4j instance is reachable and seeded.
- **AI itinerary errors:** verify `GEMINI_API_KEY` is set and the configured Gemini model is available to your account.
- **Health endpoint fails to start:** run `python config.py` locally with the same variables to see which setting is invalid.
