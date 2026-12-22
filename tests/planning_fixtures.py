from __future__ import annotations

from planner.domain import Activity, Hotel, Location, PlanningData, TravelEdge, TransportMode


def make_location(
    name: str,
    *,
    food_cost: int | None = 700,
    hotels: tuple[tuple[str, int | None], ...] = (("Budget Stay", 800),),
    activities: tuple[tuple[str, int | None, tuple[str, ...], float | None], ...] = (),
    lat: float | None = 15.0,
    lon: float | None = 80.0,
) -> Location:
    return Location(
        name=name,
        lat=lat,
        lon=lon,
        avg_food_cost_per_day=food_cost,
        hotels=tuple(
            Hotel(name=hotel_name, type="Budget", cost_per_night=cost)
            for hotel_name, cost in hotels
        ),
        activities=tuple(
            Activity(name=activity_name, cost=cost, tags=tags, duration_hours=hours)
            for activity_name, cost, tags, hours in activities
        ),
    )


def make_planning_data(
    locations: list[Location],
    edges: list[tuple[str, str, TransportMode, int, int]],
) -> PlanningData:
    adjacency: dict[str, list[TravelEdge]] = {}
    for origin, target, mode, cost, time_mins in edges:
        adjacency.setdefault(origin, []).append(
            TravelEdge(to=target, mode=mode, cost=cost, time_mins=time_mins)
        )
    return PlanningData(
        locations={location.name: location for location in locations},
        adjacency={city: tuple(items) for city, items in adjacency.items()},
    )


def demo_planning_data() -> PlanningData:
    locations = [
        make_location(
            "Hyderabad",
            food_cost=800,
            hotels=(("Deccan Inn", 900), ("Charminar Grand", 2800)),
            activities=(("Charminar Walk", 200, ("historical",), 2),),
            lat=17.385,
            lon=78.486,
        ),
        make_location(
            "Chennai",
            food_cost=700,
            hotels=(("Chennai Budget Stay", 900), ("Marina Hotel", 2500)),
            activities=(
                ("Surfing at Covelong", 1500, ("adventure", "water"), 3),
                ("Marina Beach Walk", 0, ("relaxation",), 2),
            ),
            lat=13.082,
            lon=80.270,
        ),
        make_location(
            "Rameshwaram",
            food_cost=600,
            hotels=(("Pilgrim Rest House", 600),),
            activities=(("Ramanathaswamy Temple", 100, ("historical",), 2),),
            lat=9.287,
            lon=79.312,
        ),
        make_location(
            "Ooty",
            food_cost=600,
            hotels=(("Backpacker Hostel Ooty", 500), ("Tea Estate Resort", 5000)),
            activities=(
                ("Botanical Gardens", 40, ("scenery", "nature"), 2),
                ("Nilgiri Mountain Railway", 300, ("scenery", "historical"), 4),
            ),
            lat=11.410,
            lon=76.695,
        ),
        make_location(
            "Port Blair",
            food_cost=1000,
            hotels=(("Islander Guest House", 1200), ("SeaShell Resort", 8000)),
            activities=(
                ("Havelock Scuba Diving", 3500, ("adventure", "water"), 3),
                ("Cellular Jail Tour", 50, ("historical", "culture"), 2),
                ("Radhanagar Beach Sunset", 0, ("scenery", "relaxation"), 2),
            ),
            lat=11.623,
            lon=92.726,
        ),
    ]

    edges: list[tuple[str, str, TransportMode, int, int]] = []

    def add_both(a: str, b: str, mode: TransportMode, cost: int, time_mins: int) -> None:
        edges.append((a, b, mode, cost, time_mins))
        edges.append((b, a, mode, cost, time_mins))

    add_both("Hyderabad", "Chennai", TransportMode.FLIGHT, 4500, 90)
    add_both("Hyderabad", "Chennai", TransportMode.TRAIN, 1200, 840)
    add_both("Chennai", "Rameshwaram", TransportMode.TRAIN, 400, 360)
    add_both("Chennai", "Rameshwaram", TransportMode.BUS, 600, 480)
    add_both("Rameshwaram", "Ooty", TransportMode.BUS, 1200, 720)
    add_both("Chennai", "Ooty", TransportMode.BUS, 800, 600)
    add_both("Ooty", "Hyderabad", TransportMode.FLIGHT, 5200, 190)
    add_both("Ooty", "Hyderabad", TransportMode.TRAIN, 1800, 1200)
    add_both("Chennai", "Port Blair", TransportMode.FLIGHT, 7000, 150)
    add_both("Chennai", "Port Blair", TransportMode.FERRY, 4000, 3600)

    return make_planning_data(locations, edges)
