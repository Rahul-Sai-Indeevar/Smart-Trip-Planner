"""Supabase PostgreSQL repository loading a planning graph snapshot."""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time
from typing import Any

import psycopg
from psycopg.rows import dict_row

from planner.domain import (
    Activity,
    ActivityDetail,
    Hotel,
    HotelDetail,
    Location,
    LocationCard,
    LocationContext,
    LocationDetails,
    LocationImage,
    NearbyExcursion,
    PlanningData,
    PublicTrip,
    PublicTripStop,
    ServicePattern,
    TravelEdge,
    TransportMode,
)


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
    hotels = tuple(
        detail
        for row in hotel_rows
        if (detail := _hotel_detail_from_row(row)) is not None
    )
    activities = tuple(
        detail
        for row in activity_rows
        if (detail := _activity_detail_from_row(row)) is not None
    )
    nearby_excursions = tuple(
        excursion
        for row in excursion_rows
        if (excursion := _excursion_from_row(row)) is not None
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
        coverage_level=_as_optional_str(location_row.get("coverage_level")) or "full",
        best_season=_as_optional_str(location_row.get("best_season")),
        ideal_days=_as_int(location_row.get("ideal_days")),
        budget_tier=_as_optional_str(location_row.get("budget_tier")),
        last_verified_at=_as_date(location_row.get("last_verified_at")),
        hotels=hotels,
        activities=activities,
        nearby_excursions=nearby_excursions,
    )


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
                select name, lat, lon, avg_food_cost_per_day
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

    def list_location_cards(self) -> list[LocationCard]:
        with self._connect() as connection:
            location_rows = connection.execute(
                """
                select id, name, slug, state, region, themes, coverage_level,
                       best_season, ideal_days, budget_tier, last_verified_at,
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
                select id, name, slug, state, region, themes, coverage_level,
                       best_season, ideal_days, budget_tier, last_verified_at,
                       lat, lon, description, source_url, currency,
                       price_checked_at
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
            hotel_rows = connection.execute(
                """
                select name, type, cost_per_night, area, amenities, booking_note,
                       source_url, last_verified_at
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
                       last_verified_at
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
                       source_url, last_verified_at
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
                       sp.notes, sp.source_url, sp.last_verified_at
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
