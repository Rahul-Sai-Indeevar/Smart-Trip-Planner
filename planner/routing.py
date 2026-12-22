"""Graph routing and bounded exact destination-order optimization."""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Literal

from planner.domain import Leg, PlanningData, RouteSolution, TransportMode


Objective = Literal["cost", "time"]


@dataclass(frozen=True)
class Segment:
    legs: tuple[Leg, ...]
    cost: int
    time_mins: int


@dataclass(frozen=True)
class _DpState:
    cost: int
    time_mins: int
    order: tuple[int, ...]
    legs: tuple[Leg, ...]


def shortest_path(
    data: PlanningData,
    start: str,
    end: str,
    allowed_modes: frozenset[TransportMode],
    objective: Objective,
    required_mode: TransportMode | None = None,
    initial_used: bool = False,
    require_used: bool = False,
    blocked_nodes: frozenset[str] = frozenset(),
) -> Segment | None:
    """Find the cheapest or fastest path with Dijkstra over (city, used-mode) states.

    Edges with invalid (negative) costs or non-positive travel times are ignored.
    When required_mode is set, state tracks whether that mode has been used.
    blocked_nodes prevents passing through other requested stops mid-segment.
    """
    if not allowed_modes:
        return None
    if required_mode is not None and required_mode not in allowed_modes:
        return None

    track_mode = required_mode is not None
    start_used = bool(initial_used) if track_mode else False
    target_used = True if (track_mode and require_used) else None

    start_state = (start, start_used)
    # Heap and distances carry (primary, secondary) so objectives are deterministic.
    heap: list[tuple[int, int, str, bool]] = [(0, 0, start, start_used)]
    best: dict[tuple[str, bool], tuple[int, int]] = {start_state: (0, 0)}
    previous: dict[tuple[str, bool], tuple[tuple[str, bool], Leg]] = {}
    end_state: tuple[str, bool] | None = None

    while heap:
        primary, secondary, node, used = heapq.heappop(heap)
        if best.get((node, used)) != (primary, secondary):
            continue
        if node == end and (target_used is None or used == target_used):
            end_state = (node, used)
            break

        for edge in data.adjacency.get(node, ()):
            if edge.mode not in allowed_modes:
                continue
            if edge.cost < 0 or edge.time_mins <= 0:
                continue

            next_used = (used or edge.mode == required_mode) if track_mode else False
            next_node = edge.to
            if next_node not in data.locations or next_node in blocked_nodes:
                continue

            if objective == "cost":
                next_score = (primary + edge.cost, secondary + edge.time_mins)
            else:
                next_score = (primary + edge.time_mins, secondary + edge.cost)

            next_state = (next_node, next_used)
            if next_score >= best.get(next_state, (10**18, 10**18)):
                continue

            from_loc = data.locations[node]
            to_loc = data.locations[next_node]
            leg = Leg(
                from_city=node,
                from_lat=from_loc.lat,
                from_lon=from_loc.lon,
                to=next_node,
                to_lat=to_loc.lat,
                to_lon=to_loc.lon,
                mode=edge.mode,
                cost=edge.cost,
                time_mins=edge.time_mins,
            )
            best[next_state] = next_score
            previous[next_state] = ((node, used), leg)
            heapq.heappush(heap, (next_score[0], next_score[1], next_node, next_used))

    if end_state is None:
        return None

    legs_reversed: list[Leg] = []
    cursor = end_state
    while cursor != start_state:
        prev_state, leg = previous[cursor]
        legs_reversed.append(leg)
        cursor = prev_state

    legs = tuple(reversed(legs_reversed))
    total_cost = sum(leg.cost for leg in legs)
    total_time = sum(leg.time_mins for leg in legs)
    return Segment(legs=legs, cost=total_cost, time_mins=total_time)


def _state_key(state: _DpState, objective: Objective) -> tuple:
    if objective == "cost":
        return (state.cost, state.time_mins, state.order)
    return (state.time_mins, state.cost, state.order)


def _update_state(
    states: dict[tuple[int, int, bool], _DpState],
    key: tuple[int, int, bool],
    candidate: _DpState,
    objective: Objective,
) -> None:
    current = states.get(key)
    if current is None or _state_key(candidate, objective) < _state_key(current, objective):
        states[key] = candidate


def _append_segment(state: _DpState, segment: Segment, next_dest: int | None = None) -> _DpState:
    order = state.order if next_dest is None else state.order + (next_dest,)
    return _DpState(
        cost=state.cost + segment.cost,
        time_mins=state.time_mins + segment.time_mins,
        order=order,
        legs=state.legs + segment.legs,
    )


def optimize_route(
    data: PlanningData,
    source: str,
    destinations: list[str],
    *,
    return_to_source: bool,
    allowed_modes: frozenset[TransportMode],
    objective: Objective,
    required_mode: TransportMode | None = None,
) -> RouteSolution | None:
    """Choose the optimal destination order and pairwise paths using Held-Karp DP.

    Complexity is O(2^N * N^2) segment transitions, bounded by the request-level
    destination limit. Dijkstra handles intermediate cities and unbounded graph hops.
    When required_mode is set, the final route must use that mode at least once.
    """
    if not destinations or not allowed_modes:
        return None
    if required_mode is not None and required_mode not in allowed_modes:
        return None

    segment_cache: dict[
        tuple[str, str, bool, frozenset[str]], tuple[tuple[bool, Segment], ...]
    ] = {}

    def blocked_for(mask: int, origin: str, target: str) -> frozenset[str]:
        """Block unvisited stops (and the source) as mid-segment shortcuts."""
        blocked = {
            name
            for index, name in enumerate(destinations)
            if name != target
            and not (mask & (1 << index))
            and name != origin
        }
        if target != source and origin != source:
            blocked.add(source)
        blocked.discard(origin)
        blocked.discard(target)
        return frozenset(blocked)

    def segment_options(
        origin: str,
        target: str,
        used_in: bool,
        blocked_nodes: frozenset[str],
    ) -> tuple[tuple[bool, Segment], ...]:
        cache_key = (origin, target, used_in, blocked_nodes)
        cached = segment_cache.get(cache_key)
        if cached is not None:
            return cached

        options: list[tuple[bool, Segment]] = []
        if required_mode is None:
            segment = shortest_path(
                data,
                origin,
                target,
                allowed_modes,
                objective,
                blocked_nodes=blocked_nodes,
            )
            if segment is not None:
                options.append((False, segment))
        elif used_in:
            segment = shortest_path(
                data,
                origin,
                target,
                allowed_modes,
                objective,
                initial_used=True,
                blocked_nodes=blocked_nodes,
            )
            if segment is not None:
                options.append((True, segment))
        else:
            avoid_segment = shortest_path(
                data,
                origin,
                target,
                allowed_modes - {required_mode},
                objective,
                blocked_nodes=blocked_nodes,
            )
            if avoid_segment is not None:
                options.append((False, avoid_segment))

            required_segment = shortest_path(
                data,
                origin,
                target,
                allowed_modes,
                objective,
                required_mode=required_mode,
                initial_used=False,
                require_used=True,
                blocked_nodes=blocked_nodes,
            )
            if required_segment is not None:
                options.append((True, required_segment))

        result = tuple(options)
        segment_cache[cache_key] = result
        return result

    n = len(destinations)
    full_mask = (1 << n) - 1
    states: dict[tuple[int, int, bool], _DpState] = {}

    for index, city in enumerate(destinations):
        blocked = blocked_for(0, source, city)
        for used_after, segment in segment_options(source, city, False, blocked):
            candidate = _DpState(
                cost=segment.cost,
                time_mins=segment.time_mins,
                order=(index,),
                legs=segment.legs,
            )
            _update_state(states, (1 << index, index, used_after), candidate, objective)

    for mask in range(1, full_mask + 1):
        if mask == full_mask:
            continue
        for (state_mask, last, used), state in list(states.items()):
            if state_mask != mask:
                continue
            for next_index in range(n):
                if mask & (1 << next_index):
                    continue
                target_city = destinations[next_index]
                blocked = blocked_for(mask, destinations[last], target_city)
                for used_after, segment in segment_options(
                    destinations[last], target_city, used, blocked
                ):
                    candidate = _append_segment(state, segment, next_index)
                    key = (mask | (1 << next_index), next_index, used_after)
                    _update_state(states, key, candidate, objective)

    best_state: _DpState | None = None
    for (mask, last, used), state in states.items():
        if mask != full_mask:
            continue

        if return_to_source:
            blocked = blocked_for(mask, destinations[last], source)
            for final_used, segment in segment_options(
                destinations[last], source, used, blocked
            ):
                if required_mode is not None and not final_used:
                    continue
                candidate = _append_segment(state, segment)
                if best_state is None or _state_key(candidate, objective) < _state_key(
                    best_state, objective
                ):
                    best_state = candidate
        else:
            if required_mode is not None and not used:
                continue
            if best_state is None or _state_key(state, objective) < _state_key(
                best_state, objective
            ):
                best_state = state

    if best_state is None:
        return None

    ordered_destinations = tuple(destinations[index] for index in best_state.order)
    return RouteSolution(
        destinations=ordered_destinations,
        legs=best_state.legs,
        total_cost=best_state.cost,
        total_time_mins=best_state.time_mins,
    )
