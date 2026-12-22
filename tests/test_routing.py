from planner.domain import TransportMode
from planner.routing import optimize_route, shortest_path
from tests.planning_fixtures import demo_planning_data, make_location, make_planning_data


ALL = frozenset(TransportMode)


def test_cheapest_and_fastest_paths_between_two_cities():
    data = demo_planning_data()

    cheapest = shortest_path(data, "Hyderabad", "Chennai", ALL, "cost")
    fastest = shortest_path(data, "Hyderabad", "Chennai", ALL, "time")

    assert cheapest is not None
    assert [leg.mode for leg in cheapest.legs] == [TransportMode.TRAIN]
    assert cheapest.cost == 1200
    assert cheapest.time_mins == 840

    assert fastest is not None
    assert [leg.mode for leg in fastest.legs] == [TransportMode.FLIGHT]
    assert fastest.cost == 4500
    assert fastest.time_mins == 90


def test_allowed_modes_restrict_paths():
    data = demo_planning_data()

    flight_only = shortest_path(
        data, "Hyderabad", "Chennai", frozenset({TransportMode.FLIGHT}), "cost"
    )
    ferry_only = shortest_path(
        data, "Hyderabad", "Chennai", frozenset({TransportMode.FERRY}), "cost"
    )

    assert flight_only is not None
    assert [leg.mode for leg in flight_only.legs] == [TransportMode.FLIGHT]
    assert ferry_only is None


def test_shortest_path_can_use_intermediate_cities():
    data = demo_planning_data()

    route = shortest_path(
        data,
        "Hyderabad",
        "Port Blair",
        ALL,
        "cost",
    )

    assert route is not None
    assert [(leg.from_city, leg.to) for leg in route.legs] == [
        ("Hyderabad", "Chennai"),
        ("Chennai", "Port Blair"),
    ]
    assert route.cost == 5200


def test_required_mode_forces_a_detour_when_it_is_more_expensive():
    locations = [
        make_location("A"),
        make_location("B"),
        make_location("D"),
    ]
    edges = [
        ("A", "B", TransportMode.FLIGHT, 100, 60),
        ("B", "D", TransportMode.FLIGHT, 100, 60),
        ("B", "D", TransportMode.FERRY, 500, 600),
    ]
    data = make_planning_data(locations, edges)

    cheapest = optimize_route(
        data,
        "A",
        ["D"],
        return_to_source=False,
        allowed_modes=ALL,
        objective="cost",
    )
    ferry_required = optimize_route(
        data,
        "A",
        ["D"],
        return_to_source=False,
        allowed_modes=frozenset({TransportMode.FLIGHT, TransportMode.FERRY}),
        objective="cost",
        required_mode=TransportMode.FERRY,
    )

    assert cheapest is not None
    assert cheapest.total_cost == 200
    assert TransportMode.FERRY not in cheapest.modes

    assert ferry_required is not None
    assert ferry_required.total_cost == 600
    assert TransportMode.FERRY in ferry_required.modes


def test_round_trip_adds_return_leg_and_one_way_omits_it():
    data = demo_planning_data()

    round_trip = optimize_route(
        data,
        "Hyderabad",
        ["Chennai", "Ooty"],
        return_to_source=True,
        allowed_modes=ALL,
        objective="cost",
    )
    one_way = optimize_route(
        data,
        "Hyderabad",
        ["Chennai", "Ooty"],
        return_to_source=False,
        allowed_modes=ALL,
        objective="cost",
    )

    assert round_trip is not None
    assert round_trip.legs[0].from_city == "Hyderabad"
    assert round_trip.legs[-1].to == "Hyderabad"
    assert round_trip.total_cost == sum(leg.cost for leg in round_trip.legs)

    assert one_way is not None
    assert one_way.legs[-1].to != "Hyderabad"
    assert one_way.total_cost < round_trip.total_cost


def test_optimizer_reorders_destinations_for_lower_total_cost():
    locations = [make_location(name) for name in ("S", "A", "B")]
    edges = [
        ("S", "A", TransportMode.ROAD, 10, 10),
        ("A", "B", TransportMode.ROAD, 10, 10),
        ("B", "S", TransportMode.ROAD, 10, 10),
        ("S", "B", TransportMode.ROAD, 1, 1),
        ("B", "A", TransportMode.ROAD, 100, 100),
        ("A", "S", TransportMode.ROAD, 1, 1),
    ]
    data = make_planning_data(locations, edges)

    route = optimize_route(
        data,
        "S",
        ["B", "A"],
        return_to_source=True,
        allowed_modes=ALL,
        objective="cost",
    )

    assert route is not None
    assert route.destinations == ("A", "B")
    assert route.total_cost == 30
    assert [leg.to for leg in route.legs] == ["A", "B", "S"]


def test_fastest_objective_can_pick_a_different_order():
    locations = [make_location(name) for name in ("S", "A", "B")]
    edges = [
        # S -> A -> B -> S: cheap, slow
        ("S", "A", TransportMode.ROAD, 1, 100),
        ("A", "B", TransportMode.ROAD, 1, 100),
        ("B", "S", TransportMode.ROAD, 1, 100),
        # S -> B -> A -> S: expensive, fast
        ("S", "B", TransportMode.FLIGHT, 100, 1),
        ("B", "A", TransportMode.FLIGHT, 100, 1),
        ("A", "S", TransportMode.FLIGHT, 100, 1),
    ]
    data = make_planning_data(locations, edges)

    cheapest = optimize_route(
        data,
        "S",
        ["B", "A"],
        return_to_source=True,
        allowed_modes=ALL,
        objective="cost",
    )
    fastest = optimize_route(
        data,
        "S",
        ["B", "A"],
        return_to_source=True,
        allowed_modes=ALL,
        objective="time",
    )

    assert cheapest is not None and cheapest.destinations == ("A", "B")
    assert fastest is not None and fastest.destinations == ("B", "A")
    assert fastest.total_time_mins == 3
    assert fastest.total_cost == 300


def test_return_leg_can_satisfy_required_mode():
    locations = [make_location(name) for name in ("S", "A")]
    edges = [
        ("S", "A", TransportMode.BUS, 50, 60),
        ("A", "S", TransportMode.FERRY, 80, 300),
    ]
    data = make_planning_data(locations, edges)

    route = optimize_route(
        data,
        "S",
        ["A"],
        return_to_source=True,
        allowed_modes=ALL,
        objective="cost",
        required_mode=TransportMode.FERRY,
    )

    assert route is not None
    assert route.total_cost == 130
    assert [leg.mode for leg in route.legs] == [TransportMode.BUS, TransportMode.FERRY]
