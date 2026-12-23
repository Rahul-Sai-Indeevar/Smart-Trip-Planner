import logging
import os

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from google import genai

from config import (
    DEFAULT_GEMINI_MODEL,
    ConfigError,
    get_settings,
    parse_cors_origins,
    parse_port,
)
from planner.content import PRICING_NOTE
from planner.domain import LocationCard, LocationDetails, LocationImage, PublicTrip
from planner.errors import CityNotFoundError, PlanningError
from planner.repository import PostgresPlanningRepository
from planner.schemas import (
    LocationCardOut,
    LocationImageOut,
    LocationInfoResponse,
    PublicTripOut,
    PublicTripStopOut,
    TripPlanResponse,
    TripRequest,
)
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
async def root():
    frontend_url = os.getenv("FRONTEND_URL", "").strip()
    if frontend_url:
        return RedirectResponse(url=frontend_url, status_code=307)
    return {
        "service": "Smart Trip Planner API",
        "status": "ok",
        "docs": "/docs",
        "frontend": "http://localhost:3000",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


def get_planning_repository() -> PostgresPlanningRepository:
    return PostgresPlanningRepository(get_settings().database_url)


def _image_out(image: LocationImage) -> LocationImageOut:
    return LocationImageOut(
        file_title=image.file_title,
        url=image.url,
        thumb_url=image.thumb_url,
        width=image.width,
        height=image.height,
        alt_text=image.alt_text,
        caption=image.caption,
        author=image.author,
        license_name=image.license_name,
        license_url=image.license_url,
        source_page_url=image.source_page_url,
        attribution=image.attribution,
        is_primary=image.is_primary,
        sort_order=image.sort_order,
    )


def _public_trip_out(trip: PublicTrip) -> PublicTripOut:
    return PublicTripOut(
        slug=trip.slug,
        title=trip.title,
        author_name=trip.author_name,
        summary=trip.summary,
        days=trip.days,
        budget_inr=trip.budget_inr,
        travel_modes=list(trip.travel_modes),
        is_demo=trip.is_demo,
        stops=[
            PublicTripStopOut(
                city=stop.city,
                days=stop.days,
                highlights=list(stop.highlights),
            )
            for stop in trip.stops
        ],
    )


def _location_card_out(card: LocationCard) -> LocationCardOut:
    return LocationCardOut(
        name=card.name,
        slug=card.slug,
        state=card.state,
        lat=card.lat,
        lon=card.lon,
        description=card.description,
        currency=card.currency,
        price_checked_at=card.price_checked_at,
        primary_image=_image_out(card.primary_image) if card.primary_image else None,
        public_trip_count=card.public_trip_count,
    )


def _location_info_out(
    details: LocationDetails,
    ai_pitch: str | None = None,
) -> LocationInfoResponse:
    primary = details.primary_image
    image_url = (primary.thumb_url or primary.url) if primary else None
    return LocationInfoResponse(
        name=details.name,
        state=details.state,
        description=details.description or "No description is available yet.",
        source_url=details.source_url,
        currency=details.currency,
        price_checked_at=details.price_checked_at,
        images=[_image_out(image) for image in details.images],
        image_url=image_url,
        ai_pitch=ai_pitch,
        public_trips=[_public_trip_out(trip) for trip in details.public_trips],
        pricing_note=PRICING_NOTE,
    )


def _configured_gemini_model() -> str:
    return (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL


def _generate_location_note(details: LocationDetails) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or not details.description:
        return None
    try:
        client = genai.Client(api_key=api_key)
        prompt = (
            f"Write a concise two-sentence travel note for a destination panel about "
            f"{details.name} in {details.state or 'India'}. Use only these facts and "
            "do not add prices, timings, schedules or safety claims:\n"
            f"{details.description}"
        )
        response = client.models.generate_content(
            model=_configured_gemini_model(),
            contents=prompt,
        )
        text = getattr(response, "text", None)
        return text.strip() if isinstance(text, str) and text.strip() else None
    except Exception:
        logger.warning("Gemini location note failed for %s", details.name, exc_info=True)
        return None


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


@app.get("/locations", response_model=list[LocationCardOut])
def list_locations():
    try:
        cards = get_planning_repository().list_location_cards()
    except ConfigError:
        raise
    except Exception:
        logger.exception("Unexpected error while listing locations")
        raise HTTPException(
            status_code=500,
            detail="Unable to load destinations right now.",
        )
    return [_location_card_out(card) for card in cards]


@app.get("/public-trips", response_model=list[PublicTripOut])
def list_public_trips():
    try:
        trips = get_planning_repository().list_public_trips()
    except ConfigError:
        raise
    except Exception:
        logger.exception("Unexpected error while listing public trips")
        raise HTTPException(
            status_code=500,
            detail="Unable to load public trips right now.",
        )
    return [_public_trip_out(trip) for trip in trips]


@app.get("/location-info/{location_name}", response_model=LocationInfoResponse)
def get_location_info(
    location_name: str,
    include_ai: bool = Query(
        default=True,
        description="Generate an optional Gemini travel note. Set false for a fast panel load.",
    ),
):
    try:
        details = get_planning_repository().get_location_details(location_name)
    except ConfigError:
        raise
    except Exception:
        logger.exception("Unexpected error while loading location info")
        raise HTTPException(
            status_code=500,
            detail="Unable to load location information right now.",
        )
    if details is None:
        raise CityNotFoundError([location_name])
    ai_pitch = _generate_location_note(details) if include_ai else None
    return _location_info_out(details, ai_pitch)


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
            response = client.models.generate_content(
                model=_configured_gemini_model(),
                contents=prompt,
            )
            html_text = response.text.replace("```html", "").replace("```", "").strip()
            return {"html_itinerary": html_text}
        except Exception:
            logger.exception("Gemini itinerary generation failed")
            return {
                "html_itinerary": (
                    "<p style='color:#e74c3c;'>The AI itinerary is unavailable right now. "
                    "Please try again later.</p>"
                )
            }
    else:
        return {"html_itinerary": "<p>Please add GEMINI_API_KEY to your .env file.</p>"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=parse_port())
