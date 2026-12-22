import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from google import genai
from neo4j import GraphDatabase

from config import ConfigError, get_settings, parse_cors_origins, parse_port
from planner.errors import PlanningError
from planner.repository import Neo4jPlanningRepository
from planner.schemas import TripPlanResponse, TripRequest
from planner.service import build_trip_plan


logger = logging.getLogger(__name__)

app = FastAPI()

# CORS: restrict in production via CORS_ORIGINS env var (comma-separated), default allows all.
# Browsers reject credentialed wildcard CORS, so credentials stay off when origins are wildcarded.
allow_origins = parse_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=allow_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ConfigError)
async def config_error_handler(_request: Request, exc: ConfigError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(PlanningError)
async def planning_error_handler(_request: Request, exc: PlanningError):
    return JSONResponse(status_code=exc.status_code, content=exc.to_payload())


@app.get("/")
async def serve_index():
    return FileResponse(Path(__file__).resolve().parent / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@lru_cache(maxsize=1)
def get_driver():
    """Create the Neo4j driver lazily so the app can boot for health checks and tests."""
    settings = get_settings()
    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )


def get_planning_repository() -> Neo4jPlanningRepository:
    return Neo4jPlanningRepository(get_driver())


@app.post("/plan-trip", response_model=TripPlanResponse)
def plan_trip(req: TripRequest):
    try:
        data = get_planning_repository().load_snapshot()
        return build_trip_plan(req, data)
    except (HTTPException, ConfigError, PlanningError):
        raise
    except Exception:
        logger.exception("Unexpected error while planning a trip")
        raise HTTPException(
            status_code=500,
            detail="Unable to build a trip plan right now.",
        )


@app.get("/location-info/{location_name}")
def get_location_info(location_name: str):
    # Fetch description directly from Neo4j (Chroma is not used at runtime).
    query = "MATCH (l:Location {name: $name}) RETURN l.description AS desc"
    with get_driver().session() as session:
        record = session.run(query, name=location_name).single()
        context = record["desc"] if record and record["desc"] else "No specific data found."

    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        try:
            client = genai.Client(api_key=api_key)
            prompt = f"Based on this: '{context}', write a 2-sentence exciting travel pitch for {location_name}."
            response = client.models.generate_content(model="gemini-1.5-flash", contents=prompt)
            ai_description = response.text
        except Exception as e:
            ai_description = f"Error connecting to Gemini: {str(e)}"
    else:
        ai_description = f"✨ {context}"

    return {
        "name": location_name,
        "description": ai_description,
        "image_url": f"https://picsum.photos/seed/{location_name}/400/250",
    }


@app.post("/generate-itinerary")
def generate_itinerary(plan: dict):
    api_key = os.getenv("GEMINI_API_KEY")

    prompt = f"Act as an expert travel agent. I have a planned trip with a budget of Rs {plan.get('total_cost')}.\n"
    prompt += "Here is the transit route:\n"
    for leg in plan.get("travel_route", {}).get("legs", []):
        prompt += f"- {leg['from']} to {leg['to']} via {leg['mode']} (Takes {leg['time_mins']} mins)\n"

    prompt += "\nHere is the city breakdown:\n"
    for city in plan.get("itinerary", []):
        act_names = [a["name"] for a in city["activities"]]
        acts = ", ".join(act_names) if act_names else "Relaxation and local sightseeing"
        prompt += (
            f"- {city['city']} for {city['days']} days. Hotel: "
            f"{city['accommodation']['name']}. Planned Activities: {acts}.\n"
        )

    prompt += (
        "\nWrite a detailed, engaging Day-by-Day itinerary. Include realistic times "
        "(e.g., 'Morning', 'Afternoon'). Format the output using clean HTML "
        "(e.g., <h3>Day 1</h3>, <ul><li>...</li></ul>). Do not use markdown backticks, "
        "just return raw HTML."
    )

    if api_key:
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(model="gemini-1.5-flash", contents=prompt)
            html_text = response.text.replace("```html", "").replace("```", "").strip()
            return {"html_itinerary": html_text}
        except Exception as e:
            return {"html_itinerary": f"<p style='color:red;'>Error connecting to Gemini: {str(e)}</p>"}
    else:
        return {"html_itinerary": "<p>Please add GEMINI_API_KEY to your .env file.</p>"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=parse_port())
