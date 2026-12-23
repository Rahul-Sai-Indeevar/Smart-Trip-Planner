import pytest

from image_pipeline import IMAGE_SELECTION, is_allowed_license
from planner.errors import PlanningError
from planner.schemas import TripRequest
from planner.service import build_trip_plan
from seed_data import (
    ACTIVITIES,
    HOTELS,
    LOCATIONS,
    PUBLIC_TRIPS,
    ROUTES,
    build_planning_data_from_seed,
    load_seed_images,
    validate_catalogue_data,
)


def test_curated_catalogue_passes_validation():
    validate_catalogue_data()

    names = {location["name"] for location in LOCATIONS}
    assert len(LOCATIONS) == 20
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
    assert len(cached_titles) == 40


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
