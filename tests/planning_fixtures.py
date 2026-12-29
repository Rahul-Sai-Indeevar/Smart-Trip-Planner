from __future__ import annotations

from datetime import date, time

from planner.domain import (
    Activity,
    ActivityDetail,
    Hotel,
    HotelDetail,
    Location,
    LocationCard,
    LocationContext,
    LocationDetails,
    LocationHighlight,
    LocationImage,
    NearbyExcursion,
    PlanningData,
    PublicTrip,
    PublicTripStop,
    ServicePattern,
    TravelEdge,
    TransportMode,
)


def make_location(
    name: str,
    *,
    food_cost: int | None = 700,
    hotels: tuple[tuple[str, int | None], ...] = (("Budget Stay", 800),),
    activities: tuple[tuple[str, int | None, tuple[str, ...], float | None], ...] = (),
    lat: float | None = 15.0,
    lon: float | None = 80.0,
    slug: str | None = None,
    state: str | None = None,
    coverage_level: str = "full",
    ideal_days: int | None = None,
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
        slug=slug if slug is not None else name.casefold().replace(" ", "-"),
        state=state,
        coverage_level=coverage_level,
        ideal_days=ideal_days,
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
            state="Telangana",
            ideal_days=2,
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
            state="Tamil Nadu",
            ideal_days=3,
        ),
        make_location(
            "Rameshwaram",
            food_cost=600,
            hotels=(("Pilgrim Rest House", 600),),
            activities=(("Ramanathaswamy Temple", 100, ("historical",), 2),),
            lat=9.287,
            lon=79.312,
            state="Tamil Nadu",
            ideal_days=2,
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
            state="Tamil Nadu",
            ideal_days=3,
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
            state="Andaman and Nicobar Islands",
            ideal_days=3,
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


def demo_location_image(
    *,
    is_primary: bool = True,
    sort_order: int = 1,
    caption: str = "Marina Beach",
) -> LocationImage:
    filename = "Marina_Beach.jpg" if is_primary else "Kapaleeshwarar_Temple.jpg"
    return LocationImage(
        file_title=f"File:{filename}",
        url=f"https://upload.wikimedia.org/wikipedia/commons/test/{filename}",
        thumb_url=f"https://thumb.wikimedia.org/wikipedia/commons/thumb/test/{filename}/1280px-{filename}",
        width=1600,
        height=1067,
        alt_text=f"Photo of {caption}",
        caption=caption,
        author="Test Photographer",
        license_name="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0",
        source_page_url=f"https://commons.wikimedia.org/wiki/File:{filename}",
        is_primary=is_primary,
        sort_order=sort_order,
    )


def demo_public_trip() -> PublicTrip:
    return PublicTrip(
        slug="tamil-nadu-demo-circuit",
        title="Tamil Nadu temples and coast",
        author_name="Demo traveller: Priya",
        summary="A demo rail-and-road circuit through Tamil Nadu.",
        days=6,
        budget_inr=42000,
        travel_modes=(TransportMode.TRAIN, TransportMode.BUS),
        is_demo=True,
        stops=(
            PublicTripStop(
                city="Chennai",
                days=2,
                highlights=("Marina Beach", "Kapaleeshwarar Temple"),
            ),
            PublicTripStop(
                city="Rameshwaram",
                days=2,
                highlights=("Ramanathaswamy Temple", "Pamban Bridge"),
            ),
            PublicTripStop(
                city="Madurai",
                days=2,
                highlights=("Meenakshi Amman Temple",),
            ),
        ),
    )


def demo_location_contexts() -> list[LocationContext]:
    return [
        LocationContext(
            name="Hyderabad",
            state="Telangana",
            description="A historic Deccan city known for Charminar and its old-quarter food lanes.",
            source_url="https://example.test/hyderabad",
        ),
        LocationContext(
            name="Chennai",
            state="Tamil Nadu",
            description="A coastal city with long beaches, temple streets and a lively arts scene.",
            source_url="https://example.test/chennai",
        ),
        LocationContext(
            name="Rameshwaram",
            state="Tamil Nadu",
            description="An island pilgrimage town with long causeways and temple corridors near the sea.",
            source_url="https://example.test/rameshwaram",
        ),
        LocationContext(
            name="Ooty",
            state="Tamil Nadu",
            description="A hill station of tea slopes, botanical gardens and a heritage mountain railway.",
            source_url="https://example.test/ooty",
        ),
        LocationContext(
            name="Port Blair",
            state="Andaman and Nicobar Islands",
            description="An island gateway with beaches, coral reefs and layered colonial-era history.",
            source_url="https://example.test/port-blair",
        ),
    ]


def demo_location_details() -> LocationDetails:
    return LocationDetails(
        name="Chennai",
        slug="chennai",
        state="Tamil Nadu",
        lat=13.083,
        lon=80.270,
        description="A city beside the Bay of Bengal.",
        source_url="https://en.wikipedia.org/wiki/Chennai",
        currency="INR",
        price_checked_at=date(2026, 12, 23),
        images=(
            demo_location_image(is_primary=True, sort_order=1),
            demo_location_image(
                is_primary=False,
                sort_order=2,
                caption="Kapaleeshwarar Temple",
            ),
        ),
        public_trips=(demo_public_trip(),),
        hotels=(
            HotelDetail(
                name="Chennai Budget Stay",
                type="Budget",
                cost_per_night=900,
                area="Egmore / Chennai Central",
                amenities=("Wi-Fi (confirm)", "Hot water (confirm)"),
                booking_note="Demo budget category; confirm current amenities and taxes.",
                source_url="https://en.wikipedia.org/wiki/Chennai",
                last_verified_at=date(2026, 12, 23),
                license_name="CC BY-SA 4.0",
                license_url="https://creativecommons.org/licenses/by-sa/4.0/",
            ),
        ),
        activities=(
            ActivityDetail(
                name="Kapaleeshwarar Temple and Mylapore Walk",
                cost=0,
                tags=("heritage", "culture"),
                duration_hours=2.0,
                description="Walk the temple gopuram and Mylapore's flower and coffee streets.",
                category="heritage-walk",
                booking_note="Check current temple timings and dress rules.",
                source_url="https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple",
                last_verified_at=date(2026, 12, 23),
                license_name="CC BY-SA 4.0",
                license_url="https://creativecommons.org/licenses/by-sa/4.0/",
            ),
        ),
        nearby_excursions=(
            NearbyExcursion(
                slug="mahabalipuram",
                name="Mahabalipuram",
                description="Pallava-era shore temples and rock-cut reliefs along the coast.",
                themes=("heritage", "coastal"),
                distance_km=55.0,
                travel_time_mins=90,
                ideal_duration_hours=6.0,
                best_season="November–February",
                source_url="https://en.wikipedia.org/wiki/Mamallapuram",
                last_verified_at=date(2026, 12, 23),
                license_name="CC BY-SA 4.0",
                license_url="https://creativecommons.org/licenses/by-sa/4.0/",
            ),
        ),
        region="South India",
        themes=("heritage", "food", "city", "coastal"),
        highlights=(
            LocationHighlight(
                name="Kapaleeshwarar Temple",
                description="A Dravidian temple in Mylapore with a painted gopuram and tank.",
                category="heritage",
                source_url="https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple",
            ),
            LocationHighlight(
                name="Marina Beach",
                description="A long city beach promenade facing the Bay of Bengal.",
                category="coast",
                source_url="https://en.wikipedia.org/wiki/Marina_Beach",
            ),
        ),
        coverage_level="full",
        best_season="November–February",
        ideal_days=3,
        budget_tier="midrange",
        avg_food_cost_per_day=1200,
        last_verified_at=date(2026, 12, 23),
        license_name="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
    )


def demo_location_card() -> LocationCard:
    return LocationCard(
        name="Chennai",
        slug="chennai",
        state="Tamil Nadu",
        lat=13.083,
        lon=80.270,
        description="A city beside the Bay of Bengal.",
        currency="INR",
        price_checked_at=date(2026, 12, 23),
        primary_image=demo_location_image(),
        public_trip_count=2,
        region="South India",
        themes=("heritage", "food", "city", "coastal"),
        coverage_level="full",
        best_season="November–February",
        ideal_days=3,
        budget_tier="midrange",
        avg_food_cost_per_day=1200,
        last_verified_at=date(2026, 12, 23),
    )


def demo_service_pattern(**overrides) -> ServicePattern:
    values = {
        "from_city": "Chennai",
        "to_city": "Rameshwaram",
        "mode": TransportMode.TRAIN,
        "pattern_key": "train-indicative-window",
        "service_name": "Day and overnight rail services (indicative)",
        "frequency_minutes": 180,
        "departures_per_day": None,
        "first_departure": time(5, 30),
        "last_departure": time(22, 0),
        "operating_days": ("daily",),
        "notes": "Indicative planning window only; confirm timings before booking.",
        "source_url": "https://en.wikipedia.org/wiki/Rameswaram",
        "last_verified_at": date(2026, 12, 23),
        "license_name": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    }
    values.update(overrides)
    return ServicePattern(**values)
