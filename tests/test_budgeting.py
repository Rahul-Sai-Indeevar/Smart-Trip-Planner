import pytest

from planner.budgeting import (
    build_budgeted_plan,
    contingency_for,
    total_with_contingency,
)
from planner.domain import Leg, RouteSolution, TransportMode
from planner.errors import MissingPlanningDataError
from planner.routing import optimize_route
from tests.planning_fixtures import (
    demo_planning_data,
    make_location,
    make_planning_data,
)


ALL = frozenset(TransportMode)


def _route(data, source="Hyderabad", destinations=("Chennai", "Ooty"), day_budget=1):
    route = optimize_route(
        data,
        source,
        list(destinations),
        return_to_source=True,
        allowed_modes=ALL,
        objective="cost",
    )
    assert route is not None
    return route


def test_contingency_rounds_up_to_the_next_rupee():
    assert contingency_for(0) == 0
    assert contingency_for(100) == 5
    assert contingency_for(101) == 6
    assert total_with_contingency(100) == 105
    assert total_with_contingency(101) == 107


def test_budget_breakdown_adds_up_and_stays_within_budget():
    data = demo_planning_data()
    route = _route(data)

    plan = build_budgeted_plan(
        route,
        data,
        total_days=5,
        total_budget=50000,
        preference="any",
    )

    assert plan.feasible
    numbers = plan.budget
    assert numbers.total == (
        numbers.transport
        + numbers.accommodation
        + numbers.food
        + numbers.activities
        + numbers.contingency
    )
    assert numbers.total == 50000 - numbers.remaining
    assert numbers.total <= numbers.requested
    assert numbers.remaining >= 0
    assert numbers.total == sum(stop.city_cost for stop in plan.stops) + numbers.transport + numbers.contingency
    assert numbers.minimum_required == total_with_contingency(
        numbers.transport + numbers.accommodation + numbers.food
    )


def test_days_and_nights_are_fully_allocated_once():
    data = demo_planning_data()
    route = _route(data, destinations=("Chennai", "Ooty"))

    plan = build_budgeted_plan(
        route,
        data,
        total_days=7,
        total_budget=80000,
        preference="any",
    )

    assert [stop.city for stop in plan.stops] == list(route.destinations)
    assert sum(stop.days for stop in plan.stops) == 7
    assert all(stop.days >= 1 for stop in plan.stops)
    assert all(stop.nights == stop.days for stop in plan.stops)
    # Ooty has the cheaper daily base (500 + 600 vs 900 + 700), so extra days go there.
    assert {stop.city: stop.days for stop in plan.stops} == {"Chennai": 1, "Ooty": 6}


def test_cheapest_hotel_is_used_and_missing_hotel_is_explicit():
    data = demo_planning_data()
    route = _route(data)

    plan = build_budgeted_plan(
        route,
        data,
        total_days=3,
        total_budget=50000,
        preference="any",
    )
    assert plan.stops[0].hotel.name == "Chennai Budget Stay"
    assert plan.stops[1].hotel.name == "Backpacker Hostel Ooty"

    missing_hotel_data = make_planning_data(
        [make_location("A", hotels=())],
        [],
    )
    # The service catches missing hotel data before routing; budgeting also enforces it.
    manual_route = RouteSolution(
        destinations=("A",),
        legs=(Leg("A", 0, 0, "A", 0, 0, TransportMode.BUS, 0, 1),),
        total_cost=0,
        total_time_mins=1,
    )
    with pytest.raises(MissingPlanningDataError, match="accommodation"):
        build_budgeted_plan(
            manual_route,
            missing_hotel_data,
            total_days=2,
            total_budget=10000,
            preference="any",
        )


def test_activities_respect_preference_and_budget():
    data = demo_planning_data()
    route = _route(data, destinations=("Chennai", "Port Blair"))

    plan = build_budgeted_plan(
        route,
        data,
        total_days=5,
        total_budget=30000,
        preference="scenery",
    )

    activities = [
        activity for stop in plan.stops for activity in stop.activities
    ]
    assert plan.feasible
    assert activities
    assert all("scenery" in activity.tags for activity in activities)
    assert plan.budget.total <= 30000


def test_activity_spend_never_crosses_budget_after_contingency():
    data = demo_planning_data()
    route = _route(data, destinations=("Ooty",))

    # Compute the exact minimum, then allow just enough for a small activity.
    minimal = build_budgeted_plan(
        route,
        data,
        total_days=2,
        total_budget=10000,
        preference="scenery",
    )
    tight_budget = minimal.budget.minimum_required + 200
    plan = build_budgeted_plan(
        route,
        data,
        total_days=2,
        total_budget=tight_budget,
        preference="scenery",
    )

    assert plan.feasible
    assert plan.budget.total <= tight_budget
    assert plan.budget.activities <= 200
    assert plan.budget.total == (
        plan.budget.transport
        + plan.budget.accommodation
        + plan.budget.food
        + plan.budget.activities
        + plan.budget.contingency
    )


def test_infeasible_budget_reports_minimum_required():
    data = demo_planning_data()
    route = _route(data)

    plan = build_budgeted_plan(
        route,
        data,
        total_days=3,
        total_budget=1000,
        preference="any",
    )

    assert not plan.feasible
    assert plan.budget.activities == 0
    assert plan.budget.total == plan.budget.minimum_required
    assert plan.budget.total > 1000
    assert plan.budget.remaining == 1000 - plan.budget.minimum_required
    assert all(stop.activities == () for stop in plan.stops)
