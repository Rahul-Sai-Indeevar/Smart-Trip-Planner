"""Neo4j repository loading a planning graph snapshot."""

from __future__ import annotations

import logging
import math
from typing import Any

from neo4j import Driver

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


class Neo4jPlanningRepository:
    def __init__(self, driver: Driver):
        self._driver = driver

    def load_snapshot(self) -> PlanningData:
        with self._driver.session() as session:
            return session.execute_read(self._load_snapshot_tx)

    @staticmethod
    def _load_snapshot_tx(tx):
        raw_locations: dict[str, dict[str, Any]] = {}

        location_result = tx.run(
            """
            MATCH (l:Location)
            RETURN l.name AS name, l.lat AS lat, l.lon AS lon,
                   l.avg_food_cost_per_day AS food_cost
            """
        )
        for record in location_result:
            name = record["name"]
            if not name:
                continue
            raw_locations[str(name)] = {
                "lat": _as_float(record["lat"]),
                "lon": _as_float(record["lon"]),
                "food_cost": _as_int(record["food_cost"]),
                "hotels": [],
                "activities": [],
            }

        hotel_result = tx.run(
            """
            MATCH (l:Location)-[:HAS_HOTEL]->(h:Accommodation)
            RETURN l.name AS city, h.name AS name, h.type AS type,
                   h.cost_per_night AS cost_per_night
            """
        )
        for record in hotel_result:
            city = record["city"]
            name = record["name"]
            if not city or not name or str(city) not in raw_locations:
                continue
            raw_locations[str(city)]["hotels"].append(
                Hotel(
                    name=str(name),
                    type=str(record["type"]) if record["type"] is not None else None,
                    cost_per_night=_as_int(record["cost_per_night"]),
                )
            )

        activity_result = tx.run(
            """
            MATCH (l:Location)-[:HAS_ACTIVITY]->(a:Activity)
            RETURN l.name AS city, a.name AS name, a.cost AS cost,
                   a.tags AS tags, a.duration_hours AS duration_hours
            """
        )
        for record in activity_result:
            city = record["city"]
            name = record["name"]
            if not city or not name or str(city) not in raw_locations:
                continue
            raw_locations[str(city)]["activities"].append(
                Activity(
                    name=str(name),
                    cost=_as_int(record["cost"]),
                    tags=_as_tags(record["tags"]),
                    duration_hours=_as_float(record["duration_hours"]),
                )
            )

        route_result = tx.run(
            """
            MATCH (a:Location)-[r:TRAVEL_ROUTE]->(b:Location)
            RETURN a.name AS from_city, b.name AS to_city, r.mode AS mode,
                   r.cost AS cost, r.time_mins AS time_mins
            """
        )
        adjacency: dict[str, list[TravelEdge]] = {}
        for record in route_result:
            from_city = record["from_city"]
            to_city = record["to_city"]
            if (
                not from_city
                or not to_city
                or str(from_city) not in raw_locations
                or str(to_city) not in raw_locations
            ):
                continue
            try:
                mode = TransportMode(str(record["mode"]).strip().upper())
            except (TypeError, ValueError):
                logger.warning("Ignoring route with unsupported mode: %r", record["mode"])
                continue
            cost = _as_int(record["cost"])
            time_mins = _as_int(record["time_mins"])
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
