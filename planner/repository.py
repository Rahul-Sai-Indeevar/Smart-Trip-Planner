"""Supabase PostgreSQL repository loading a planning graph snapshot."""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable, Mapping
from typing import Any

import psycopg
from psycopg.rows import dict_row

from planner.domain import Activity, Hotel, Location, PlanningData, TravelEdge, TransportMode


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
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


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

    def _connect(self):
        # Disabling implicit prepared statements keeps this compatible with
        # Supabase's transaction-mode connection pooler.
        return psycopg.connect(
            self._database_url,
            prepare_threshold=None,
            row_factory=dict_row,
        )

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
