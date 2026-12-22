# Deployment Guide

Your Smart Trip Planner is now ready to deploy as a single FastAPI service that serves both the backend API and the frontend UI.

## What changed

| File | Change |
|------|--------|
| `main.py` | Serves `index.html` at `/`, added `/health` endpoint, CORS now driven by `CORS_ORIGINS` env var, Uvicorn reads `PORT` from environment |
| `index.html` | API fetch calls use relative paths (`/plan-trip`, `/location-info/`, `/generate-itinerary`) instead of hardcoded `http://127.0.0.1:8000` |
| `Procfile` | Tells platforms like Render/Railway how to start the app |
| `.env.example` | Template for environment variables (your real `.env` stays gitignored) |

## Databases (already cloud-ready)

- **Neo4j:** You're already using Neo4j AuraDB (cloud). Just move the credentials from your local `.env` into the platform's environment variables.
- **ChromaDB:** Removed from the running app (it was local-only and unused by `main.py`). If you want vector search later, migrate to a managed vector DB.
- **Gemini API:** Add `GEMINI_API_KEY` to the platform environment variables.

## Option A — Render (recommended, simplest)

1. Push your code to a GitHub repository (make sure `.env` is in `.gitignore` — it already is).
2. In Render, create a **Web Service** and connect your repo.
3. Set these values:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT` (or let the Procfile handle it)
4. Add **Environment Variables** in the Render dashboard:
   - `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` (your AuraDB creds)
   - `GEMINI_API_KEY`
   - `CORS_ORIGINS=https://your-app.onrender.com` (optional, restricts CORS to your domain)
5. Deploy. Render will assign a URL like `https://your-app.onrender.com`.

## Option B — Railway

1. Connect your GitHub repo to Railway.
2. Add the same environment variables listed above.
3. Railway auto-detects the `Procfile` and deploys.

## Seed the cloud database

Once deployed, run the seed scripts against your AuraDB instance (from your local machine or a shell on the platform):

```bash
pip install -r requirements.txt
python seed_db.py
python data_pipeline.py   # optional: adds more cities + Wikipedia scraping
```

If you still want ChromaDB RAG data, run `python seed_rag.py` locally (it writes to `./chroma_db`), but note `main.py` currently reads city descriptions from Neo4j, not ChromaDB.

## Test it

1. Open your deployed URL (e.g., `https://your-app.onrender.com`).
2. Fill in source, destinations, days, budget, and preference.
3. Click **Plan My Trip** — the frontend now calls your deployed backend via relative paths.
4. Click a map marker to test the location-info endpoint.
5. Click **Generate AI Day-by-Day Itinerary** to test Gemini integration.

## Troubleshooting

- **CORS errors:** Set `CORS_ORIGINS=https://your-deployed-domain.com` in platform env vars, or leave it `*` during testing.
- **500 on `/plan-trip`:** Verify Neo4j credentials are set and the AuraDB instance is running; check that you've seeded the database.
- **AI itinerary errors:** Verify `GEMINI_API_KEY` is set on the platform.
