"""Supabase PostgreSQL repository loading a planning graph snapshot."""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time
from typing import Any

import psycopg
from psycopg.rows import dict_row

from planner.catalogue import (
    DEFAULT_MAP_MARKER_LIMIT,
    DEFAULT_SUGGEST_LIMIT,
    build_prefix_tsquery,
    normalize_coverage_level,
)
from planner.domain import (
    Activity,
    ActivityDetail,
    CatalogueRecommendations,
    Hotel,
    HotelDetail,
    Location,
    LocationCard,
    LocationContext,
    LocationDetails,
    LocationHighlight,
    LocationImage,
    LocationRecommendation,
    LocationSummary,
    NearbyExcursion,
    PlanningData,
    PublicTrip,
    PublicTripStop,
    ServicePattern,
    TravelEdge,
    TransportMode,
)

_SUMMARY_COLUMNS = """
    name, slug, state, lat, lon, region, themes, coverage_level,
    best_season, ideal_days, budget_tier, avg_food_cost_per_day,
    source_url, last_verified_at
"""
_SEARCH_VECTOR_SQL = """
    public.location_search_vector(
        name, slug, state, region, description, best_season, budget_tier, themes
    )
"""
_BUDGET_TIER_ORDER = ("budget", "midrange", "premium")


logger = logging.getLogger(__name__)


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(round(number))


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _as_tags(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if isinstance(value, (list, tuple, set)):
        return tuple(
            str(item).strip()
            for item in value
            if item is not None and str(item).strip()
        )
    return ()


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _as_time(value: Any) -> time | None:
    if value is None:
        return None
    if isinstance(value, time):
        return value
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, str):
        try:
            return time.fromisoformat(value)
        except ValueError:
            return None
    return None


def _normalized_filter(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def _normalized_token_filter(value: str | None) -> str:
    return _normalized_filter(value).replace(" ", "-")


def _normalized_terms(values: Iterable[str | None]) -> tuple[str, ...]:
    terms: list[str] = []
    seen: set[str] = set()
    for value in values:
        term = _normalized_filter(value)
        if term and term not in seen:
            seen.add(term)
            terms.append(term)
    return tuple(terms)


def _shared_terms(
    primary: Iterable[str], secondary: Iterable[str]
) -> tuple[str, ...]:
    secondary_set = set(secondary)
    return tuple(term for term in primary if term in secondary_set)


def _image_from_row(row: Mapping[str, Any]) -> LocationImage:
    return LocationImage(
        file_title=str(row.get("file_title") or ""),
        url=str(row["url"]),
        thumb_url=_as_optional_str(row.get("thumb_url")),
        width=_as_int(row.get("width")),
        height=_as_int(row.get("height")),
        alt_text=str(row.get("alt_text") or ""),
        caption=_as_optional_str(row.get("caption")),
        author=str(row.get("author") or "Wikimedia Commons contributor"),
        license_name=str(row.get("license_name") or ""),
        license_url=_as_optional_str(row.get("license_url")),
        source_page_url=str(row.get("source_page_url") or ""),
        is_primary=bool(row.get("is_primary")),
        sort_order=_as_int(row.get("sort_order")) or 0,
    )


def _highlights_from_value(value: Any) -> tuple[LocationHighlight, ...]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return ()
    if not isinstance(value, (list, tuple)):
        return ()
    highlights: list[LocationHighlight] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        name = _as_optional_str(item.get("name"))
        description = _as_optional_str(item.get("description"))
        source_url = _as_optional_str(item.get("source_url"))
        if name is None or description is None or source_url is None:
            continue
        highlights.append(
            LocationHighlight(
                name=name,
                description=description,
                category=_as_optional_str(item.get("category")),
                source_url=source_url,
            )
        )
        if len(highlights) == 6:
            break
    return tuple(highlights)


def build_public_trips(
    trip_rows: Iterable[Mapping[str, Any]],
    stop_rows: Iterable[Mapping[str, Any]],
) -> list[PublicTrip]:
    """Build published trips with their ordered stops."""
    stops_by_trip: dict[int, list[tuple[int, PublicTripStop]]] = {}
    for row in stop_rows:
        trip_id = _as_int(row.get("trip_id"))
        city = _as_optional_str(row.get("city"))
        days = _as_int(row.get("days"))
        if trip_id is None or city is None or days is None or days <= 0:
            continue
        position = _as_int(row.get("position")) or 0
        stops_by_trip.setdefault(trip_id, []).append(
            (
                position,
                PublicTripStop(
                    city=city,
                    days=days,
                    highlights=_as_tags(row.get("highlights")),
                ),
            )
        )

    trips: list[PublicTrip] = []
    for row in trip_rows:
        trip_id = _as_int(row.get("id"))
        if trip_id is None:
            continue
        modes: list[TransportMode] = []
        for raw_mode in row.get("travel_modes") or ():
            try:
                mode = TransportMode(str(raw_mode).strip().upper())
            except ValueError:
                continue
            if mode not in modes:
                modes.append(mode)
        stops = tuple(
            stop
            for _position, stop in sorted(
                stops_by_trip.get(trip_id, []),
                key=lambda entry: entry[0],
            )
        )
        trips.append(
            PublicTrip(
                slug=str(row.get("slug") or ""),
                title=str(row.get("title") or ""),
                author_name=str(row.get("author_name") or ""),
                summary=str(row.get("summary") or ""),
                days=_as_int(row.get("days")) or 0,
                budget_inr=_as_int(row.get("budget_inr")) or 0,
                travel_modes=tuple(modes),
                is_demo=bool(row.get("is_demo")),
                stops=stops,
            )
        )
    return trips


def build_service_patterns(
    rows: Iterable[Mapping[str, Any]],
) -> list[ServicePattern]:
    """Map joined service-pattern rows into ordered indicative cadence records."""
    patterns: list[ServicePattern] = []
    for row in rows:
        from_city = _as_optional_str(row.get("from_city"))
        to_city = _as_optional_str(row.get("to_city"))
        pattern_key = _as_optional_str(row.get("pattern_key"))
        service_name = _as_optional_str(row.get("service_name"))
        source_url = _as_optional_str(row.get("source_url"))
        verified = _as_date(row.get("last_verified_at"))
        mode_text = _as_optional_str(row.get("mode"))
        if (
            from_city is None
            or to_city is None
            or pattern_key is None
            or service_name is None
            or source_url is None
            or verified is None
            or mode_text is None
        ):
            continue
        try:
            mode = TransportMode(mode_text.upper())
        except ValueError:
            continue
        operating_days = _as_tags(row.get("operating_days")) or ("daily",)
        patterns.append(
            ServicePattern(
                from_city=from_city,
                to_city=to_city,
                mode=mode,
                pattern_key=pattern_key,
                service_name=service_name,
                frequency_minutes=_as_int(row.get("frequency_minutes")),
                departures_per_day=_as_int(row.get("departures_per_day")),
                first_departure=_as_time(row.get("first_departure")),
                last_departure=_as_time(row.get("last_departure")),
                operating_days=operating_days,
                notes=_as_optional_str(row.get("notes")),
                source_url=source_url,
                last_verified_at=verified,
                license_name=_as_optional_str(row.get("license_name")),
                license_url=_as_optional_str(row.get("license_url")),
            )
        )
    return patterns


def _hotel_detail_from_row(row: Mapping[str, Any]) -> HotelDetail | None:
    name = _as_optional_str(row.get("name"))
    if name is None:
        return None
    return HotelDetail(
        name=name,
        type=_as_optional_str(row.get("type")),
        cost_per_night=_as_int(row.get("cost_per_night")),
        area=_as_optional_str(row.get("area")),
        amenities=_as_tags(row.get("amenities")),
        booking_note=_as_optional_str(row.get("booking_note")),
        source_url=_as_optional_str(row.get("source_url")),
        last_verified_at=_as_date(row.get("last_verified_at")),
        license_name=_as_optional_str(row.get("license_name")),
        license_url=_as_optional_str(row.get("license_url")),
    )


def _activity_detail_from_row(row: Mapping[str, Any]) -> ActivityDetail | None:
    name = _as_optional_str(row.get("name"))
    if name is None:
        return None
    return ActivityDetail(
        name=name,
        cost=_as_int(row.get("cost")),
        tags=_as_tags(row.get("tags")),
        duration_hours=_as_float(row.get("duration_hours")),
        description=_as_optional_str(row.get("description")),
        category=_as_optional_str(row.get("category")),
        opening_hours=_as_optional_str(row.get("opening_hours")),
        closed_days=_as_tags(row.get("closed_days")),
        booking_note=_as_optional_str(row.get("booking_note")),
        source_url=_as_optional_str(row.get("source_url")),
        last_verified_at=_as_date(row.get("last_verified_at")),
        license_name=_as_optional_str(row.get("license_name")),
        license_url=_as_optional_str(row.get("license_url")),
    )


def _excursion_from_row(row: Mapping[str, Any]) -> NearbyExcursion | None:
    slug = _as_optional_str(row.get("slug"))
    name = _as_optional_str(row.get("name"))
    source_url = _as_optional_str(row.get("source_url"))
    if slug is None or name is None or source_url is None:
        return None
    return NearbyExcursion(
        slug=slug,
        name=name,
        description=_as_optional_str(row.get("description")),
        themes=_as_tags(row.get("themes")),
        distance_km=_as_float(row.get("distance_km")),
        travel_time_mins=_as_int(row.get("travel_time_mins")),
        ideal_duration_hours=_as_float(row.get("ideal_duration_hours")),
        best_season=_as_optional_str(row.get("best_season")),
        source_url=source_url,
        last_verified_at=_as_date(row.get("last_verified_at")),
        license_name=_as_optional_str(row.get("license_name")),
        license_url=_as_optional_str(row.get("license_url")),
    )


def build_location_details(
    location_row: Mapping[str, Any],
    image_rows: Iterable[Mapping[str, Any]],
    trip_rows: Iterable[Mapping[str, Any]],
    stop_rows: Iterable[Mapping[str, Any]],
    hotel_rows: Iterable[Mapping[str, Any]] = (),
    activity_rows: Iterable[Mapping[str, Any]] = (),
    excursion_rows: Iterable[Mapping[str, Any]] = (),
) -> LocationDetails:
    coverage_level = normalize_coverage_level(
        _as_optional_str(location_row.get("coverage_level"))
    )
    allow_deep_details = coverage_level == "full"
    hotels = (
        tuple(
            detail
            for row in hotel_rows
            if (detail := _hotel_detail_from_row(row)) is not None
        )
        if allow_deep_details
        else ()
    )
    activities = (
        tuple(
            detail
            for row in activity_rows
            if (detail := _activity_detail_from_row(row)) is not None
        )
        if allow_deep_details
        else ()
    )
    nearby_excursions = (
        tuple(
            excursion
            for row in excursion_rows
            if (excursion := _excursion_from_row(row)) is not None
        )
        if allow_deep_details
        else ()
    )
    return LocationDetails(
        name=str(location_row["name"]),
        slug=str(location_row.get("slug") or ""),
        state=_as_optional_str(location_row.get("state")),
        lat=_as_float(location_row.get("lat")),
        lon=_as_float(location_row.get("lon")),
        description=_as_optional_str(location_row.get("description")),
        source_url=_as_optional_str(location_row.get("source_url")),
        currency=str(location_row.get("currency") or "INR"),
        price_checked_at=_as_date(location_row.get("price_checked_at")),
        images=tuple(_image_from_row(row) for row in image_rows),
        public_trips=tuple(build_public_trips(trip_rows, stop_rows)),
        region=_as_optional_str(location_row.get("region")),
        themes=_as_tags(location_row.get("themes")),
        highlights=_highlights_from_value(location_row.get("highlights")),
        coverage_level=coverage_level,
        best_season=_as_optional_str(location_row.get("best_season")),
        ideal_days=_as_int(location_row.get("ideal_days")),
        budget_tier=_as_optional_str(location_row.get("budget_tier")),
        avg_food_cost_per_day=_as_int(location_row.get("avg_food_cost_per_day")),
        last_verified_at=_as_date(location_row.get("last_verified_at")),
        hotels=hotels,
        activities=activities,
        nearby_excursions=nearby_excursions,
        license_name=_as_optional_str(location_row.get("license_name")),
        license_url=_as_optional_str(location_row.get("license_url")),
    )


def _location_summary_from_row(row: Mapping[str, Any]) -> LocationSummary:
    return LocationSummary(
        name=str(row["name"]),
        slug=str(row.get("slug") or ""),
        state=_as_optional_str(row.get("state")),
        lat=_as_float(row.get("lat")),
        lon=_as_float(row.get("lon")),
        region=_as_optional_str(row.get("region")),
        themes=_as_tags(row.get("themes")),
        coverage_level=_as_optional_str(row.get("coverage_level")) or "full",
        best_season=_as_optional_str(row.get("best_season")),
        ideal_days=_as_int(row.get("ideal_days")),
        budget_tier=_as_optional_str(row.get("budget_tier")),
        avg_food_cost_per_day=_as_int(row.get("avg_food_cost_per_day")),
        source_url=_as_optional_str(row.get("source_url")),
        last_verified_at=_as_date(row.get("last_verified_at")),
    )


def build_location_summaries(
    rows: Iterable[Mapping[str, Any]],
) -> list[LocationSummary]:
    """Map lightweight catalogue rows without loading child/detail tables."""
    summaries: list[LocationSummary] = []
    for row in rows:
        if not row.get("name"):
            continue
        summaries.append(_location_summary_from_row(row))
    return summaries


def build_catalogue_facets_from_rows(
    rows: Iterable[Mapping[str, Any]],
) -> dict[str, object]:
    """Build stable facet options from aggregate ``kind``/``value`` rows."""
    total = 0
    grouped: dict[str, set[str]] = {
        "region": set(),
        "theme": set(),
        "season": set(),
        "budget": set(),
    }
    for row in rows:
        kind = _as_optional_str(row.get("kind"))
        value = _as_optional_str(row.get("value"))
        if kind == "total":
            total = _as_int(value) or 0
        elif kind in grouped and value is not None:
            grouped[kind].add(value)

    def stable_sorted(values: set[str]) -> list[str]:
        return sorted(values, key=lambda value: (value.casefold(), value))

    budget_tiers = sorted(
        grouped["budget"],
        key=lambda value: (
            _BUDGET_TIER_ORDER.index(value)
            if value in _BUDGET_TIER_ORDER
            else len(_BUDGET_TIER_ORDER),
            value,
        ),
    )
    return {
        "total": total,
        "regions": stable_sorted(grouped["region"]),
        "themes": stable_sorted(grouped["theme"]),
        "seasons": stable_sorted(grouped["season"]),
        "budget_tiers": budget_tiers,
    }


def build_location_cards(
    location_rows: Iterable[Mapping[str, Any]],
    image_rows: Iterable[Mapping[str, Any]],
    trip_count_rows: Iterable[Mapping[str, Any]],
) -> list[LocationCard]:
    images_by_location: dict[int, list[LocationImage]] = {}
    for row in image_rows:
        location_id = _as_int(row.get("location_id"))
        if location_id is None:
            continue
        images_by_location.setdefault(location_id, []).append(_image_from_row(row))

    trip_counts = {
        int(row["location_id"]): int(row.get("public_trip_count") or 0)
        for row in trip_count_rows
        if row.get("location_id") is not None
    }
    cards: list[LocationCard] = []
    for row in location_rows:
        location_id = _as_int(row.get("id"))
        if location_id is None:
            continue
        images = images_by_location.get(location_id, [])
        primary = next((image for image in images if image.is_primary), None)
        if primary is None and images:
            primary = images[0]
        cards.append(
            LocationCard(
                name=str(row["name"]),
                slug=str(row.get("slug") or ""),
                state=_as_optional_str(row.get("state")),
                lat=_as_float(row.get("lat")),
                lon=_as_float(row.get("lon")),
                description=_as_optional_str(row.get("description")),
                currency=str(row.get("currency") or "INR"),
                price_checked_at=_as_date(row.get("price_checked_at")),
                primary_image=primary,
                public_trip_count=trip_counts.get(location_id, 0),
                region=_as_optional_str(row.get("region")),
                themes=_as_tags(row.get("themes")),
                coverage_level=_as_optional_str(row.get("coverage_level")) or "full",
                best_season=_as_optional_str(row.get("best_season")),
                ideal_days=_as_int(row.get("ideal_days")),
                budget_tier=_as_optional_str(row.get("budget_tier")),
                avg_food_cost_per_day=_as_int(row.get("avg_food_cost_per_day")),
                last_verified_at=_as_date(row.get("last_verified_at")),
            )
        )
    return cards


def build_planning_data(
    location_rows: Iterable[Mapping[str, Any]],
    hotel_rows: Iterable[Mapping[str, Any]],
    activity_rows: Iterable[Mapping[str, Any]],
    route_rows: Iterable[Mapping[str, Any]],
) -> PlanningData:
    """Convert relational catalogue rows into the in-memory routing snapshot."""
    raw_locations: dict[str, dict[str, Any]] = {}

    for row in location_rows:
        name = row.get("name")
        if not name:
            continue
        raw_locations[str(name)] = {
            "slug": _as_optional_str(row.get("slug")),
            "state": _as_optional_str(row.get("state")),
            "coverage_level": normalize_coverage_level(row.get("coverage_level")),
            "ideal_days": _as_int(row.get("ideal_days")),
            "lat": _as_float(row.get("lat")),
            "lon": _as_float(row.get("lon")),
            "food_cost": _as_int(row.get("avg_food_cost_per_day")),
            "hotels": [],
            "activities": [],
        }

    for row in hotel_rows:
        city = row.get("city")
        name = row.get("name")
        if not city or not name or str(city) not in raw_locations:
            continue
        raw_locations[str(city)]["hotels"].append(
            Hotel(
                name=str(name),
                type=str(row["type"]) if row.get("type") is not None else None,
                cost_per_night=_as_int(row.get("cost_per_night")),
            )
        )

    for row in activity_rows:
        city = row.get("city")
        name = row.get("name")
        if not city or not name or str(city) not in raw_locations:
            continue
        raw_locations[str(city)]["activities"].append(
            Activity(
                name=str(name),
                cost=_as_int(row.get("cost")),
                tags=_as_tags(row.get("tags")),
                duration_hours=_as_float(row.get("duration_hours")),
            )
        )

    adjacency: dict[str, list[TravelEdge]] = {}
    for row in route_rows:
        from_city = row.get("from_city")
        to_city = row.get("to_city")
        if (
            not from_city
            or not to_city
            or str(from_city) not in raw_locations
            or str(to_city) not in raw_locations
        ):
            continue
        try:
            mode = TransportMode(str(row.get("mode")).strip().upper())
        except (TypeError, ValueError):
            logger.warning("Ignoring route with unsupported mode: %r", row.get("mode"))
            continue
        cost = _as_int(row.get("cost"))
        time_mins = _as_int(row.get("time_mins"))
        if cost is None or cost < 0 or time_mins is None or time_mins <= 0:
            continue
        adjacency.setdefault(str(from_city), []).append(
            TravelEdge(
                to=str(to_city),
                mode=mode,
                cost=cost,
                time_mins=time_mins,
            )
        )

    locations: dict[str, Location] = {}
    for name, raw in raw_locations.items():
        locations[name] = Location(
            name=name,
            lat=raw["lat"],
            lon=raw["lon"],
            avg_food_cost_per_day=raw["food_cost"],
            hotels=tuple(raw["hotels"]),
            activities=tuple(raw["activities"]),
            slug=raw["slug"],
            state=raw["state"],
            coverage_level=raw["coverage_level"],
            ideal_days=raw["ideal_days"],
        )

    return PlanningData(
        locations=locations,
        adjacency={city: tuple(edges) for city, edges in adjacency.items()},
    )


class PostgresPlanningRepository:
    def __init__(self, database_url: str):
        self._database_url = database_url

    def _connect(self, *, connect_timeout: int | None = None):
        # Disabling implicit prepared statements keeps this compatible with
        # Supabase's transaction-mode connection pooler.
        kwargs = {
            "prepare_threshold": None,
            "row_factory": dict_row,
        }
        if connect_timeout is not None:
            kwargs["connect_timeout"] = connect_timeout
        return psycopg.connect(self._database_url, **kwargs)

    def ping(self) -> None:
        """Cheap readiness probe that proves the database is reachable."""
        with self._connect(connect_timeout=5) as connection:
            connection.execute("select 1").fetchone()

    def load_snapshot(self) -> PlanningData:
        with self._connect() as connection:
            locations = connection.execute(
                """
                select name, slug, state, lat, lon, coverage_level, ideal_days,
                       avg_food_cost_per_day
                from public.locations
                order by id
                """
            ).fetchall()
            hotels = connection.execute(
                """
                select l.name as city, h.name, h.type, h.cost_per_night
                from public.hotels as h
                join public.locations as l on l.id = h.location_id
                order by l.id, h.id
                """
            ).fetchall()
            activities = connection.execute(
                """
                select l.name as city, a.name, a.cost, a.tags, a.duration_hours
                from public.activities as a
                join public.locations as l on l.id = a.location_id
                order by l.id, a.id
                """
            ).fetchall()
            routes = connection.execute(
                """
                select origin.name as from_city, destination.name as to_city,
                       r.mode, r.cost, r.time_mins
                from public.transport_routes as r
                join public.locations as origin on origin.id = r.from_location_id
                join public.locations as destination on destination.id = r.to_location_id
                order by r.id
                """
            ).fetchall()

        return build_planning_data(locations, hotels, activities, routes)

    def browse_catalogue_locations(
        self,
        *,
        q: str | None = None,
        region: str | None = None,
        theme: str | None = None,
        season: str | None = None,
        budget_tier: str | None = None,
        max_days: int | None = None,
        page: int = 1,
        page_size: int = 12,
    ) -> tuple[list[LocationSummary], int]:
        """Run server-side discovery filtering and ordered pagination."""
        conditions: list[str] = ["true"]
        params: list[Any] = []

        if q is not None and q.strip():
            tsquery = build_prefix_tsquery(q)
            if tsquery is None:
                return [], 0
            conditions.append(
                f"{_SEARCH_VECTOR_SQL} @@ to_tsquery('simple'::regconfig, %s)"
            )
            params.append(tsquery)

        region_key = _normalized_filter(region)
        if region_key:
            conditions.append("lower(region) = %s")
            params.append(region_key)
        theme_key = _normalized_token_filter(theme)
        if theme_key:
            conditions.append("themes @> ARRAY[%s]::text[]")
            params.append(theme_key)
        season_key = _normalized_filter(season)
        if season_key:
            conditions.append("lower(best_season) = %s")
            params.append(season_key)
        budget_key = _normalized_filter(budget_tier)
        if budget_key:
            conditions.append("lower(budget_tier) = %s")
            params.append(budget_key)
        if max_days is not None:
            conditions.append("ideal_days is not null and ideal_days <= %s")
            params.append(max_days)

        where_sql = " and ".join(conditions)
        offset = (page - 1) * page_size
        with self._connect() as connection:
            count_row = connection.execute(
                f"select count(*)::int as total from public.locations where {where_sql}",
                params,
            ).fetchone()
            total = int(count_row["total"]) if count_row else 0
            if offset >= total:
                return [], total
            rows = connection.execute(
                f"""
                select {_SUMMARY_COLUMNS}
                from public.locations
                where {where_sql}
                order by lower(name), id
                limit %s offset %s
                """,
                [*params, page_size, offset],
            ).fetchall()
        return build_location_summaries(rows), total

    def list_catalogue_suggestions(
        self,
        *,
        q: str | None = None,
        limit: int = DEFAULT_SUGGEST_LIMIT,
        plan_ready_only: bool = False,
    ) -> list[LocationSummary]:
        """Return ranked top-N lightweight city suggestions from PostgreSQL."""
        normalized = _normalized_filter(q)
        conditions = ["true"]
        params: list[Any] = []
        if plan_ready_only:
            conditions.append("coverage_level = 'full'")
        order_sql = "order by lower(name), id"
        order_params: list[Any] = []
        if q is not None and q.strip():
            tsquery = build_prefix_tsquery(q)
            if tsquery is None:
                return []
            conditions.append(
                f"{_SEARCH_VECTOR_SQL} @@ to_tsquery('simple'::regconfig, %s)"
            )
            params.append(tsquery)
            order_sql = (
                "order by (lower(name) = %s) desc, "
                "(left(lower(name), char_length(%s)) = %s) desc, "
                "lower(name), id"
            )
            order_params = [normalized, normalized, normalized]
        where_sql = " and ".join(conditions)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                select {_SUMMARY_COLUMNS}
                from public.locations
                where {where_sql}
                {order_sql}
                limit %s
                """,
                [*params, *order_params, limit],
            ).fetchall()
        return build_location_summaries(rows)

    def list_catalogue_map_markers(
        self,
        *,
        min_lat: float,
        max_lat: float,
        min_lon: float,
        max_lon: float,
        limit: int = DEFAULT_MAP_MARKER_LIMIT,
    ) -> tuple[list[LocationSummary], int]:
        """Return bounded viewport markers; fuller coverage ranks first."""
        where_sql = """
            lat is not null and lon is not null
            and lat between %s and %s
            and lon between %s and %s
        """
        params = [min_lat, max_lat, min_lon, max_lon]
        with self._connect() as connection:
            count_row = connection.execute(
                f"select count(*)::int as total from public.locations where {where_sql}",
                params,
            ).fetchone()
            total = int(count_row["total"]) if count_row else 0
            if total == 0:
                return [], 0
            rows = connection.execute(
                f"""
                select {_SUMMARY_COLUMNS}
                from public.locations
                where {where_sql}
                order by
                    case coverage_level
                        when 'full' then 0
                        when 'standard' then 1
                        else 2
                    end,
                    lower(name),
                    id
                limit %s
                """,
                [*params, limit],
            ).fetchall()
        return build_location_summaries(rows), total

    def nearest_catalogue_location(
        self,
        *,
        lat: float,
        lon: float,
        plan_ready_only: bool = False,
    ) -> LocationSummary | None:
        """Find the nearest catalogued coordinate with an equirectangular score."""
        coverage_filter = "and coverage_level = 'full'" if plan_ready_only else ""
        with self._connect() as connection:
            row = connection.execute(
                f"""
                select {_SUMMARY_COLUMNS}
                from public.locations
                where lat is not null and lon is not null
                {coverage_filter}
                order by
                    power(lat - %s, 2)
                        + power((lon - %s) * cos(radians(%s)), 2),
                    lower(name),
                    id
                limit 1
                """,
                [lat, lon, lat],
            ).fetchone()
        return _location_summary_from_row(row) if row else None

    def get_catalogue_recommendations(
        self,
        *,
        slug: str,
        limit: int = 4,
    ) -> CatalogueRecommendations | None:
        """Return nearby and tag/activity-similar destinations for one slug."""
        source_slug = slug.strip()
        if not source_slug or limit < 1:
            return None
        with self._connect() as connection:
            source_row = connection.execute(
                f"""
                select id, {_SUMMARY_COLUMNS}
                from public.locations
                where lower(slug) = lower(%s)
                limit 1
                """,
                (source_slug,),
            ).fetchone()
            if source_row is None:
                return None
            source_id = int(source_row["id"])
            source_summary = _location_summary_from_row(source_row)
            source_themes = _normalized_terms(source_summary.themes)
            source_tag_rows = connection.execute(
                """
                select distinct lower(btrim(activity_tag.tag)) as tag
                from public.activities as activity
                cross join lateral unnest(
                    coalesce(activity.tags, '{}'::text[]) ||
                    case
                        when activity.category is not null
                             and btrim(activity.category) <> ''
                        then array[btrim(activity.category)]
                        else '{}'::text[]
                    end
                ) as activity_tag(tag)
                where activity.location_id = %s
                  and btrim(activity_tag.tag) <> ''
                order by tag
                """,
                (source_id,),
            ).fetchall()
            source_activity_tags = _normalized_terms(
                row.get("tag") for row in source_tag_rows
            )

            nearby_rows = []
            if source_summary.lat is not None and source_summary.lon is not None:
                nearby_rows = connection.execute(
                    f"""
                    select id, {_SUMMARY_COLUMNS},
                           6371.0 * 2 * asin(sqrt(least(1.0,
                               power(sin(radians((lat - %s) / 2.0)), 2) +
                               cos(radians(%s)) * cos(radians(lat)) *
                               power(sin(radians((lon - %s) / 2.0)), 2)
                           ))) as distance_km
                    from public.locations
                    where id <> %s
                      and lat is not null
                      and lon is not null
                    order by distance_km asc,
                             case coverage_level
                                 when 'full' then 0
                                 when 'standard' then 1
                                 else 2
                             end,
                             lower(name),
                             id
                    limit %s
                    """,
                    [
                        source_summary.lat,
                        source_summary.lat,
                        source_summary.lon,
                        source_id,
                        limit,
                    ],
                ).fetchall()

            nearby = tuple(
                LocationRecommendation(
                    location=_location_summary_from_row(row),
                    distance_km=round(float(row["distance_km"]), 1)
                    if _as_float(row.get("distance_km")) is not None
                    else None,
                    shared_themes=_shared_terms(
                        source_themes,
                        _normalized_terms(_as_tags(row.get("themes"))),
                    ),
                )
                for row in nearby_rows
            )

            similar = ()
            if source_themes or source_activity_tags:
                excluded_ids = [
                    source_id,
                    *[
                        int(row["id"])
                        for row in nearby_rows
                        if row.get("id") is not None
                    ],
                ]
                theme_params = list(source_themes) or [""]
                activity_params = list(source_activity_tags) or [""]
                similar_rows = connection.execute(
                    f"""
                    select *
                    from (
                        select id, {_SUMMARY_COLUMNS},
                               (
                                   select count(distinct lower(btrim(theme)))::int
                                   from unnest(
                                       coalesce(themes, '{{}}'::text[])
                                   ) as candidate_theme(theme)
                                   where lower(btrim(candidate_theme.theme)) = any(%s)
                               ) as theme_overlap,
                               (
                                   select count(distinct lower(btrim(activity_tag.tag)))::int
                                   from public.activities as activity
                                   cross join lateral unnest(
                                       coalesce(activity.tags, '{{}}'::text[]) ||
                                       case
                                           when activity.category is not null
                                                and btrim(activity.category) <> ''
                                           then array[btrim(activity.category)]
                                           else '{{}}'::text[]
                                       end
                                   ) as activity_tag(tag)
                                   where activity.location_id = public.locations.id
                                     and lower(btrim(activity_tag.tag)) = any(%s)
                               ) as activity_overlap
                        from public.locations
                        where not (id = any(%s))
                    ) as scored
                    where theme_overlap > 0 or activity_overlap > 0
                    order by (theme_overlap * 3 + activity_overlap * 2) desc,
                             case coverage_level
                                 when 'full' then 0
                                 when 'standard' then 1
                                 else 2
                             end,
                             lower(name),
                             id
                    limit %s
                    """,
                    [
                        theme_params,
                        activity_params,
                        excluded_ids,
                        limit,
                    ],
                ).fetchall()

                candidate_ids = [
                    int(row["id"])
                    for row in similar_rows
                    if row.get("id") is not None
                ]
                candidate_activity_tags: dict[int, set[str]] = {}
                if candidate_ids and source_activity_tags:
                    tag_rows = connection.execute(
                        """
                        select distinct activity.location_id,
                               lower(btrim(activity_tag.tag)) as tag
                        from public.activities as activity
                        cross join lateral unnest(
                            coalesce(activity.tags, '{}'::text[]) ||
                            case
                                when activity.category is not null
                                     and btrim(activity.category) <> ''
                                then array[btrim(activity.category)]
                                else '{}'::text[]
                            end
                        ) as activity_tag(tag)
                        where activity.location_id = any(%s)
                          and lower(btrim(activity_tag.tag)) = any(%s)
                        """,
                        [candidate_ids, list(source_activity_tags)],
                    ).fetchall()
                    for tag_row in tag_rows:
                        location_id = _as_int(tag_row.get("location_id"))
                        tag = _normalized_filter(
                            _as_optional_str(tag_row.get("tag"))
                        )
                        if location_id is not None and tag:
                            candidate_activity_tags.setdefault(
                                location_id, set()
                            ).add(tag)

                similar = tuple(
                    LocationRecommendation(
                        location=_location_summary_from_row(row),
                        shared_themes=_shared_terms(
                            source_themes,
                            _normalized_terms(_as_tags(row.get("themes"))),
                        ),
                        shared_activity_tags=tuple(
                            tag
                            for tag in source_activity_tags
                            if tag
                            in candidate_activity_tags.get(
                                int(row["id"]), set()
                            )
                        ),
                    )
                    for row in similar_rows
                )
        return CatalogueRecommendations(
            location=source_summary,
            nearby=nearby,
            similar=similar,
        )

    def get_catalogue_facets(self) -> dict[str, object]:
        """Aggregate discovery facet choices in PostgreSQL in one round trip."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                select 'total' as kind, count(*)::text as value
                from public.locations
                union all
                select distinct 'region' as kind, btrim(region) as value
                from public.locations
                where region is not null and btrim(region) <> ''
                union all
                select distinct 'theme' as kind, btrim(t.theme) as value
                from public.locations as l
                cross join lateral unnest(l.themes) as t(theme)
                where btrim(t.theme) <> ''
                union all
                select distinct 'season' as kind, btrim(best_season) as value
                from public.locations
                where best_season is not null and btrim(best_season) <> ''
                union all
                select distinct 'budget' as kind, lower(btrim(budget_tier)) as value
                from public.locations
                where budget_tier is not null and btrim(budget_tier) <> ''
                """
            ).fetchall()
        return build_catalogue_facets_from_rows(rows)

    def list_location_cards(self) -> list[LocationCard]:
        with self._connect() as connection:
            location_rows = connection.execute(
                """
                select id, name, slug, state, region, themes, coverage_level,
                       best_season, ideal_days, budget_tier,
                       avg_food_cost_per_day, last_verified_at,
                       lat, lon, description, currency, price_checked_at
                from public.locations
                order by name
                """
            ).fetchall()
            image_rows = connection.execute(
                """
                select li.location_id, li.file_title, li.url, li.thumb_url,
                       li.width, li.height, li.alt_text, li.caption, li.author,
                       li.license_name, li.license_url, li.source_page_url,
                       li.is_primary, li.sort_order
                from public.location_images as li
                order by li.location_id, li.is_primary desc, li.sort_order, li.id
                """
            ).fetchall()
            count_rows = connection.execute(
                """
                select s.location_id,
                       count(distinct t.id)::int as public_trip_count
                from public.public_trip_stops as s
                join public.public_trips as t on t.id = s.trip_id
                where t.is_published
                group by s.location_id
                """
            ).fetchall()
        return build_location_cards(location_rows, image_rows, count_rows)

    def get_location_details(self, location_name: str) -> LocationDetails | None:
        with self._connect() as connection:
            location_row = connection.execute(
                """
                select id, name, slug, state, region, themes, highlights,
                       coverage_level, best_season, ideal_days, budget_tier,
                       avg_food_cost_per_day, last_verified_at, lat, lon,
                       description, source_url, license_name, license_url,
                       currency, price_checked_at
                from public.locations
                where lower(name) = lower(%s)
                limit 1
                """,
                (location_name,),
            ).fetchone()
            if location_row is None:
                return None
            location_id = int(location_row["id"])
            image_rows = connection.execute(
                """
                select file_title, url, thumb_url, width, height, alt_text,
                       caption, author, license_name, license_url,
                       source_page_url, is_primary, sort_order
                from public.location_images
                where location_id = %s
                order by is_primary desc, sort_order, id
                """,
                (location_id,),
            ).fetchall()
            trip_rows = connection.execute(
                """
                select distinct t.id, t.slug, t.title, t.author_name, t.summary,
                       t.days, t.budget_inr, t.travel_modes, t.is_demo
                from public.public_trips as t
                join public.public_trip_stops as s on s.trip_id = t.id
                where t.is_published and s.location_id = %s
                order by t.id
                """,
                (location_id,),
            ).fetchall()
            trip_ids = [int(row["id"]) for row in trip_rows]
            stop_rows = []
            if trip_ids:
                stop_rows = connection.execute(
                    """
                    select s.trip_id, l.name as city, s.position, s.days,
                           s.highlights
                    from public.public_trip_stops as s
                    join public.locations as l on l.id = s.location_id
                    where s.trip_id = any(%s)
                    order by s.trip_id, s.position
                    """,
                    (trip_ids,),
                ).fetchall()
            if normalize_coverage_level(
                _as_optional_str(location_row.get("coverage_level"))
            ) != "full":
                return build_location_details(
                    location_row,
                    image_rows,
                    trip_rows,
                    stop_rows,
                )
            hotel_rows = connection.execute(
                """
                select name, type, cost_per_night, area, amenities, booking_note,
                       source_url, last_verified_at, license_name, license_url
                from public.hotels
                where location_id = %s
                order by cost_per_night nulls last, id
                """,
                (location_id,),
            ).fetchall()
            activity_rows = connection.execute(
                """
                select name, cost, tags, duration_hours, description, category,
                       opening_hours, closed_days, booking_note, source_url,
                       last_verified_at, license_name, license_url
                from public.activities
                where location_id = %s
                order by id
                """,
                (location_id,),
            ).fetchall()
            excursion_rows = connection.execute(
                """
                select slug, name, description, themes, distance_km,
                       travel_time_mins, ideal_duration_hours, best_season,
                       source_url, last_verified_at, license_name, license_url
                from public.nearby_excursions
                where hub_location_id = %s
                order by distance_km nulls last, id
                """,
                (location_id,),
            ).fetchall()
        return build_location_details(
            location_row,
            image_rows,
            trip_rows,
            stop_rows,
            hotel_rows,
            activity_rows,
            excursion_rows,
        )

    def list_public_trips(self) -> list[PublicTrip]:
        with self._connect() as connection:
            trip_rows = connection.execute(
                """
                select id, slug, title, author_name, summary, days, budget_inr,
                       travel_modes, is_demo
                from public.public_trips
                where is_published
                order by id
                """
            ).fetchall()
            stop_rows = connection.execute(
                """
                select s.trip_id, l.name as city, s.position, s.days,
                       s.highlights
                from public.public_trip_stops as s
                join public.locations as l on l.id = s.location_id
                join public.public_trips as t on t.id = s.trip_id
                where t.is_published
                order by s.trip_id, s.position
                """
            ).fetchall()
        return build_public_trips(trip_rows, stop_rows)

    def list_service_patterns(
        self,
        *,
        from_city: str | None = None,
        to_city: str | None = None,
        mode: str | None = None,
    ) -> list[ServicePattern]:
        origin_filter = from_city.strip() if from_city and from_city.strip() else None
        destination_filter = to_city.strip() if to_city and to_city.strip() else None
        mode_filter = mode.strip().upper() if mode and mode.strip() else None
        with self._connect() as connection:
            rows = connection.execute(
                """
                select origin.name as from_city, destination.name as to_city,
                       r.mode, sp.pattern_key, sp.service_name,
                       sp.frequency_minutes, sp.departures_per_day,
                       sp.first_departure, sp.last_departure, sp.operating_days,
                       sp.notes, sp.source_url, sp.last_verified_at,
                       sp.license_name, sp.license_url
                from public.service_patterns as sp
                join public.transport_routes as r on r.id = sp.route_id
                join public.locations as origin on origin.id = r.from_location_id
                join public.locations as destination on destination.id = r.to_location_id
                where (%s::text is null or lower(origin.name) = lower(%s::text))
                  and (%s::text is null or lower(destination.name) = lower(%s::text))
                  and (%s::text is null or r.mode = %s::text)
                order by origin.name, destination.name, r.mode, sp.pattern_key
                """,
                (
                    origin_filter,
                    origin_filter,
                    destination_filter,
                    destination_filter,
                    mode_filter,
                    mode_filter,
                ),
            ).fetchall()
        return build_service_patterns(rows)

    def get_location_contexts(self, city_names: list[str]) -> list[LocationContext]:
        """Load stored destination descriptions/source links for grounding."""
        if not city_names:
            return []
        with self._connect() as connection:
            rows = connection.execute(
                """
                select name, state, description, source_url
                from public.locations
                where lower(name) = any(%s)
                order by name
                """,
                ([name.casefold() for name in city_names],),
            ).fetchall()
        return [
            LocationContext(
                name=str(row["name"]),
                state=str(row["state"]) if row.get("state") else None,
                description=str(row["description"]) if row.get("description") else None,
                source_url=str(row["source_url"]) if row.get("source_url") else None,
            )
            for row in rows
        ]

    def get_location_description(self, location_name: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                select description
                from public.locations
                where lower(name) = lower(%s)
                limit 1
                """,
                (location_name,),
            ).fetchone()
        if not row or not row["description"]:
            return None
        return str(row["description"])
