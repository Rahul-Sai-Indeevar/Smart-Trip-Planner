"""Trip-planning use case: validate data, route, budget and assemble alternatives."""

from __future__ import annotations

from dataclasses import dataclass

from planner.budgeting import (
    build_budgeted_plan,
    ensure_valid_coordinates,
    validate_destination_data,
)
from planner.domain import BudgetedPlan, PlanningData, RouteSolution
from planner.errors import (
    BudgetInfeasibleError,
    CityNotFoundError,
    NoRouteError,
)
from planner.routing import Objective, optimize_route
from planner.schemas import (
    MODE_LABELS,
    ActivityOut,
    BudgetBreakdownOut,
    HotelOut,
    ItineraryStopOut,
    LegOut,
    RouteOut,
    TransportMode,
    TripOptionOut,
    TripPlanResponse,
    TripRequest,
)


ALL_MODES: tuple[TransportMode, ...] = tuple(TransportMode)


@dataclass(frozen=True)
class _CandidateSpec:
    id: str
    label: str
    objective: Objective
    allowed_modes: frozenset[TransportMode]
    required_mode: TransportMode | None = None


def _candidate_specs(allowed: tuple[TransportMode, ...]) -> list[_CandidateSpec]:
    allowed_set = frozenset(allowed)
    specs = [
        _CandidateSpec("cheapest", "Cheapest", "cost", allowed_set),
        _CandidateSpec("fastest", "Fastest", "time", allowed_set),
    ]
    for mode in allowed:
        specs.append(
            _CandidateSpec(
                id=f"only-{mode.value.lower()}",
                label=f"{MODE_LABELS[mode]} only",
                objective="cost",
                allowed_modes=frozenset({mode}),
            )
        )
    if len(allowed) > 1:
        for mode in allowed:
            specs.append(
                _CandidateSpec(
                    id=f"includes-{mode.value.lower()}",
                    label=f"Includes {MODE_LABELS[mode].lower()}",
                    objective="cost",
                    allowed_modes=allowed_set,
                    required_mode=mode,
                )
            )
    return specs


def _route_signature(route: RouteSolution) -> tuple:
    return tuple(
        (leg.from_city, leg.to, leg.mode.value, leg.cost, leg.time_mins)
        for leg in route.legs
    )


def _budget_out(plan: BudgetedPlan) -> BudgetBreakdownOut:
    numbers = plan.budget
    return BudgetBreakdownOut(
        requested=numbers.requested,
        transport=numbers.transport,
        accommodation=numbers.accommodation,
        food=numbers.food,
        activities=numbers.activities,
        contingency=numbers.contingency,
        total=numbers.total,
        remaining=numbers.remaining,
        minimum_required=numbers.minimum_required,
    )


def _route_out(route: RouteSolution) -> RouteOut:
    return RouteOut(
        legs=[
            LegOut(
                from_city=leg.from_city,
                from_lat=leg.from_lat,
                from_lon=leg.from_lon,
                to=leg.to,
                to_lat=leg.to_lat,
                to_lon=leg.to_lon,
                mode=leg.mode,
                cost=leg.cost,
                time_mins=leg.time_mins,
            )
            for leg in route.legs
        ],
        travel_cost=route.total_cost,
        travel_time_mins=route.total_time_mins,
    )


def _option_out(
    spec: _CandidateSpec, plan: BudgetedPlan
) -> TripOptionOut:
    stops = [
        ItineraryStopOut(
            city=stop.city,
            days=stop.days,
            nights=stop.nights,
            accommodation=HotelOut(
                name=stop.hotel.name,
                type=stop.hotel.type,
                cost=int(stop.hotel.cost_per_night or 0),
            ),
            activities=[
                ActivityOut(
                    name=activity.name,
                    cost=int(activity.cost or 0),
                    tags=list(activity.tags),
                )
                for activity in stop.activities
            ],
            city_cost=stop.city_cost,
        )
        for stop in plan.stops
    ]
    return TripOptionOut(
        id=spec.id,
        label=spec.label,
        recommended=False,
        modes=list(plan.route.modes),
        total_cost=plan.budget.total,
        total_time_mins=plan.route.total_time_mins,
        budget=_budget_out(plan),
        travel_route=_route_out(plan.route),
        itinerary=stops,
    )


def build_trip_plan(request: TripRequest, data: PlanningData) -> TripPlanResponse:
    requested_names = [request.source, *request.destinations]
    canonical_names, unknown = data.resolve_city_names(requested_names)
    if unknown:
        raise CityNotFoundError(unknown)

    source = canonical_names[0]
    destinations = canonical_names[1:]
    ensure_valid_coordinates(source, data.locations[source])
    for destination in destinations:
        validate_destination_data(destination, data.locations[destination])

    allowed = tuple(request.travel_modes) if request.travel_modes else ALL_MODES

    feasible_entries: list[tuple[int, _CandidateSpec, TripOptionOut]] = []
    seen_signatures: set[tuple] = set()
    minimum_required: int | None = None
    found_route = False

    for priority, spec in enumerate(_candidate_specs(allowed)):
        route = optimize_route(
            data,
            source,
            destinations,
            return_to_source=request.return_to_source,
            allowed_modes=spec.allowed_modes,
            objective=spec.objective,
            required_mode=spec.required_mode,
        )
        if route is None:
            continue

        found_route = True
        budgeted = build_budgeted_plan(
            route,
            data,
            total_days=request.days,
            total_budget=request.budget,
            preference=request.preference,
        )
        minimum_required = (
            budgeted.budget.minimum_required
            if minimum_required is None
            else min(minimum_required, budgeted.budget.minimum_required)
        )
        if not budgeted.feasible:
            continue

        signature = _route_signature(route)
        if signature in seen_signatures:
            continue
        seen_signatures.add(signature)
        feasible_entries.append((priority, spec, _option_out(spec, budgeted)))

    if not found_route:
        raise NoRouteError(
            source,
            destinations,
            [mode.value for mode in allowed],
        )
    if not feasible_entries or minimum_required is None:
        raise BudgetInfeasibleError(
            minimum_budget=minimum_required or 0,
            requested_budget=request.budget,
        )

    recommended_priority, _recommended_spec, recommended = min(
        feasible_entries,
        key=lambda entry: (
            entry[2].total_cost,
            entry[2].total_time_mins,
            entry[0],
        ),
    )
    recommended.recommended = True

    def option_sort_key(entry: tuple[int, _CandidateSpec, TripOptionOut]) -> tuple:
        priority, _spec, option = entry
        if priority == recommended_priority:
            group = 0
        elif option.id == "fastest":
            group = 1
        else:
            group = 2
        return (group, option.total_cost, option.total_time_mins, priority)

    ordered_options = [entry[2] for entry in sorted(feasible_entries, key=option_sort_key)]
    return TripPlanResponse(
        message=f"Generated {len(ordered_options)} plan option(s).",
        total_cost=recommended.total_cost,
        budget=recommended.budget,
        travel_route=recommended.travel_route,
        itinerary=recommended.itinerary,
        recommended_option_id=recommended.id,
        options=ordered_options,
    )
