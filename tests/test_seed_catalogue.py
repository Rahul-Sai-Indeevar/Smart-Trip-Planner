from copy import deepcopy
from datetime import time

import pytest

from image_pipeline import IMAGE_SELECTION, is_allowed_license
from planner.errors import PlanningError
from planner.schemas import TripRequest
from planner.service import build_trip_plan
from seed_data import (
    ACTIVITIES,
    ENRICHMENT_PATH,
    HOTELS,
    LOCATIONS,
    PUBLIC_TRIPS,
    ROUTES,
    build_planning_data_from_seed,
    load_catalogue_enrichment,
    load_seed_images,
    parse_clock_time,
    validate_catalogue_data,
    validate_catalogue_enrichment,
)


def test_curated_catalogue_passes_validation():
    validate_catalogue_data()

    names = {location["name"] for location in LOCATIONS}
    assert len(LOCATIONS) == 25
    assert {
        "Hyderabad",
        "Chennai",
        "Rameshwaram",
        "Madurai",
        "Thanjavur",
        "Ooty",
        "Port Blair",
        "Havelock Island",
        "Delhi",
        "Agra",
        "Jaipur",
        "Hampi",
        "Karaikudi",
        "Orchha",
        "Bhubaneswar",
        "Guwahati",
    } <= names
    assert len(ROUTES) >= 80
    assert len(HOTELS) == len(LOCATIONS) * 2
    assert len(ACTIVITIES) >= len(LOCATIONS) * 3
    assert len(PUBLIC_TRIPS) == 6


def test_every_seed_location_has_attributed_wikimedia_images():
    images = load_seed_images()
    by_location = {}
    for image in images:
        by_location.setdefault(image["location"], []).append(image)

    assert set(by_location) == {location["name"] for location in LOCATIONS}
    for location_name, location_images in by_location.items():
        assert len(location_images) >= 2
        assert sum(1 for image in location_images if image["is_primary"]) == 1
        for image in location_images:
            assert image["source_page_url"].startswith(
                "https://commons.wikimedia.org/wiki/File:"
            )
            assert image["url"].startswith("https://upload.wikimedia.org/")
            assert image["thumb_url"].startswith("https://")
            assert "picsum.photos" not in image["url"]
            assert image["author"]
            assert image["license_name"]
            assert is_allowed_license(image["license_name"], image["license_url"] or "")
            assert image["width"] > 0 and image["height"] > 0
            assert image["alt_text"]
            assert image["caption"]
            assert location_name in IMAGE_SELECTION


def test_image_cache_matches_the_curated_commons_selection():
    cached_titles = {image["file_title"] for image in load_seed_images()}
    selected_titles = {
        item["file_title"]
        for items in IMAGE_SELECTION.values()
        for item in items
    }
    assert cached_titles == selected_titles
    assert len(cached_titles) == 50


@pytest.mark.parametrize(
    "license_name,license_url",
    [
        ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0"),
        ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/"),
        ("Public domain", None),
        ("FAL", "https://artlibre.org/licence/lal/en/"),
    ],
)
def test_free_image_licences_are_accepted(license_name, license_url):
    assert is_allowed_license(license_name, license_url or "")


@pytest.mark.parametrize(
    "license_name,license_url",
    [
        ("All rights reserved", None),
        ("Non-free", "https://example.com/licence"),
        ("", None),
    ],
)
def test_restricted_image_licences_are_rejected(license_name, license_url):
    assert not is_allowed_license(license_name, license_url or "")


def test_validation_rejects_missing_attributed_images():
    images = load_seed_images()
    damaged = [image for image in images if image["location"] != "Rameshwaram"]
    with pytest.raises(ValueError, match="Rameshwaram needs at least two"):
        validate_catalogue_data(images=damaged)


def test_seed_network_connects_all_india_regions():
    adjacency = {location["name"]: set() for location in LOCATIONS}
    modes = set()
    for from_city, to_city, mode, _cost, _time in ROUTES:
        adjacency[from_city].add(to_city)
        adjacency[to_city].add(from_city)
        modes.add(mode)

    assert modes == {"FLIGHT", "TRAIN", "FERRY", "BUS", "ROAD"}
    assert "Port Blair" in adjacency["Chennai"]
    assert {"FLIGHT", "FERRY"} <= {
        mode
        for from_city, to_city, mode, _cost, _time in ROUTES
        if {from_city, to_city} == {"Chennai", "Port Blair"}
    }
    assert {mode for _f, _t, mode, _c, _m in ROUTES if {_f, _t} == {"Port Blair", "Havelock Island"}} == {"FERRY"}

    # The Tamil Nadu example can be reached by rail/road via intermediate cities.
    assert "Madurai" in adjacency["Rameshwaram"]
    assert "Coimbatore" in adjacency["Madurai"]
    assert "Ooty" in adjacency["Coimbatore"]


def test_tamil_nadu_example_covers_intermediate_cities_and_returns_home():
    data = build_planning_data_from_seed()
    plan = build_trip_plan(
        TripRequest(
            source="Hyderabad",
            destinations=["Chennai", "Rameshwaram", "Ooty"],
            days=6,
            budget=100_000,
            preference="historical",
        ),
        data,
    )

    route = [
        [leg.from_city, leg.to, leg.mode.value] for leg in plan.travel_route.legs
    ]
    visited = [route[0][0], *(leg_to for _from, leg_to, _mode in route)]
    assert visited[0] == visited[-1] == "Hyderabad"
    assert visited == [
        "Hyderabad",
        "Chennai",
        "Rameshwaram",
        "Madurai",
        "Coimbatore",
        "Ooty",
        "Coimbatore",
        "Hyderabad",
    ]
    assert route[1][2] == "TRAIN"
    assert route[4][2] == "ROAD"
    assert {"cheapest", "fastest", "only-train", "includes-bus"} <= {
        option.id for option in plan.options
    }
    recommended = next(option for option in plan.options if option.recommended)
    assert recommended.id == "cheapest"
    assert recommended.total_cost == plan.total_cost
    assert plan.total_cost <= 100_000
    assert [stop.city for stop in plan.itinerary] == ["Chennai", "Rameshwaram", "Ooty"]
    assert sum(stop.days for stop in plan.itinerary) == 6
    for stop in plan.itinerary:
        assert all("historical" in activity.tags for activity in stop.activities)


def test_andaman_example_compares_flight_and_ferry_options():
    data = build_planning_data_from_seed()
    plan = build_trip_plan(
        TripRequest(
            source="Hyderabad",
            destinations=["Port Blair"],
            days=4,
            budget=80_000,
            preference="any",
            travel_modes=["FLIGHT", "FERRY"],
        ),
        data,
    )
    options = {option.id: option for option in plan.options}
    assert {"cheapest", "fastest"} <= set(options)
    # Mode-only variants share a route signature with cheapest/fastest and are
    # deduplicated, so the comparison shows the two distinct itineraries.
    assert set(options) == {"cheapest", "fastest"}

    cheapest = options["cheapest"]
    fastest = options["fastest"]
    assert cheapest.recommended is True
    assert cheapest.total_cost <= fastest.total_cost
    assert fastest.total_time_mins < cheapest.total_time_mins
    assert "FERRY" in cheapest.modes
    assert "FLIGHT" in cheapest.modes
    assert set(fastest.modes) == {"FLIGHT"}
    assert all(option.total_cost <= 80_000 for option in plan.options)


def test_andaman_single_mode_filter_reports_explicit_no_route():
    data = build_planning_data_from_seed()
    with pytest.raises(PlanningError) as error:
        build_trip_plan(
            TripRequest(
                source="Hyderabad",
                destinations=["Port Blair"],
                days=4,
                budget=80_000,
                travel_modes=["FERRY"],
            ),
            data,
        )
    assert error.value.code == "NO_ROUTE"
    assert error.value.status_code == 404


def test_public_trips_are_demonstration_itineraries_with_connected_stops():
    assert len(PUBLIC_TRIPS) == 6
    slugs = [trip["slug"] for trip in PUBLIC_TRIPS]
    assert len(set(slugs)) == len(slugs)
    for trip in PUBLIC_TRIPS:
        assert trip["author_name"].startswith("Demo traveller:")
        assert sum(stop[1] for stop in trip["stops"]) == trip["days"]
        assert all(stop[1] > 0 for stop in trip["stops"])
        assert all(stop[2] for stop in trip["stops"])
        assert trip["budget_inr"] > 0
        assert set(trip["travel_modes"]) <= {"FLIGHT", "TRAIN", "FERRY", "BUS", "ROAD"}


def _enrichment_with_phase6a_samples():
    enrichment = deepcopy(load_catalogue_enrichment())
    city_to_slug = {location["name"]: location["slug"] for location in LOCATIONS}
    hotel = next(item for item in HOTELS if item[0] == "Hyderabad")
    activity = next(item for item in ACTIVITIES if item[0] == "Hyderabad")
    from_city, to_city, mode, _cost, _time_mins = ROUTES[0]
    enrichment["hotels"] = [
        {
            "location_slug": city_to_slug[hotel[0]],
            "hotel_name": hotel[1],
            "area": "Charminar",
            "amenities": ["Wi-Fi", "Breakfast"],
            "booking_note": "Indicative demo category; confirm current rates.",
            "source_url": "https://example.test/hyderabad-hotel-category",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "last_verified_at": "2026-12-23",
        }
    ]
    enrichment["activities"] = [
        {
            "location_slug": city_to_slug[activity[0]],
            "activity_name": activity[1],
            "description": "A guided walk through Hyderabad's old city lanes and bazaars.",
            "category": "heritage-walk",
            "opening_hours": "09:00–17:00",
            "closed_days": ["mon"],
            "booking_note": "Carry photo ID and arrive 15 minutes early.",
            "source_url": "https://example.test/hyderabad-activity-detail",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "last_verified_at": "2026-12-23",
        }
    ]
    enrichment["routes"] = [
        {
            "from": from_city,
            "to": to_city,
            "mode": mode,
            "service_notes": "Indicative route only; confirm timings before booking.",
            "source_url": "https://example.test/route-detail",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "last_verified_at": "2026-12-23",
        }
    ]
    enrichment["service_patterns"] = [
        {
            "from": from_city,
            "to": to_city,
            "mode": mode,
            "pattern_key": "daily-express",
            "service_name": "Example Express",
            "departures_per_day": 3,
            "first_departure": "06:00",
            "last_departure": "22:00",
            "operating_days": ["daily"],
            "notes": "Indicative frequency pattern; not a live timetable.",
            "source_url": "https://example.test/service-pattern",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "last_verified_at": "2026-12-23",
        }
    ]
    enrichment["nearby_excursions"] = [
        {
            "hub_slug": "chennai",
            "slug": "mahabalipuram",
            "name": "Mahabalipuram",
            "description": "A day trip to the Pallava-era shore temples and coastal sculpture.",
            "themes": ["heritage", "coastal"],
            "distance_km": 55.0,
            "travel_time_mins": 90,
            "ideal_duration_hours": 6,
            "best_season": "November–February",
            "source_url": "https://en.wikipedia.org/wiki/Mamallapuram",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "last_verified_at": "2026-12-23",
        }
    ]
    return enrichment


def test_catalogue_enrichment_profiles_cover_every_location():
    assert ENRICHMENT_PATH.exists()
    enrichment = load_catalogue_enrichment()
    profiles = enrichment["locations"]

    assert {profile["slug"] for profile in profiles} == {
        location["slug"] for location in LOCATIONS
    }
    for profile in profiles:
        assert profile["coverage_level"] == "full"
        assert profile["region"]
        assert profile["themes"]
        assert profile["best_season"]
        assert profile["ideal_days"]
        assert profile["budget_tier"]
        assert profile["last_verified_at"] == enrichment["verified_at"]
    validate_catalogue_enrichment(enrichment)


def test_enrichment_validation_accepts_phase6a_rows():
    enrichment = _enrichment_with_phase6a_samples()

    validate_catalogue_data(enrichment=enrichment)
    assert parse_clock_time("06:00") == time(6, 0)


def test_phase6b_enrichment_populates_curated_depth_with_provenance():
    enrichment = load_catalogue_enrichment()
    validate_catalogue_enrichment(enrichment)

    slug_by_city = {location["name"]: location["slug"] for location in LOCATIONS}
    hotel_keys = {
        (slug_by_city[city], name) for city, name, _type, _cost in HOTELS
    }
    activity_keys = {
        (slug_by_city[city], name) for city, name, _cost, _tags, _hours in ACTIVITIES
    }
    assert len(hotel_keys) == 50
    assert len(activity_keys) == 100

    assert {
        (item["location_slug"], item["hotel_name"]) for item in enrichment["hotels"]
    } == hotel_keys
    assert {
        (item["location_slug"], item["activity_name"])
        for item in enrichment["activities"]
    } == activity_keys
    assert all(item["area"] and item["booking_note"] for item in enrichment["hotels"])
    assert all(
        item["description"] and item["category"] and item["booking_note"]
        for item in enrichment["activities"]
    )

    # Every new underrated destination has directional route guidance.
    new_cities = {"Hampi", "Karaikudi", "Orchha", "Bhubaneswar", "Guwahati"}
    expected_route_directions = {
        (origin, destination, mode)
        for from_city, to_city, mode, _cost, _time in ROUTES
        if {from_city, to_city} & new_cities
        for origin, destination in ((from_city, to_city), (to_city, from_city))
    }
    route_directions = {
        (item["from"], item["to"], item["mode"]) for item in enrichment["routes"]
    }
    assert expected_route_directions <= route_directions
    assert len(enrichment["routes"]) >= 120
    assert all(
        item["service_notes"] and item["source_url"] for item in enrichment["routes"]
    )

    patterns = enrichment["service_patterns"]
    assert len(patterns) >= 100
    pattern_directions = {
        (item["from"], item["to"], item["mode"]) for item in patterns
    }
    assert pattern_directions <= route_directions
    assert all(item["mode"] != "ROAD" for item in patterns)
    assert all(item["notes"] for item in patterns)
    assert all(
        "Indicative planning window only" in item["notes"] for item in patterns
    )
    assert all(
        item.get("frequency_minutes") is not None
        and item.get("first_departure")
        and item.get("last_departure")
        for item in patterns
    )
    assert all(
        "flight number" in item["notes"] or "train number" in item["notes"]
        or "operator" in item["notes"]
        for item in patterns
    )

    hubs = {item["hub_slug"] for item in enrichment["nearby_excursions"]}
    assert hubs == {location["slug"] for location in LOCATIONS}
    assert len(enrichment["nearby_excursions"]) >= 40
    for item in enrichment["nearby_excursions"]:
        assert item["description"]
        assert item["themes"]
        assert item["source_url"].startswith("https://")
        assert item["last_verified_at"] == enrichment["verified_at"]
        assert item["slug"] not in {location["slug"] for location in LOCATIONS}

    for section in (
        "hotels",
        "activities",
        "routes",
        "service_patterns",
        "nearby_excursions",
    ):
        for item in enrichment[section]:
            assert item["source_url"].startswith("https://")
            assert item["last_verified_at"] == enrichment["verified_at"]


def test_enrichment_validation_rejects_missing_or_unknown_location_profiles():
    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"] = enrichment["locations"][1:]
    with pytest.raises(ValueError, match="missing location profiles"):
        validate_catalogue_enrichment(enrichment)

    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"][0]["slug"] = "atlantis"
    with pytest.raises(ValueError, match="unknown slug"):
        validate_catalogue_enrichment(enrichment)


def test_enrichment_validation_rejects_invalid_location_metadata_and_hub_cycles():
    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"][0]["themes"] = ["Heritage"]
    with pytest.raises(ValueError, match="invalid theme token"):
        validate_catalogue_enrichment(enrichment)

    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"][0]["budget_tier"] = "luxury"
    with pytest.raises(ValueError, match="unsupported budget_tier"):
        validate_catalogue_enrichment(enrichment)

    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"][0]["best_season"] = None
    with pytest.raises(ValueError, match="needs best_season, ideal_days and budget_tier"):
        validate_catalogue_enrichment(enrichment)

    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"][0]["nearest_hub_slug"] = enrichment["locations"][0]["slug"]
    with pytest.raises(ValueError, match="nearest_hub_slug"):
        validate_catalogue_enrichment(enrichment)

    enrichment = deepcopy(load_catalogue_enrichment())
    enrichment["locations"][0]["nearest_hub_slug"] = "chennai"
    next(
        profile for profile in enrichment["locations"] if profile["slug"] == "chennai"
    )["nearest_hub_slug"] = "hyderabad"
    with pytest.raises(ValueError, match="nearest_hub_slug references form a cycle"):
        validate_catalogue_enrichment(enrichment)


def test_enrichment_validation_rejects_unknown_details_and_bad_provenance():
    enrichment = _enrichment_with_phase6a_samples()
    enrichment["hotels"][0]["hotel_name"] = "Not a seeded hotel"
    with pytest.raises(ValueError, match="unknown hotel"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["hotels"][0]["source_url"] = "javascript:alert(1)"
    with pytest.raises(ValueError, match="invalid source_url"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["activities"][0]["activity_name"] = "Not a seeded activity"
    with pytest.raises(ValueError, match="unknown activity"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["activities"][0]["last_verified_at"] = "23-12-2026"
    with pytest.raises(ValueError, match="ISO last_verified_at"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["routes"][0]["from"] = "Atlantis"
    with pytest.raises(ValueError, match="unknown city"):
        validate_catalogue_enrichment(enrichment)


def test_phase7c_all_base_and_enrichment_rows_include_public_licence():
    for location in LOCATIONS:
        assert location["license_name"] == "CC BY-SA 4.0"
        assert location["license_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"

    enrichment = load_catalogue_enrichment()
    for section in (
        "hotels",
        "activities",
        "routes",
        "service_patterns",
        "nearby_excursions",
    ):
        for item in enrichment[section]:
            assert item["license_name"] == "CC BY-SA 4.0"
            assert item["license_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"


def test_phase7d_non_full_profiles_cannot_claim_deep_details():
    enrichment = deepcopy(load_catalogue_enrichment())
    profile = next(
        item for item in enrichment["locations"] if item["slug"] == "chennai"
    )
    profile["coverage_level"] = "standard"
    profile["best_season"] = None
    profile["ideal_days"] = None
    profile["budget_tier"] = None
    with pytest.raises(ValueError, match="requires a full coverage destination"):
        validate_catalogue_enrichment(enrichment)

    enrichment = deepcopy(load_catalogue_enrichment())
    profile = next(
        item for item in enrichment["locations"] if item["slug"] == "hampi"
    )
    profile["coverage_level"] = "basic"
    profile["best_season"] = None
    profile["ideal_days"] = None
    profile["budget_tier"] = None
    with pytest.raises(ValueError, match="requires a full coverage"):
        validate_catalogue_enrichment(enrichment)


def test_phase7c_missing_or_non_public_licences_are_rejected():
    locations = deepcopy(LOCATIONS)
    locations[0].pop("license_name")
    with pytest.raises(ValueError, match="missing license_name"):
        validate_catalogue_data(locations=locations)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["hotels"][0].pop("license_name")
    with pytest.raises(ValueError, match="needs a public license_name"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["activities"][0]["license_name"] = "All rights reserved"
    with pytest.raises(ValueError, match="public licence"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["routes"][0]["license_url"] = "javascript:alert(1)"
    with pytest.raises(ValueError, match="license_url has an invalid source_url"):
        validate_catalogue_enrichment(enrichment)


def test_enrichment_validation_rejects_invalid_service_patterns():
    enrichment = _enrichment_with_phase6a_samples()
    enrichment["service_patterns"][0]["first_departure"] = "25:00"
    with pytest.raises(ValueError, match="24-hour HH:MM"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    pattern = enrichment["service_patterns"][0]
    pattern["departures_per_day"] = None
    pattern["first_departure"] = None
    pattern["last_departure"] = None
    with pytest.raises(ValueError, match="at least one schedule indicator"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["service_patterns"].append(deepcopy(enrichment["service_patterns"][0]))
    with pytest.raises(ValueError, match="Duplicate service pattern"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["service_patterns"][0]["mode"] = "SPACESHIP"
    with pytest.raises(ValueError, match="unsupported mode"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["service_patterns"][0]["operating_days"] = ["daily", "mon"]
    with pytest.raises(ValueError, match="cannot combine daily with weekdays"):
        validate_catalogue_enrichment(enrichment)


def test_enrichment_validation_rejects_invalid_nearby_excursions():
    enrichment = _enrichment_with_phase6a_samples()
    enrichment["nearby_excursions"][0]["slug"] = "chennai"
    with pytest.raises(ValueError, match="must not duplicate a location slug"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["nearby_excursions"][0]["distance_km"] = -1
    with pytest.raises(ValueError, match="distance_km"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["nearby_excursions"][0]["travel_time_mins"] = 0
    with pytest.raises(ValueError, match="travel_time_mins"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["nearby_excursions"][0]["hub_slug"] = "atlantis"
    with pytest.raises(ValueError, match="unknown hub_slug"):
        validate_catalogue_enrichment(enrichment)

    enrichment = _enrichment_with_phase6a_samples()
    enrichment["nearby_excursions"][0]["source_url"] = ""
    with pytest.raises(ValueError, match="source_url provenance"):
        validate_catalogue_enrichment(enrichment)
