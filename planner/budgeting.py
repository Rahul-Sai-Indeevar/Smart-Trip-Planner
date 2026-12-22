"""Deterministic budget allocation with strict budget enforcement."""

from __future__ import annotations

import math

from planner.domain import (
    Activity,
    BudgetNumbers,
    BudgetedPlan,
    Hotel,
    Location,
    PlanningData,
    RouteSolution,
    StopPlan,
)
from planner.errors import MissingPlanningDataError


CONTINGENCY_PERCENT = 5
ACTIVITY_HOURS_PER_DAY = 8
DEFAULT_ACTIVITY_HOURS = 2.0


def contingency_for(subtotal: int) -> int:
    """Round the contingency up to the next whole rupee."""
    if subtotal <= 0:
        return 0
    return (subtotal * CONTINGENCY_PERCENT + 99) // 100


def total_with_contingency(subtotal: int) -> int:
    return subtotal + contingency_for(subtotal)


def ensure_valid_coordinates(city: str, location: Location) -> None:
    if (
        location.lat is None
        or location.lon is None
        or not math.isfinite(location.lat)
        or not math.isfinite(location.lon)
    ):
        raise MissingPlanningDataError(city, "coordinates")


def _valid_hotels(location: Location) -> list[Hotel]:
    return [
        hotel
        for hotel in location.hotels
        if hotel.cost_per_night is not None and hotel.cost_per_night >= 0
    ]


def validate_destination_data(city: str, location: Location) -> None:
    ensure_valid_coordinates(city, location)
    if location.avg_food_cost_per_day is None or location.avg_food_cost_per_day < 0:
        raise MissingPlanningDataError(city, "food cost")
    if not _valid_hotels(location):
        raise MissingPlanningDataError(city, "accommodation")


def _cheapest_hotel(location: Location) -> Hotel:
    return min(
        _valid_hotels(location),
        key=lambda hotel: (hotel.cost_per_night, hotel.name.casefold()),
    )


def _allocate_days(
    order: list[str], total_days: int, daily_base: dict[str, int]
) -> dict[str, int]:
    """Give every stop one day and assign the rest to the cheapest daily base."""
    days = {city: 1 for city in order}
    remaining = total_days - len(order)
    if remaining > 0:
        cheapest_city = min(
            order, key=lambda city: (daily_base[city], order.index(city))
        )
        days[cheapest_city] += remaining
    return days


def _activity_matches(activity: Activity, preference: str) -> bool:
    if preference == "any":
        return True
    return any(tag.casefold() == preference for tag in activity.tags)


def _activity_hours(activity: Activity) -> float:
    if (
        activity.duration_hours is not None
        and math.isfinite(activity.duration_hours)
        and activity.duration_hours > 0
    ):
        return activity.duration_hours
    return DEFAULT_ACTIVITY_HOURS


def _max_activity_spend(base_subtotal: int, budget: int) -> int:
    """Largest activity spend whose subtotal plus contingency still fits budget."""
    low = 0
    high = max(0, budget - base_subtotal)
    while low < high:
        middle = (low + high + 1) // 2
        if total_with_contingency(base_subtotal + middle) <= budget:
            low = middle
        else:
            high = middle - 1
    return low


def build_budgeted_plan(
    route: RouteSolution,
    data: PlanningData,
    *,
    total_days: int,
    total_budget: int,
    preference: str,
) -> BudgetedPlan:
    """Allocate days, hotels, food and preferred activities under a hard budget cap."""
    order = list(route.destinations)
    locations = {city: data.locations[city] for city in order}

    for city, location in locations.items():
        validate_destination_data(city, location)

    hotels = {city: _cheapest_hotel(location) for city, location in locations.items()}
    daily_base = {
        city: int(hotels[city].cost_per_night) + int(locations[city].avg_food_cost_per_day)
        for city in order
    }
    days_per_city = _allocate_days(order, total_days, daily_base)

    hotel_costs = {
        city: int(hotels[city].cost_per_night) * days_per_city[city] for city in order
    }
    food_costs = {
        city: int(locations[city].avg_food_cost_per_day) * days_per_city[city]
        for city in order
    }
    lodging_total = sum(hotel_costs.values())
    food_total = sum(food_costs.values())
    transport_total = route.total_cost
    base_subtotal = transport_total + lodging_total + food_total
    minimum_required = total_with_contingency(base_subtotal)

    if minimum_required > total_budget:
        stops = tuple(
            StopPlan(
                city=city,
                days=days_per_city[city],
                nights=days_per_city[city],
                hotel=hotels[city],
                hotel_cost=hotel_costs[city],
                food_cost=food_costs[city],
                activities=(),
                activity_cost=0,
                city_cost=hotel_costs[city] + food_costs[city],
            )
            for city in order
        )
        return BudgetedPlan(
            route=route,
            stops=stops,
            budget=BudgetNumbers(
                requested=total_budget,
                transport=transport_total,
                accommodation=lodging_total,
                food=food_total,
                activities=0,
                contingency=contingency_for(base_subtotal),
                total=minimum_required,
                remaining=total_budget - minimum_required,
                minimum_required=minimum_required,
            ),
            feasible=False,
        )

    preference_key = preference.casefold()
    candidates: list[tuple[int, int, str, str, Activity]] = []
    for city_index, city in enumerate(order):
        for activity in locations[city].activities:
            if activity.cost is None or activity.cost < 0:
                continue
            if not _activity_matches(activity, preference_key):
                continue
            hours = _activity_hours(activity)
            if hours > days_per_city[city] * ACTIVITY_HOURS_PER_DAY:
                continue
            candidates.append((activity.cost, city_index, city, activity.name.casefold(), activity))

    candidates.sort(key=lambda item: (item[0], item[1], item[3]))
    activity_budget = _max_activity_spend(base_subtotal, total_budget)
    remaining_activity_budget = activity_budget
    hours_used = {city: 0.0 for city in order}
    selected: dict[str, list[Activity]] = {city: [] for city in order}

    for cost, _city_index, city, _name_key, activity in candidates:
        capacity = days_per_city[city] * ACTIVITY_HOURS_PER_DAY
        hours = _activity_hours(activity)
        if cost <= remaining_activity_budget and hours_used[city] + hours <= capacity:
            selected[city].append(activity)
            remaining_activity_budget -= cost
            hours_used[city] += hours

    activity_costs = {
        city: sum(int(activity.cost) for activity in selected[city]) for city in order
    }
    activity_total = sum(activity_costs.values())
    final_subtotal = base_subtotal + activity_total
    contingency = contingency_for(final_subtotal)
    total_cost = final_subtotal + contingency
    if total_cost > total_budget:  # defensive: arithmetic above should make this unreachable
        raise AssertionError("Budget allocation exceeded the requested budget")

    stops = tuple(
        StopPlan(
            city=city,
            days=days_per_city[city],
            nights=days_per_city[city],
            hotel=hotels[city],
            hotel_cost=hotel_costs[city],
            food_cost=food_costs[city],
            activities=tuple(selected[city]),
            activity_cost=activity_costs[city],
            city_cost=hotel_costs[city] + food_costs[city] + activity_costs[city],
        )
        for city in order
    )
    return BudgetedPlan(
        route=route,
        stops=stops,
        budget=BudgetNumbers(
            requested=total_budget,
            transport=transport_total,
            accommodation=lodging_total,
            food=food_total,
            activities=activity_total,
            contingency=contingency,
            total=total_cost,
            remaining=total_budget - total_cost,
            minimum_required=minimum_required,
        ),
        feasible=True,
    )
