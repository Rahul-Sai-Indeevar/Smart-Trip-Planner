"""Pydantic request and response schemas for the planning API."""

from __future__ import annotations

from datetime import date, time
from enum import Enum
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


MAX_DESTINATIONS = 8
MAX_DAYS = 60
MAX_BUDGET = 1_000_000_000
URL_SAFE_SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
OPTION_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,79}$"
UrlSafeSlug = Annotated[
    str,
    StringConstraints(pattern=URL_SAFE_SLUG_PATTERN, min_length=1, max_length=80),
]


class TransportMode(str, Enum):
    FLIGHT = "FLIGHT"
    TRAIN = "TRAIN"
    FERRY = "FERRY"
    BUS = "BUS"
    ROAD = "ROAD"


MODE_LABELS = {
    TransportMode.FLIGHT: "Flight",
    TransportMode.TRAIN: "Train",
    TransportMode.FERRY: "Ferry",
    TransportMode.BUS: "Bus",
    TransportMode.ROAD: "Road",
}


def _clean_modes(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return value
    cleaned = []
    for item in value:
        if isinstance(item, TransportMode):
            cleaned.append(item)
        elif isinstance(item, str):
            text = item.strip().upper()
            if text:
                cleaned.append(text)
        else:
            cleaned.append(item)
    return cleaned


CityName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]


class TripRequest(BaseModel):
    source: CityName
    destinations: list[CityName] = Field(min_length=1, max_length=MAX_DESTINATIONS)
    days: int = Field(ge=1, le=MAX_DAYS)
    budget: int = Field(ge=1, le=MAX_BUDGET)
    preference: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    ] = "any"
    travel_modes: list[TransportMode] = Field(
        default_factory=list,
        description="Allowed transport modes. An empty list allows every mode.",
    )
    return_to_source: bool = Field(
        default=True,
        description="Include a final leg back to the source city.",
    )

    @field_validator("travel_modes", mode="before")
    @classmethod
    def normalize_travel_modes(cls, value):
        return _clean_modes(value)

    @field_validator("travel_modes")
    @classmethod
    def deduplicate_travel_modes(cls, value: list[TransportMode]) -> list[TransportMode]:
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def validate_city_selection(self) -> "TripRequest":
        destination_keys = [city.casefold() for city in self.destinations]
        if len(set(destination_keys)) != len(destination_keys):
            raise ValueError("destinations must not contain duplicates")
        if self.source.casefold() in destination_keys:
            raise ValueError("source must not also be listed as a destination")
        if self.days < len(self.destinations):
            raise ValueError("days must be at least the number of destinations")
        return self


class ServicePatternOut(BaseModel):
    from_city: str
    to_city: str
    mode: TransportMode
    pattern_key: str
    service_name: str
    frequency_minutes: int | None = None
    departures_per_day: int | None = None
    first_departure: time | None = None
    last_departure: time | None = None
    operating_days: list[str] = Field(default_factory=list)
    notes: str | None = None
    source_url: str
    last_verified_at: date
    license_name: str | None = None
    license_url: str | None = None


class LegOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_city: str = Field(alias="from")
    from_lat: float | None
    from_lon: float | None
    to: str
    to_lat: float | None
    to_lon: float | None
    mode: TransportMode
    cost: int
    time_mins: int
    service_patterns: list[ServicePatternOut] = Field(default_factory=list)


class RouteOut(BaseModel):
    legs: list[LegOut]
    travel_cost: int
    travel_time_mins: int


class LocationImageOut(BaseModel):
    file_title: str
    url: str
    thumb_url: str | None = None
    width: int | None = None
    height: int | None = None
    alt_text: str
    caption: str | None = None
    author: str
    license_name: str
    license_url: str | None = None
    source_page_url: str
    attribution: str
    is_primary: bool
    sort_order: int


class LocationHighlightOut(BaseModel):
    name: str
    description: str
    category: str | None = None
    source_url: str


class PublicTripStopOut(BaseModel):
    city: str
    days: int
    highlights: list[str] = Field(default_factory=list)


class PublicTripOut(BaseModel):
    slug: UrlSafeSlug
    title: str
    author_name: str
    summary: str
    days: int
    budget_inr: int
    travel_modes: list[TransportMode]
    is_demo: bool
    stops: list[PublicTripStopOut]


class LocationCardOut(BaseModel):
    name: str
    slug: UrlSafeSlug
    state: str | None = None
    lat: float | None = None
    lon: float | None = None
    description: str | None = None
    currency: str
    price_checked_at: date | None = None
    primary_image: LocationImageOut | None = None
    public_trip_count: int = 0
    region: str | None = None
    themes: list[str] = Field(default_factory=list)
    coverage_level: str = "full"
    best_season: str | None = None
    ideal_days: int | None = None
    budget_tier: str | None = None
    avg_food_cost_per_day: int | None = None
    last_verified_at: date | None = None


class LocationSummaryOut(BaseModel):
    """Compact list/map/suggestion item; details load lazily per destination."""

    name: str
    slug: UrlSafeSlug
    state: str | None = None
    lat: float | None = None
    lon: float | None = None
    region: str | None = None
    themes: list[str] = Field(default_factory=list)
    coverage_level: str = "full"
    best_season: str | None = None
    ideal_days: int | None = None
    budget_tier: str | None = None
    avg_food_cost_per_day: int | None = None
    source_url: str | None = None
    last_verified_at: date | None = None


class RecommendedLocationOut(LocationSummaryOut):
    """A recommendation with its distance or shared-tag explanation."""

    distance_km: float | None = None
    shared_themes: list[str] = Field(default_factory=list)
    shared_activity_tags: list[str] = Field(default_factory=list)


class CatalogueRecommendationsOut(BaseModel):
    location: LocationSummaryOut
    nearby: list[RecommendedLocationOut] = Field(default_factory=list)
    similar: list[RecommendedLocationOut] = Field(default_factory=list)


class CatalogueFacetsOut(BaseModel):
    total: int
    regions: list[str] = Field(default_factory=list)
    themes: list[str] = Field(default_factory=list)
    seasons: list[str] = Field(default_factory=list)
    budget_tiers: list[str] = Field(default_factory=list)


class CataloguePageOut(BaseModel):
    items: list[LocationSummaryOut] = Field(default_factory=list)
    page: int
    page_size: int
    total: int
    total_pages: int


class CatalogueMapOut(BaseModel):
    items: list[LocationSummaryOut] = Field(default_factory=list)
    total: int
    limit: int
    truncated: bool


class HotelDetailOut(BaseModel):
    name: str
    type: str | None = None
    cost_per_night: int | None = None
    area: str | None = None
    amenities: list[str] = Field(default_factory=list)
    booking_note: str | None = None
    source_url: str | None = None
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None


class ActivityDetailOut(BaseModel):
    name: str
    cost: int | None = None
    tags: list[str] = Field(default_factory=list)
    duration_hours: float | None = None
    description: str | None = None
    category: str | None = None
    opening_hours: str | None = None
    closed_days: list[str] = Field(default_factory=list)
    booking_note: str | None = None
    source_url: str | None = None
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None


class NearbyExcursionOut(BaseModel):
    slug: UrlSafeSlug
    name: str
    description: str | None = None
    themes: list[str] = Field(default_factory=list)
    distance_km: float | None = None
    travel_time_mins: int | None = None
    ideal_duration_hours: float | None = None
    best_season: str | None = None
    source_url: str
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None


class LocationInfoResponse(BaseModel):
    name: str
    slug: UrlSafeSlug
    state: str | None = None
    description: str
    source_url: str | None = None
    currency: str
    price_checked_at: date | None = None
    region: str | None = None
    themes: list[str] = Field(default_factory=list)
    coverage_level: str = "full"
    details_limited: bool = False
    coverage_note: str | None = None
    highlights: list[LocationHighlightOut] = Field(default_factory=list)
    best_season: str | None = None
    ideal_days: int | None = None
    budget_tier: str | None = None
    avg_food_cost_per_day: int | None = None
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None
    images: list[LocationImageOut] = Field(default_factory=list)
    image_url: str | None = None
    ai_pitch: str | None = None
    ai_notice: str | None = None
    public_trips: list[PublicTripOut] = Field(default_factory=list)
    hotels: list[HotelDetailOut] = Field(default_factory=list)
    activities: list[ActivityDetailOut] = Field(default_factory=list)
    nearby_excursions: list[NearbyExcursionOut] = Field(default_factory=list)
    pricing_note: str


class HotelOut(BaseModel):
    name: str
    type: str | None = None
    cost: int


class ActivityOut(BaseModel):
    name: str
    cost: int
    tags: list[str] = Field(default_factory=list)


class ItineraryStopOut(BaseModel):
    city: str
    days: int
    nights: int
    accommodation: HotelOut
    activities: list[ActivityOut]
    city_cost: int


class BudgetBreakdownOut(BaseModel):
    requested: int
    transport: int
    accommodation: int
    food: int
    activities: int
    contingency: int
    total: int
    remaining: int
    minimum_required: int


class TripOptionOut(BaseModel):
    id: str
    label: str
    recommended: bool = False
    modes: list[TransportMode]
    total_cost: int
    total_time_mins: int
    budget: BudgetBreakdownOut
    travel_route: RouteOut
    itinerary: list[ItineraryStopOut]


class BudgetGuidanceOut(BaseModel):
    requested: int
    recommended: int
    surplus: int
    note: str | None = None


class NearbyPlaceSuggestionOut(BaseModel):
    name: str
    slug: str | None = None
    state: str | None = None
    distance_km: float | None = None
    ideal_days: int | None = None
    nearest_to: str | None = None


class TimeGuidanceOut(BaseModel):
    requested_days: int
    ideal_days: int | None = None
    extra_days: int | None = None
    note: str | None = None
    nearby_places: list[NearbyPlaceSuggestionOut] = Field(default_factory=list)


class TripGuidanceOut(BaseModel):
    budget: BudgetGuidanceOut
    time: TimeGuidanceOut


class TripPlanResponse(BaseModel):
    message: str
    total_cost: int
    budget: BudgetBreakdownOut
    travel_route: RouteOut
    itinerary: list[ItineraryStopOut]
    recommended_option_id: str
    options: list[TripOptionOut]
    guidance: TripGuidanceOut


class AiItineraryRequest(BaseModel):
    request: TripRequest
    option_id: Annotated[
        str | None,
        StringConstraints(pattern=OPTION_ID_PATTERN, max_length=80),
    ] = None


class AiSourceOut(BaseModel):
    city: str
    label: str
    url: str

    @field_validator("url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        parsed = value.strip()
        if not parsed.lower().startswith(("https://", "http://")):
            raise ValueError("Source URLs must use http or https")
        return parsed


class AiDayOut(BaseModel):
    day: int = Field(ge=1, le=MAX_DAYS)
    city: str
    title: str
    summary: str
    activities: list[str] = Field(default_factory=list)
    tip: str | None = None
    accommodation: str


class AiItineraryResponse(BaseModel):
    option_id: str
    option_label: str
    source_city: str
    headline: str
    overview: str
    days: list[AiDayOut]
    sources: list[AiSourceOut] = Field(default_factory=list)
    generated_by: Literal["gemini", "planner_fallback"]
    cached: bool = False
    notice: str | None = None
    pricing_note: str
