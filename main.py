import json
import logging
import math
import os
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from config import (
    ConfigError,
    get_catalogue_settings,
    get_settings,
    parse_cors_origins,
    parse_port,
)
from planner.ai import generate_itinerary_guide, generate_location_note
from planner.auth import AuthenticatedUser, verify_bearer_token
from planner.cache import TTLCache
from planner.catalogue import (
    DEFAULT_CATALOGUE_PAGE_SIZE,
    DEFAULT_MAP_MARKER_LIMIT,
    DEFAULT_RECOMMENDATION_LIMIT,
    DEFAULT_SUGGEST_LIMIT,
    MAX_CATALOGUE_PAGE_SIZE,
    MAX_MAP_MARKER_LIMIT,
    MAX_RECOMMENDATION_LIMIT,
    MAX_SUGGEST_LIMIT,
    coverage_details_limited,
    coverage_notice,
    normalize_coverage_level,
    parse_bbox,
)
from planner.content import PRICING_NOTE
from planner.domain import (
    CatalogueRecommendations,
    LocationCard,
    LocationDetails,
    LocationImage,
    LocationRecommendation,
    LocationSummary,
    PublicTrip,
    ServicePattern,
)
from planner.errors import (
    AuthenticationError,
    CityNotFoundError,
    OptionNotFoundError,
    PlanningError,
)
from planner.repository import PostgresPlanningRepository
from planner.schemas import (
    ActivityDetailOut,
    AiItineraryRequest,
    AiItineraryResponse,
    CatalogueFacetsOut,
    CatalogueMapOut,
    CataloguePageOut,
    CatalogueRecommendationsOut,
    HotelDetailOut,
    LocationCardOut,
    LocationHighlightOut,
    LocationImageOut,
    LocationInfoResponse,
    LocationSummaryOut,
    NearbyExcursionOut,
    PublicTripOut,
    PublicTripStopOut,
    RecommendedLocationOut,
    ServicePatternOut,
    TransportMode,
    TripPlanResponse,
    TripRequest,
)
from planner.service import build_trip_plan


logger = logging.getLogger(__name__)
access_logger = logging.getLogger("stp.access")
access_logger.setLevel(logging.INFO)
if not logging.getLogger().handlers and not access_logger.handlers:
    # Standalone runs (python main.py / uvicorn) do not configure the root
    # logger. Emit JSON lines directly so access events are never dropped.
    _access_handler = logging.StreamHandler()
    _access_handler.setFormatter(logging.Formatter("%(message)s"))
    access_logger.addHandler(_access_handler)

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
MAX_REQUEST_BODY_BYTES = 64 * 1024
CATALOGUE_CACHE_MAX_ENTRIES = 512
_catalogue_cache = TTLCache(max_entries=CATALOGUE_CACHE_MAX_ENTRIES)


def reset_catalogue_runtime_state() -> None:
    """Clear in-process catalogue cache (used by tests and graceful restarts)."""
    _catalogue_cache.clear()


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(self), camera=(), microphone=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Permitted-Cross-Domain-Policies": "none",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
}

app = FastAPI()

# CORS: restrict in production via CORS_ORIGINS env var (comma-separated), default allows all.
# Browsers reject credentialed wildcard CORS, so credentials stay off when origins are wildcarded.
allow_origins = parse_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=allow_origins != ["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type"],
)


@app.middleware("http")
async def enforce_request_body_limit(request: Request, call_next):
    """Reject oversized JSON/form bodies before parsing or route work."""
    if request.method in {"POST", "PUT", "PATCH"}:
        raw_length = request.headers.get("content-length", "").strip()
        if raw_length:
            try:
                declared_length = int(raw_length)
            except ValueError:
                declared_length = -1
            if declared_length > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request body is too large."},
                )
    return await call_next(request)


@app.middleware("http")
async def add_request_logging_and_id(request: Request, call_next):
    supplied_id = request.headers.get("x-request-id", "").strip()
    request_id = (
        supplied_id if REQUEST_ID_PATTERN.fullmatch(supplied_id) else uuid.uuid4().hex
    )
    request.state.request_id = request_id
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
    except Exception:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        access_logger.info(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "level": "info",
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": 500,
                    "duration_ms": duration_ms,
                },
                separators=(",", ":"),
            )
        )
        raise
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    access_logger.info(
        json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "info",
                "event": "http_request",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": status_code,
                "duration_ms": duration_ms,
            },
            separators=(",", ":"),
        )
    )
    return response


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    path = request.url.path
    if not (path.startswith("/docs") or path.startswith("/redoc")):
        response.headers.setdefault("Content-Security-Policy", API_CSP)
    if path.rstrip("/") == "/catalogue/nearest":
        # Geolocation-derived lookup; never cache publicly, even on 4xx/5xx.
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(ConfigError)
async def config_error_handler(_request: Request, exc: ConfigError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(PlanningError)
async def planning_error_handler(_request: Request, exc: PlanningError):
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.to_payload(),
        headers=exc.headers,
    )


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


@app.get("/ready")
def ready():
    """Readiness probe that verifies the hosted PostgreSQL dependency."""
    try:
        get_planning_repository().ping()
    except Exception as exc:  # noqa: BLE001 - readiness must fail closed safely
        logger.warning("Readiness check failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "checks": {"database": "error"}},
        )
    return {"status": "ready", "checks": {"database": "ok"}}


def get_planning_repository() -> PostgresPlanningRepository:
    return PostgresPlanningRepository(get_settings().database_url)


def get_request_user(request: Request) -> AuthenticatedUser:
    """Validate a Supabase bearer token for AI endpoints."""
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthenticationError("Sign in to use AI features.")
    return verify_bearer_token(token.strip())


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        candidate = forwarded.split(",")[0].strip()
        if candidate:
            return candidate[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return None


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
        region=card.region,
        themes=list(card.themes),
        coverage_level=card.coverage_level,
        best_season=card.best_season,
        ideal_days=card.ideal_days,
        budget_tier=card.budget_tier,
        avg_food_cost_per_day=card.avg_food_cost_per_day,
        last_verified_at=card.last_verified_at,
    )


def _location_summary_out(location: LocationSummary) -> LocationSummaryOut:
    return LocationSummaryOut(
        name=location.name,
        slug=location.slug,
        state=location.state,
        lat=location.lat,
        lon=location.lon,
        region=location.region,
        themes=list(location.themes),
        coverage_level=location.coverage_level,
        best_season=location.best_season,
        ideal_days=location.ideal_days,
        budget_tier=location.budget_tier,
        avg_food_cost_per_day=location.avg_food_cost_per_day,
        source_url=location.source_url,
        last_verified_at=location.last_verified_at,
    )


def _recommended_location_out(
    recommendation: LocationRecommendation,
) -> RecommendedLocationOut:
    summary = _location_summary_out(recommendation.location)
    return RecommendedLocationOut(
        **summary.model_dump(),
        distance_km=recommendation.distance_km,
        shared_themes=list(recommendation.shared_themes),
        shared_activity_tags=list(recommendation.shared_activity_tags),
    )


def _catalogue_recommendations_out(
    recommendations: CatalogueRecommendations,
) -> CatalogueRecommendationsOut:
    return CatalogueRecommendationsOut(
        location=_location_summary_out(recommendations.location),
        nearby=[
            _recommended_location_out(item) for item in recommendations.nearby
        ],
        similar=[
            _recommended_location_out(item) for item in recommendations.similar
        ],
    )


def _location_info_out(
    details: LocationDetails,
    ai_pitch: str | None = None,
    ai_notice: str | None = None,
) -> LocationInfoResponse:
    primary = details.primary_image
    image_url = (primary.thumb_url or primary.url) if primary else None
    coverage_level = normalize_coverage_level(details.coverage_level)
    details_limited = coverage_details_limited(coverage_level)
    return LocationInfoResponse(
        name=details.name,
        slug=details.slug,
        state=details.state,
        description=details.description or "No description is available yet.",
        source_url=details.source_url,
        currency=details.currency,
        price_checked_at=details.price_checked_at,
        region=details.region,
        themes=list(details.themes),
        coverage_level=coverage_level,
        details_limited=details_limited,
        coverage_note=coverage_notice(coverage_level),
        highlights=[
            LocationHighlightOut(
                name=highlight.name,
                description=highlight.description,
                category=highlight.category,
                source_url=highlight.source_url,
            )
            for highlight in details.highlights
        ],
        best_season=details.best_season,
        ideal_days=details.ideal_days,
        budget_tier=details.budget_tier,
        avg_food_cost_per_day=details.avg_food_cost_per_day,
        last_verified_at=details.last_verified_at,
        license_name=details.license_name,
        license_url=details.license_url,
        images=[_image_out(image) for image in details.images],
        image_url=image_url,
        ai_pitch=ai_pitch,
        ai_notice=ai_notice,
        public_trips=[_public_trip_out(trip) for trip in details.public_trips],
        hotels=[
            HotelDetailOut(
                name=hotel.name,
                type=hotel.type,
                cost_per_night=hotel.cost_per_night,
                area=hotel.area,
                amenities=list(hotel.amenities),
                booking_note=hotel.booking_note,
                source_url=hotel.source_url,
                last_verified_at=hotel.last_verified_at,
                license_name=hotel.license_name,
                license_url=hotel.license_url,
            )
            for hotel in (() if details_limited else details.hotels)
        ],
        activities=[
            ActivityDetailOut(
                name=activity.name,
                cost=activity.cost,
                tags=list(activity.tags),
                duration_hours=activity.duration_hours,
                description=activity.description,
                category=activity.category,
                opening_hours=activity.opening_hours,
                closed_days=list(activity.closed_days),
                booking_note=activity.booking_note,
                source_url=activity.source_url,
                last_verified_at=activity.last_verified_at,
                license_name=activity.license_name,
                license_url=activity.license_url,
            )
            for activity in (() if details_limited else details.activities)
        ],
        nearby_excursions=[
            NearbyExcursionOut(
                slug=excursion.slug,
                name=excursion.name,
                description=excursion.description,
                themes=list(excursion.themes),
                distance_km=excursion.distance_km,
                travel_time_mins=excursion.travel_time_mins,
                ideal_duration_hours=excursion.ideal_duration_hours,
                best_season=excursion.best_season,
                source_url=excursion.source_url,
                last_verified_at=excursion.last_verified_at,
                license_name=excursion.license_name,
                license_url=excursion.license_url,
            )
            for excursion in (
                () if details_limited else details.nearby_excursions
            )
        ],
        pricing_note=PRICING_NOTE,
    )


def _service_pattern_out(pattern: ServicePattern) -> ServicePatternOut:
    return ServicePatternOut(
        from_city=pattern.from_city,
        to_city=pattern.to_city,
        mode=pattern.mode,
        pattern_key=pattern.pattern_key,
        service_name=pattern.service_name,
        frequency_minutes=pattern.frequency_minutes,
        departures_per_day=pattern.departures_per_day,
        first_departure=pattern.first_departure,
        last_departure=pattern.last_departure,
        operating_days=list(pattern.operating_days),
        notes=pattern.notes,
        source_url=pattern.source_url,
        last_verified_at=pattern.last_verified_at,
        license_name=pattern.license_name,
        license_url=pattern.license_url,
    )


def _attach_service_patterns(
    plan: TripPlanResponse,
    patterns: list[ServicePattern],
) -> TripPlanResponse:
    by_route: dict[tuple[str, str, TransportMode], list[ServicePatternOut]] = {}
    for pattern in patterns:
        by_route.setdefault(
            (pattern.from_city, pattern.to_city, pattern.mode), []
        ).append(_service_pattern_out(pattern))

    def enrich_route(route):
        legs = [
            leg.model_copy(
                update={
                    "service_patterns": by_route.get(
                        (leg.from_city, leg.to, leg.mode), []
                    )
                }
            )
            for leg in route.legs
        ]
        return route.model_copy(update={"legs": legs})

    options = [
        option.model_copy(
            update={"travel_route": enrich_route(option.travel_route)}
        )
        for option in plan.options
    ]
    return plan.model_copy(
        update={
            "options": options,
            "travel_route": enrich_route(plan.travel_route),
        }
    )


def _catalogue_cache_ttl() -> int:
    return get_catalogue_settings().cache_ttl_seconds


def _service_pattern_cache_key(
    from_city: str | None = None,
    to_city: str | None = None,
    mode: str | None = None,
) -> str:
    normalized_origin = (from_city or "").strip().casefold()
    normalized_destination = (to_city or "").strip().casefold()
    normalized_mode = (mode or "").strip().upper()
    return f"service-patterns:{normalized_origin}|{normalized_destination}|{normalized_mode}"


def _apply_public_cache_headers(response: Response, ttl_seconds: int) -> None:
    if ttl_seconds > 0:
        stale_seconds = min(ttl_seconds, 60)
        response.headers["Cache-Control"] = (
            f"public, max-age={ttl_seconds}, stale-while-revalidate={stale_seconds}"
        )
    else:
        response.headers["Cache-Control"] = "no-store"


def _load_planning_snapshot():
    ttl = _catalogue_cache_ttl()
    return _catalogue_cache.get_or_load(
        "planning:snapshot",
        lambda: get_planning_repository().load_snapshot(),
        ttl,
    )


def _load_plan_service_patterns() -> list[ServicePattern]:
    ttl = _catalogue_cache_ttl()

    def loader():
        repository = get_planning_repository()
        method = getattr(repository, "list_service_patterns", None)
        if not callable(method):
            return ()
        return tuple(method())

    try:
        patterns = _catalogue_cache.get_or_load(
            _service_pattern_cache_key(),
            loader,
            ttl,
        )
    except Exception as exc:  # noqa: BLE001 - enrichment must not block planning
        logger.warning(
            "Service pattern enrichment unavailable: %s", type(exc).__name__
        )
        return []
    return list(patterns)


@app.post("/plan-trip", response_model=TripPlanResponse)
def plan_trip(req: TripRequest):
    try:
        data = _load_planning_snapshot()
        plan = build_trip_plan(req, data)
        patterns = _load_plan_service_patterns()
        return _attach_service_patterns(plan, patterns)
    except (HTTPException, ConfigError, PlanningError):
        raise
    except Exception:
        logger.exception("Unexpected error while planning a trip")
        raise HTTPException(
            status_code=500,
            detail="Unable to build a trip plan right now.",
        )


def _load_catalogue_cards(ttl_seconds: int | None = None) -> list[LocationCard]:
    ttl = _catalogue_cache_ttl() if ttl_seconds is None else ttl_seconds

    def loader():
        try:
            return tuple(get_planning_repository().list_location_cards())
        except ConfigError:
            raise
        except Exception:
            logger.exception("Unexpected error while listing locations")
            raise HTTPException(
                status_code=500,
                detail="Unable to load destinations right now.",
            )

    cards = _catalogue_cache.get_or_load("catalogue:cards", loader, ttl)
    return list(cards)


def _catalogue_query(loader):
    """Run one repository catalogue read with safe errors and config passthrough."""
    try:
        return loader(get_planning_repository())
    except HTTPException:
        raise
    except ConfigError:
        raise
    except Exception:
        logger.exception("Unexpected error while listing locations")
        raise HTTPException(
            status_code=500,
            detail="Unable to load destinations right now.",
        )


@app.get("/locations", response_model=list[LocationCardOut])
def list_locations(response: Response):
    ttl = _catalogue_cache_ttl()
    cards = _load_catalogue_cards(ttl)
    _apply_public_cache_headers(response, ttl)
    return [_location_card_out(card) for card in cards]


@app.get("/catalogue/locations", response_model=CataloguePageOut)
def browse_catalogue_locations(
    response: Response,
    q: Annotated[
        str | None,
        Query(max_length=80, description="Case-insensitive search across destination fields."),
    ] = None,
    region: Annotated[str | None, Query(max_length=60)] = None,
    theme: Annotated[str | None, Query(max_length=40)] = None,
    season: Annotated[
        str | None,
        Query(max_length=80, description="Exact best-season value from /catalogue/facets."),
    ] = None,
    budget_tier: Annotated[
        Literal["budget", "midrange", "premium"] | None,
        Query(description="Indicative stay-and-food budget style."),
    ] = None,
    max_days: Annotated[
        int | None,
        Query(ge=1, le=60, description="Only show places suitable for this many days or fewer."),
    ] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[
        int,
        Query(ge=1, le=MAX_CATALOGUE_PAGE_SIZE),
    ] = DEFAULT_CATALOGUE_PAGE_SIZE,
):
    ttl = _catalogue_cache_ttl()
    items, total = _catalogue_query(
        lambda repository: repository.browse_catalogue_locations(
            q=q,
            region=region,
            theme=theme,
            season=season,
            budget_tier=budget_tier,
            max_days=max_days,
            page=page,
            page_size=page_size,
        )
    )
    total_pages = math.ceil(total / page_size) if total else 0
    _apply_public_cache_headers(response, ttl)
    return CataloguePageOut(
        items=[_location_summary_out(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@app.get(
    "/catalogue/locations/{slug}/recommendations",
    response_model=CatalogueRecommendationsOut,
)
def get_catalogue_location_recommendations(
    response: Response,
    slug: Annotated[str, Path(min_length=1, max_length=80)],
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_RECOMMENDATION_LIMIT),
    ] = DEFAULT_RECOMMENDATION_LIMIT,
):
    ttl = _catalogue_cache_ttl()
    cache_key = f"catalogue:recommendations:{slug.casefold()}:{limit}"

    def loader():
        recommendations = _catalogue_query(
            lambda repository: repository.get_catalogue_recommendations(
                slug=slug,
                limit=limit,
            )
        )
        if recommendations is None:
            raise HTTPException(status_code=404, detail="Destination not found.")
        return recommendations

    recommendations = _catalogue_cache.get_or_load(cache_key, loader, ttl)
    _apply_public_cache_headers(response, ttl)
    return _catalogue_recommendations_out(recommendations)


@app.get("/catalogue/suggest", response_model=list[LocationSummaryOut])
def suggest_catalogue_locations(
    response: Response,
    q: Annotated[
        str | None,
        Query(max_length=80, description="Partial city or region text for autocomplete."),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_SUGGEST_LIMIT),
    ] = DEFAULT_SUGGEST_LIMIT,
    plan_ready: Annotated[
        bool,
        Query(description="Return only full-coverage destinations that can be planned."),
    ] = False,
):
    ttl = _catalogue_cache_ttl()
    items = _catalogue_query(
        lambda repository: repository.list_catalogue_suggestions(
            q=q,
            limit=limit,
            plan_ready_only=plan_ready,
        )
    )
    _apply_public_cache_headers(response, ttl)
    return [_location_summary_out(item) for item in items]


@app.get("/catalogue/map", response_model=CatalogueMapOut)
def list_catalogue_map_markers(
    response: Response,
    bbox: Annotated[
        str,
        Query(
            min_length=7,
            max_length=120,
            description="Viewport bounds as min_lon,min_lat,max_lon,max_lat.",
        ),
    ],
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_MAP_MARKER_LIMIT),
    ] = DEFAULT_MAP_MARKER_LIMIT,
):
    ttl = _catalogue_cache_ttl()
    try:
        min_lon, min_lat, max_lon, max_lat = parse_bbox(bbox)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    items, total = _catalogue_query(
        lambda repository: repository.list_catalogue_map_markers(
            min_lat=min_lat,
            max_lat=max_lat,
            min_lon=min_lon,
            max_lon=max_lon,
            limit=limit,
        )
    )
    _apply_public_cache_headers(response, ttl)
    return CatalogueMapOut(
        items=[_location_summary_out(item) for item in items],
        total=total,
        limit=limit,
        truncated=total > len(items),
    )


@app.get("/catalogue/nearest", response_model=LocationSummaryOut)
def nearest_catalogue_location(
    response: Response,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    plan_ready: Annotated[
        bool,
        Query(description="Return only full-coverage destinations that can be planned."),
    ] = False,
):
    # Derived from browser geolocation: never place in shared/public caches,
    # including when the nearest lookup fails.
    private_headers = {"Cache-Control": "private, no-store"}
    response.headers["Cache-Control"] = "private, no-store"
    try:
        location = _catalogue_query(
            lambda repository: repository.nearest_catalogue_location(
                lat=lat,
                lon=lon,
                plan_ready_only=plan_ready,
            )
        )
    except HTTPException as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
            headers=private_headers,
        ) from exc
    if location is None:
        raise HTTPException(
            status_code=404,
            detail="No catalogue destination has coordinates yet.",
            headers=private_headers,
        )
    return _location_summary_out(location)


@app.get("/catalogue/facets", response_model=CatalogueFacetsOut)
def get_catalogue_facets(response: Response):
    ttl = _catalogue_cache_ttl()

    def loader():
        return _catalogue_query(
            lambda repository: repository.get_catalogue_facets()
        )

    facets = _catalogue_cache.get_or_load("catalogue:facets", loader, ttl)
    _apply_public_cache_headers(response, ttl)
    return CatalogueFacetsOut(**facets)


@app.get("/service-patterns", response_model=list[ServicePatternOut])
def list_service_patterns(
    response: Response,
    from_city: Annotated[
        str | None, Query(alias="from", max_length=80)
    ] = None,
    to_city: Annotated[
        str | None, Query(alias="to", max_length=80)
    ] = None,
    mode: TransportMode | None = None,
):
    ttl = _catalogue_cache_ttl()
    mode_value = mode.value if mode is not None else None
    cache_key = _service_pattern_cache_key(from_city, to_city, mode_value)

    def loader():
        try:
            return tuple(
                get_planning_repository().list_service_patterns(
                    from_city=from_city,
                    to_city=to_city,
                    mode=mode_value,
                )
            )
        except ConfigError:
            raise
        except Exception:
            logger.exception("Unexpected error while listing service patterns")
            raise HTTPException(
                status_code=500,
                detail="Unable to load service patterns right now.",
            )

    patterns = _catalogue_cache.get_or_load(cache_key, loader, ttl)
    _apply_public_cache_headers(response, ttl)
    return [_service_pattern_out(pattern) for pattern in patterns]


@app.get("/public-trips", response_model=list[PublicTripOut])
def list_public_trips(response: Response):
    ttl = _catalogue_cache_ttl()

    def loader():
        try:
            return tuple(get_planning_repository().list_public_trips())
        except ConfigError:
            raise
        except Exception:
            logger.exception("Unexpected error while listing public trips")
            raise HTTPException(
                status_code=500,
                detail="Unable to load public trips right now.",
            )

    trips = _catalogue_cache.get_or_load("public-trips:all", loader, ttl)
    _apply_public_cache_headers(response, ttl)
    return [_public_trip_out(trip) for trip in trips]


def _fetch_location_details(location_name: str) -> LocationDetails | None:
    try:
        return get_planning_repository().get_location_details(location_name)
    except ConfigError:
        raise
    except Exception:
        logger.exception("Unexpected error while loading location info")
        raise HTTPException(
            status_code=500,
            detail="Unable to load location information right now.",
        )


@app.get("/location-info/{location_name}", response_model=LocationInfoResponse)
def get_location_info(
    location_name: Annotated[str, Path(min_length=1, max_length=100)],
    request: Request,
    response: Response,
    include_ai: bool = Query(
        default=True,
        description=(
            "Generate an optional Gemini travel note. Requires a Supabase bearer "
            "token; set false for a fast public panel load."
        ),
    ),
):
    user: AuthenticatedUser | None = None
    if include_ai:
        user = get_request_user(request)
        details = _fetch_location_details(location_name)
        response.headers["Cache-Control"] = "private, no-store"
    else:
        ttl = _catalogue_cache_ttl()
        cache_key = f"location-info:{location_name.lower()}"

        def loader():
            return _fetch_location_details(location_name)

        details = _catalogue_cache.get_or_load(cache_key, loader, ttl)
        if details is not None:
            _apply_public_cache_headers(response, ttl)
    if details is None:
        raise CityNotFoundError([location_name])

    ai_pitch: str | None = None
    ai_notice: str | None = None
    if include_ai and user is not None:
        try:
            ai_pitch, ai_notice = generate_location_note(
                details,
                user_id=user.id,
                client_ip=_client_ip(request),
            )
        except (ConfigError, PlanningError):
            raise
        except Exception:
            logger.exception("Unexpected error while generating an AI location note")
            ai_notice = (
                "An AI note is unavailable right now. The stored description above has you covered."
            )
    return _location_info_out(details, ai_pitch, ai_notice)


def _generate_ai_itinerary_response(
    payload: AiItineraryRequest,
    request: Request,
) -> AiItineraryResponse:
    try:
        user = get_request_user(request)
        repository = get_planning_repository()
        data = repository.load_snapshot()
        plan = build_trip_plan(payload.request, data)
        if payload.option_id is not None:
            option = next(
                (item for item in plan.options if item.id == payload.option_id),
                None,
            )
            if option is None:
                raise OptionNotFoundError(payload.option_id)
        else:
            option = next(
                (item for item in plan.options if item.id == plan.recommended_option_id),
                plan.options[0] if plan.options else None,
            )
            if option is None:
                raise OptionNotFoundError("recommended")
        contexts = repository.get_location_contexts(
            [stop.city for stop in option.itinerary]
        )
        return generate_itinerary_guide(
            request=payload.request,
            option=option,
            contexts=contexts,
            known_cities=set(data.locations),
            user_id=user.id,
            client_ip=_client_ip(request),
        )
    except (ConfigError, PlanningError):
        raise
    except Exception:
        logger.exception("Unexpected error while generating an AI itinerary guide")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate a trip guide right now.",
        )


@app.post("/ai/itinerary", response_model=AiItineraryResponse)
def ai_itinerary(payload: AiItineraryRequest, request: Request):
    return _generate_ai_itinerary_response(payload, request)


@app.post("/generate-itinerary", response_model=AiItineraryResponse, deprecated=True)
def generate_itinerary(payload: AiItineraryRequest, request: Request):
    """Deprecated alias for /ai/itinerary; returns structured JSON, never raw HTML."""
    return _generate_ai_itinerary_response(payload, request)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=parse_port(), access_log=False)
