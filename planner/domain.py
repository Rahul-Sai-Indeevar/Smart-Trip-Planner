"""Internal planning domain models, independent of FastAPI and database code."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, time

from planner.schemas import TransportMode


@dataclass(frozen=True)
class Hotel:
    name: str
    type: str | None
    cost_per_night: int | None


@dataclass(frozen=True)
class Activity:
    name: str
    cost: int | None
    tags: tuple[str, ...]
    duration_hours: float | None


@dataclass(frozen=True)
class Location:
    name: str
    lat: float | None
    lon: float | None
    avg_food_cost_per_day: int | None
    hotels: tuple[Hotel, ...] = ()
    activities: tuple[Activity, ...] = ()
    slug: str | None = None
    state: str | None = None
    coverage_level: str = "full"
    ideal_days: int | None = None


@dataclass(frozen=True)
class TravelEdge:
    to: str
    mode: TransportMode
    cost: int
    time_mins: int


@dataclass(frozen=True)
class ServicePattern:
    from_city: str
    to_city: str
    mode: TransportMode
    pattern_key: str
    service_name: str
    frequency_minutes: int | None
    departures_per_day: int | None
    first_departure: time | None
    last_departure: time | None
    operating_days: tuple[str, ...]
    notes: str | None
    source_url: str
    last_verified_at: date
    license_name: str | None = None
    license_url: str | None = None


@dataclass(frozen=True)
class PlanningData:
    locations: Mapping[str, Location]
    adjacency: Mapping[str, tuple[TravelEdge, ...]]

    def resolve_city_names(self, names: list[str]) -> tuple[list[str], list[str]]:
        """Resolve names case-insensitively and return (canonical_names, unknown_names)."""
        lookup = {name.casefold(): name for name in self.locations}
        canonical: list[str] = []
        unknown: list[str] = []
        for name in names:
            match = lookup.get(name.casefold())
            if match is None:
                unknown.append(name)
            elif match not in canonical:
                canonical.append(match)
        return canonical, unknown


@dataclass(frozen=True)
class Leg:
    from_city: str
    from_lat: float | None
    from_lon: float | None
    to: str
    to_lat: float | None
    to_lon: float | None
    mode: TransportMode
    cost: int
    time_mins: int


@dataclass(frozen=True)
class RouteSolution:
    destinations: tuple[str, ...]
    legs: tuple[Leg, ...]
    total_cost: int
    total_time_mins: int

    @property
    def modes(self) -> tuple[TransportMode, ...]:
        return tuple(dict.fromkeys(leg.mode for leg in self.legs))


@dataclass(frozen=True)
class StopPlan:
    city: str
    days: int
    nights: int
    hotel: Hotel
    hotel_cost: int
    food_cost: int
    activities: tuple[Activity, ...]
    activity_cost: int
    city_cost: int


@dataclass(frozen=True)
class BudgetNumbers:
    requested: int
    transport: int
    accommodation: int
    food: int
    activities: int
    contingency: int
    total: int
    remaining: int
    minimum_required: int


@dataclass(frozen=True)
class BudgetedPlan:
    route: RouteSolution
    stops: tuple[StopPlan, ...]
    budget: BudgetNumbers
    feasible: bool


@dataclass(frozen=True)
class LocationImage:
    file_title: str
    url: str
    thumb_url: str | None
    width: int | None
    height: int | None
    alt_text: str
    caption: str | None
    author: str
    license_name: str
    license_url: str | None
    source_page_url: str
    is_primary: bool
    sort_order: int

    @property
    def attribution(self) -> str:
        return f"{self.author} ({self.license_name}), via Wikimedia Commons"


@dataclass(frozen=True)
class PublicTripStop:
    city: str
    days: int
    highlights: tuple[str, ...]


@dataclass(frozen=True)
class PublicTrip:
    slug: str
    title: str
    author_name: str
    summary: str
    days: int
    budget_inr: int
    travel_modes: tuple[TransportMode, ...]
    is_demo: bool
    stops: tuple[PublicTripStop, ...]


@dataclass(frozen=True)
class HotelDetail:
    name: str
    type: str | None
    cost_per_night: int | None
    area: str | None = None
    amenities: tuple[str, ...] = ()
    booking_note: str | None = None
    source_url: str | None = None
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None


@dataclass(frozen=True)
class ActivityDetail:
    name: str
    cost: int | None
    tags: tuple[str, ...]
    duration_hours: float | None
    description: str | None = None
    category: str | None = None
    opening_hours: str | None = None
    closed_days: tuple[str, ...] = ()
    booking_note: str | None = None
    source_url: str | None = None
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None


@dataclass(frozen=True)
class NearbyExcursion:
    slug: str
    name: str
    description: str | None
    themes: tuple[str, ...]
    distance_km: float | None
    travel_time_mins: int | None
    ideal_duration_hours: float | None
    best_season: str | None
    source_url: str
    last_verified_at: date | None = None
    license_name: str | None = None
    license_url: str | None = None


@dataclass(frozen=True)
class LocationCard:
    name: str
    slug: str
    state: str | None
    lat: float | None
    lon: float | None
    description: str | None
    currency: str
    price_checked_at: date | None
    primary_image: LocationImage | None
    public_trip_count: int
    region: str | None = None
    themes: tuple[str, ...] = ()
    coverage_level: str = "full"
    best_season: str | None = None
    ideal_days: int | None = None
    budget_tier: str | None = None
    avg_food_cost_per_day: int | None = None
    last_verified_at: date | None = None


@dataclass(frozen=True)
class LocationSummary:
    """Lightweight catalogue/map item without detail-panel payloads."""

    name: str
    slug: str
    state: str | None
    lat: float | None
    lon: float | None
    region: str | None = None
    themes: tuple[str, ...] = ()
    coverage_level: str = "full"
    best_season: str | None = None
    ideal_days: int | None = None
    budget_tier: str | None = None
    avg_food_cost_per_day: int | None = None
    source_url: str | None = None
    last_verified_at: date | None = None


@dataclass(frozen=True)
class LocationRecommendation:
    """A related catalogue destination with an explicit matching reason."""

    location: LocationSummary
    distance_km: float | None = None
    shared_themes: tuple[str, ...] = ()
    shared_activity_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class CatalogueRecommendations:
    """Nearby and tag/activity-similar destinations for one source place."""

    location: LocationSummary
    nearby: tuple[LocationRecommendation, ...] = ()
    similar: tuple[LocationRecommendation, ...] = ()


@dataclass(frozen=True)
class LocationContext:
    name: str
    state: str | None
    description: str | None
    source_url: str | None


@dataclass(frozen=True)
class LocationHighlight:
    name: str
    description: str
    category: str | None
    source_url: str


@dataclass(frozen=True)
class LocationDetails:
    name: str
    slug: str
    state: str | None
    lat: float | None
    lon: float | None
    description: str | None
    source_url: str | None
    currency: str
    price_checked_at: date | None
    images: tuple[LocationImage, ...]
    public_trips: tuple[PublicTrip, ...]
    region: str | None = None
    themes: tuple[str, ...] = ()
    highlights: tuple[LocationHighlight, ...] = ()
    coverage_level: str = "full"
    best_season: str | None = None
    ideal_days: int | None = None
    budget_tier: str | None = None
    avg_food_cost_per_day: int | None = None
    last_verified_at: date | None = None
    hotels: tuple[HotelDetail, ...] = ()
    activities: tuple[ActivityDetail, ...] = ()
    nearby_excursions: tuple[NearbyExcursion, ...] = ()
    license_name: str | None = None
    license_url: str | None = None

    @property
    def details_limited(self) -> bool:
        return self.coverage_level != "full"

    @property
    def primary_image(self) -> LocationImage | None:
        for image in self.images:
            if image.is_primary:
                return image
        return self.images[0] if self.images else None
