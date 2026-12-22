"""Internal planning domain models, independent of FastAPI and database code."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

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


@dataclass(frozen=True)
class TravelEdge:
    to: str
    mode: TransportMode
    cost: int
    time_mins: int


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
