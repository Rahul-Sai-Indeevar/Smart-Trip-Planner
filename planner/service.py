"""Trip-planning use case: validate data, route, budget and assemble alternatives."""

from __future__ import annotations

import math
from dataclasses import dataclass

from planner.budgeting import (
    build_budgeted_plan,
    ensure_valid_coordinates,
    validate_destination_data,
)
from planner.domain import BudgetedPlan, Location, PlanningData, RouteSolution
from planner.errors import (
    BudgetInfeasibleError,
    CityNotFoundError,
    MissingPlanningDataError,
    NoRouteError,
    PlanningUnavailableError,
)
from planner.routing import Objective, optimize_route
from planner.schemas import (
    MODE_LABELS,
    ActivityOut,
    BudgetBreakdownOut,
    BudgetGuidanceOut,
    HotelOut,
    ItineraryStopOut,
    LegOut,
    NearbyPlaceSuggestionOut,
    RouteOut,
    TimeGuidanceOut,
    TransportMode,
    TripGuidanceOut,
    TripOptionOut,
    TripPlanResponse,
    TripRequest,
)


ALL_MODES: tuple[TransportMode, ...] = tuple(TransportMode)
NEARBY_SUGGESTION_LIMIT = 3
NEARBY_MAX_DISTANCE_KM = 750.0
BUDGET_SURPLUS_NOTE_MIN_ABSOLUTE = 5000
BUDGET_SURPLUS_NOTE_MIN_PERCENT = 10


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


@dataclass(frozen=True)
class _NearbyPlace:
    name: str
    slug: str | None
    state: str | None
    distance_km: float
    ideal_days: int | None
    nearest_to: str | None = None


def _has_coordinates(location: Location) -> bool:
    return (
        location.lat is not None
        and location.lon is not None
        and math.isfinite(location.lat)
        and math.isfinite(location.lon)
    )


def _haversine_km(origin: Location, target: Location) -> float:
    lat1 = math.radians(float(origin.lat))
    lon1 = math.radians(float(origin.lon))
    lat2 = math.radians(float(target.lat))
    lon2 = math.radians(float(target.lon))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, value)))


def _is_plan_ready_candidate(data: PlanningData, location: Location) -> bool:
    if location.coverage_level != "full" or not _has_coordinates(location):
        return False
    try:
        validate_destination_data(location.name, location)
    except MissingPlanningDataError:
        return False
    # A candidate must be able to complete its own leg of a return loop.
    return bool(data.adjacency.get(location.name))


def _nearby_plan_ready_places(
    data: PlanningData,
    anchors: list[tuple[str, Location]],
    *,
    exclude_names: set[str],
    limit: int = NEARBY_SUGGESTION_LIMIT,
    max_distance_km: float | None = None,
    include_anchor: bool = False,
) -> list[_NearbyPlace]:
    usable_anchors = [
        (name, location) for name, location in anchors if _has_coordinates(location)
    ]
    if not usable_anchors:
        return []
    scored: list[tuple[float, str, str | None, Location]] = []
    for candidate in data.locations.values():
        if candidate.name in exclude_names:
            continue
        if not _is_plan_ready_candidate(data, candidate):
            continue
        anchor_name, distance = min(
            (
                (name, _haversine_km(location, candidate))
                for name, location in usable_anchors
            ),
            key=lambda item: (item[1], item[0].casefold()),
        )
        if max_distance_km is not None and distance > max_distance_km:
            continue
        scored.append((distance, candidate.name.casefold(), anchor_name, candidate))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [
        _NearbyPlace(
            name=candidate.name,
            slug=candidate.slug,
            state=candidate.state,
            distance_km=round(distance, 1),
            ideal_days=candidate.ideal_days,
            nearest_to=anchor_name if include_anchor else None,
        )
        for distance, _name_key, anchor_name, candidate in scored[:limit]
    ]


def _nearby_place_payload(place: _NearbyPlace) -> dict:
    return {
        "name": place.name,
        "slug": place.slug,
        "state": place.state,
        "distance_km": place.distance_km,
        "ideal_days": place.ideal_days,
    }


def _ensure_planning_coverage(
    data: PlanningData,
    source: str,
    destinations: list[str],
) -> None:
    requested_names = {source, *destinations}
    for city in [source, *destinations]:
        location = data.locations[city]
        if location.coverage_level == "full":
            continue
        nearby = _nearby_plan_ready_places(
            data,
            [(city, location)],
            exclude_names=requested_names,
        )
        raise PlanningUnavailableError(
            city,
            location.coverage_level,
            [_nearby_place_payload(place) for place in nearby],
        )


def _build_budget_guidance(
    request: TripRequest,
    options: list[TripOptionOut],
) -> BudgetGuidanceOut:
    recommended = max(option.total_cost for option in options)
    surplus = max(0, request.budget - recommended)
    note = None
    threshold = max(
        BUDGET_SURPLUS_NOTE_MIN_ABSOLUTE,
        recommended * BUDGET_SURPLUS_NOTE_MIN_PERCENT // 100,
    )
    if surplus >= threshold:
        note = (
            "Your entered budget is above the highest calculated cost across these "
            "route options, even with premium transport choices. Consider setting "
            "it to the recommended trip budget instead; the spare amount could go "
            "toward upgraded stays, more dining and recreation, or a nearby side "
            "trip if you have extra days."
        )
    return BudgetGuidanceOut(
        requested=request.budget,
        recommended=recommended,
        surplus=surplus,
        note=note,
    )


def _build_time_guidance(
    request: TripRequest,
    data: PlanningData,
    source: str,
    destinations: list[str],
) -> TimeGuidanceOut:
    ideal_values = [data.locations[city].ideal_days for city in destinations]
    if any(value is None or value < 1 for value in ideal_values):
        return TimeGuidanceOut(requested_days=request.days)
    ideal_days = sum(int(value) for value in ideal_values)
    extra_days = max(0, request.days - ideal_days)
    if extra_days <= 0:
        return TimeGuidanceOut(
            requested_days=request.days,
            ideal_days=ideal_days,
            extra_days=0,
        )

    anchors = [(city, data.locations[city]) for city in destinations]
    nearby = _nearby_plan_ready_places(
        data,
        anchors,
        exclude_names={source, *destinations},
        max_distance_km=NEARBY_MAX_DISTANCE_KM,
        include_anchor=True,
    )
    ideal_word = "day" if ideal_days == 1 else "days"
    extra_word = "day" if extra_days == 1 else "days"
    if nearby:
        follow_up = (
            "Consider the nearby places below or a slower pace; adding a stop may "
            "require extra transport and stay budget."
        )
    else:
        follow_up = (
            "Consider a slower pace or another destination; adding a stop may "
            "require extra transport and stay budget."
        )
    note = (
        f"Your selected stops are usually comfortably covered in {ideal_days} "
        f"{ideal_word}, so you have {extra_days} extra {extra_word}. {follow_up}"
    )
    return TimeGuidanceOut(
        requested_days=request.days,
        ideal_days=ideal_days,
        extra_days=extra_days,
        note=note,
        nearby_places=[
            NearbyPlaceSuggestionOut(
                name=place.name,
                slug=place.slug,
                state=place.state,
                distance_km=place.distance_km,
                ideal_days=place.ideal_days,
                nearest_to=place.nearest_to,
            )
            for place in nearby
        ],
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
    _ensure_planning_coverage(data, source, destinations)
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
    guidance = TripGuidanceOut(
        budget=_build_budget_guidance(request, ordered_options),
        time=_build_time_guidance(request, data, source, destinations),
    )
    return TripPlanResponse(
        message=f"Generated {len(ordered_options)} plan option(s).",
        total_cost=recommended.total_cost,
        budget=recommended.budget,
        travel_route=recommended.travel_route,
        itinerary=recommended.itinerary,
        recommended_option_id=recommended.id,
        options=ordered_options,
        guidance=guidance,
    )
