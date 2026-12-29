from datetime import date, time

import pytest

from planner.domain import TransportMode
from planner.repository import (
    PostgresPlanningRepository,
    build_catalogue_facets_from_rows,
    build_location_cards,
    build_location_details,
    build_location_summaries,
    build_planning_data,
    build_public_trips,
    build_service_patterns,
)


def test_build_planning_data_from_relational_rows():
    locations = [
        {
            "name": "Hyderabad",
            "lat": 17.385,
            "lon": 78.486,
            "avg_food_cost_per_day": 800,
        },
        {
            "name": "Chennai",
            "slug": "chennai",
            "state": "Tamil Nadu",
            "lat": 13.082,
            "lon": 80.270,
            "coverage_level": "standard",
            "ideal_days": 3,
            "avg_food_cost_per_day": 700,
        },
    ]
    hotels = [
        {"city": "Chennai", "name": "Budget Stay", "type": "Budget", "cost_per_night": 900},
        {"city": "Chennai", "name": "Missing Cost", "type": "Luxury", "cost_per_night": None},
        {"city": "Unknown", "name": "Orphan Hotel", "type": None, "cost_per_night": 100},
    ]
    activities = [
        {
            "city": "Chennai",
            "name": "Beach Walk",
            "cost": 0,
            "tags": ["relaxation"],
            "duration_hours": 2,
        },
        {
            "city": "Chennai",
            "name": "Generic Tour",
            "cost": 500,
            "tags": None,
            "duration_hours": None,
        },
    ]
    routes = [
        {
            "from_city": "Hyderabad",
            "to_city": "Chennai",
            "mode": "TRAIN",
            "cost": 1200,
            "time_mins": 840,
        },
        {
            "from_city": "Chennai",
            "to_city": "Hyderabad",
            "mode": "flight",
            "cost": 4500,
            "time_mins": 90,
        },
        {
            "from_city": "Hyderabad",
            "to_city": "Chennai",
            "mode": "SPACESHIP",
            "cost": 1,
            "time_mins": 1,
        },
        {
            "from_city": "Chennai",
            "to_city": "Atlantis",
            "mode": "BUS",
            "cost": 100,
            "time_mins": 120,
        },
        {
            "from_city": "Chennai",
            "to_city": "Hyderabad",
            "mode": "BUS",
            "cost": -1,
            "time_mins": 120,
        },
    ]

    data = build_planning_data(locations, hotels, activities, routes)

    assert set(data.locations) == {"Hyderabad", "Chennai"}
    chennai = data.locations["Chennai"]
    assert chennai.avg_food_cost_per_day == 700
    assert chennai.slug == "chennai"
    assert chennai.state == "Tamil Nadu"
    assert chennai.coverage_level == "standard"
    assert chennai.ideal_days == 3
    hyderabad = data.locations["Hyderabad"]
    assert hyderabad.slug is None
    assert hyderabad.state is None
    assert hyderabad.coverage_level == "full"
    assert hyderabad.ideal_days is None
    assert [hotel.name for hotel in chennai.hotels] == ["Budget Stay", "Missing Cost"]
    assert chennai.hotels[1].cost_per_night is None
    assert chennai.activities[0].tags == ("relaxation",)
    assert chennai.activities[1].tags == ()

    outbound = data.adjacency["Hyderabad"]
    assert len(outbound) == 1
    assert outbound[0].to == "Chennai"
    assert outbound[0].mode == TransportMode.TRAIN
    inbound = data.adjacency["Chennai"]
    assert len(inbound) == 1
    assert inbound[0].mode == TransportMode.FLIGHT


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeConnection:
    def __init__(self, row):
        self._row = row
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return _FakeResult(self._row)


def test_location_description_uses_parameterized_query(monkeypatch):
    repository = PostgresPlanningRepository("postgresql://example")
    connection = _FakeConnection({"description": "A coastal city."})
    monkeypatch.setattr(repository, "_connect", lambda: connection)

    description = repository.get_location_description("Chennai")

    assert description == "A coastal city."
    assert connection.calls[0][1] == ("Chennai",)
    assert "description" in connection.calls[0][0]


def test_missing_location_description_returns_none(monkeypatch):
    repository = PostgresPlanningRepository("postgresql://example")
    connection = _FakeConnection(None)
    monkeypatch.setattr(repository, "_connect", lambda: connection)

    assert repository.get_location_description("Unknown") is None


def test_nearest_plan_ready_query_filters_on_full_coverage(monkeypatch):
    repository = PostgresPlanningRepository("postgresql://example")
    connection = _FakeConnection(None)
    monkeypatch.setattr(repository, "_connect", lambda: connection)

    assert (
        repository.nearest_catalogue_location(
            lat=19.88,
            lon=75.32,
            plan_ready_only=True,
        )
        is None
    )
    assert "coverage_level = 'full'" in connection.calls[0][0]
    assert connection.calls[0][1] == [19.88, 75.32, 19.88]


def _image_row(location_id=1, *, primary=True, order=1):
    return {
        "location_id": location_id,
        "file_title": f"File:Photo_{order}.jpg",
        "url": f"https://upload.wikimedia.org/wikipedia/commons/photo_{order}.jpg",
        "thumb_url": f"https://thumb.wikimedia.org/wikipedia/commons/photo_{order}.jpg",
        "width": 1600,
        "height": 1000,
        "alt_text": f"Destination photo {order}",
        "caption": f"Caption {order}",
        "author": "Photographer",
        "license_name": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
        "source_page_url": f"https://commons.wikimedia.org/wiki/File:Photo_{order}.jpg",
        "is_primary": primary,
        "sort_order": order,
    }


def test_build_location_details_maps_images_and_orders_trip_stops():
    location_row = {
        "id": 1,
        "name": "Chennai",
        "slug": "chennai",
        "state": "Tamil Nadu",
        "lat": "13.083",
        "lon": 80.270,
        "description": "A city beside the Bay of Bengal.",
        "source_url": "https://en.wikipedia.org/wiki/Chennai",
        "currency": "INR",
        "price_checked_at": "2026-12-23",
        "region": "South India",
        "themes": ["heritage", "food", "city", "coastal"],
        "highlights": [
            {
                "name": "Kapaleeshwarar Temple",
                "category": "heritage",
                "description": "A Dravidian temple in Mylapore.",
                "source_url": "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple",
            },
            {
                "name": "Missing source highlight",
                "category": "heritage",
                "description": "This malformed row should be skipped.",
                "source_url": None,
            },
        ],
        "coverage_level": "full",
        "best_season": "November–February",
        "ideal_days": 3,
        "budget_tier": "midrange",
        "avg_food_cost_per_day": 950,
        "last_verified_at": "2026-12-23",
        "source_url": "https://en.wikipedia.org/wiki/Chennai",
        "license_name": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
    }
    image_rows = [_image_row(primary=True, order=1), _image_row(primary=False, order=2)]
    trip_rows = [
        {
            "id": 7,
            "slug": "demo-circuit",
            "title": "Demo circuit",
            "author_name": "Demo traveller: Priya",
            "summary": "A demo trip.",
            "days": 4,
            "budget_inr": "42000",
            "travel_modes": ["TRAIN", "SPACESHIP", "TRAIN"],
            "is_demo": True,
        }
    ]
    stop_rows = [
        {
            "trip_id": 7,
            "city": "Madurai",
            "position": 2,
            "days": 2,
            "highlights": ["Meenakshi Temple"],
        },
        {
            "trip_id": "7",
            "city": "Chennai",
            "position": 1,
            "days": 2,
            "highlights": ["Marina Beach", "", None],
        },
    ]

    hotel_rows = [
        {
            "name": "Chennai Budget Stay",
            "type": "Budget",
            "cost_per_night": "900",
            "area": "Egmore / Chennai Central",
            "amenities": ["Wi-Fi (confirm)", "", None],
            "booking_note": "Demo category; confirm current amenities.",
            "source_url": "https://en.wikipedia.org/wiki/Chennai",
            "last_verified_at": "2026-12-23",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
        },
        {"name": "", "type": "Budget", "cost_per_night": 700},
    ]
    activity_rows = [
        {
            "name": "Marina Beach Walk",
            "cost": "0",
            "tags": ["relaxation", "scenery"],
            "duration_hours": "1.5",
            "description": "Stroll the long Marina Beach promenade.",
            "category": "beach-walk",
            "opening_hours": None,
            "closed_days": None,
            "booking_note": "Check local sea warnings.",
            "source_url": "https://en.wikipedia.org/wiki/Marina_Beach",
            "last_verified_at": "2026-12-23",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
        }
    ]
    excursion_rows = [
        {
            "slug": "mahabalipuram",
            "name": "Mahabalipuram",
            "description": "Pallava-era shore temples along the coast.",
            "themes": ["heritage", "coastal"],
            "distance_km": "55.0",
            "travel_time_mins": "90",
            "ideal_duration_hours": "6",
            "best_season": "November–February",
            "source_url": "https://en.wikipedia.org/wiki/Mamallapuram",
            "last_verified_at": "2026-12-23",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
        },
        {"slug": "missing-source", "name": "Bad row", "source_url": None},
    ]

    details = build_location_details(
        location_row,
        image_rows,
        trip_rows,
        stop_rows,
        hotel_rows,
        activity_rows,
        excursion_rows,
    )

    assert details.name == "Chennai"
    assert details.lat == 13.083
    assert details.price_checked_at == date(2026, 12, 23)
    assert details.region == "South India"
    assert details.themes == ("heritage", "food", "city", "coastal")
    assert len(details.highlights) == 1
    assert details.highlights[0].name == "Kapaleeshwarar Temple"
    assert details.highlights[0].category == "heritage"
    assert details.highlights[0].source_url == (
        "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple"
    )
    assert details.coverage_level == "full"
    assert details.details_limited is False
    assert details.best_season == "November–February"
    assert details.ideal_days == 3
    assert details.budget_tier == "midrange"
    assert details.avg_food_cost_per_day == 950
    assert details.last_verified_at == date(2026, 12, 23)
    assert details.license_name == "CC BY-SA 4.0"
    assert details.license_url == "https://creativecommons.org/licenses/by-sa/4.0"
    assert len(details.images) == 2
    assert details.primary_image is details.images[0]
    assert details.primary_image.attribution == (
        "Photographer (CC BY-SA 4.0), via Wikimedia Commons"
    )
    assert len(details.public_trips) == 1
    trip = details.public_trips[0]
    assert trip.budget_inr == 42000
    assert trip.travel_modes == (TransportMode.TRAIN,)
    assert [stop.city for stop in trip.stops] == ["Chennai", "Madurai"]
    assert trip.stops[0].highlights == ("Marina Beach",)

    assert len(details.hotels) == 1
    hotel = details.hotels[0]
    assert hotel.name == "Chennai Budget Stay"
    assert hotel.cost_per_night == 900
    assert hotel.amenities == ("Wi-Fi (confirm)",)
    assert hotel.source_url == "https://en.wikipedia.org/wiki/Chennai"
    assert hotel.last_verified_at == date(2026, 12, 23)
    assert hotel.license_name == "CC BY-SA 4.0"
    assert hotel.license_url == "https://creativecommons.org/licenses/by-sa/4.0"

    assert len(details.activities) == 1
    activity = details.activities[0]
    assert activity.name == "Marina Beach Walk"
    assert activity.cost == 0
    assert activity.tags == ("relaxation", "scenery")
    assert activity.duration_hours == 1.5
    assert activity.category == "beach-walk"
    assert activity.closed_days == ()
    assert activity.license_name == "CC BY-SA 4.0"
    assert activity.license_url == "https://creativecommons.org/licenses/by-sa/4.0"

    assert len(details.nearby_excursions) == 1
    excursion = details.nearby_excursions[0]
    assert excursion.slug == "mahabalipuram"
    assert excursion.themes == ("heritage", "coastal")
    assert excursion.distance_km == 55.0
    assert excursion.travel_time_mins == 90
    assert excursion.ideal_duration_hours == 6.0
    assert excursion.source_url == "https://en.wikipedia.org/wiki/Mamallapuram"
    assert excursion.license_name == "CC BY-SA 4.0"
    assert excursion.license_url == "https://creativecommons.org/licenses/by-sa/4.0"


@pytest.mark.parametrize("coverage_level", ["standard", "basic", "unexpected-tier"])
def test_build_location_details_hides_deep_details_unless_full(coverage_level):
    location_row = {
        "name": "Sparse City",
        "slug": "sparse-city",
        "state": "Rajasthan",
        "description": "A sparse destination profile with only core curated fields.",
        "source_url": "https://example.test/sparse-city",
        "license_name": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
        "last_verified_at": "2026-12-23",
        "currency": "INR",
        "region": "North India",
        "themes": ["heritage"],
        "highlights": [
            {
                "name": "Sparse Fort",
                "category": "heritage",
                "description": "A curated highlight that remains visible for sparse profiles.",
                "source_url": "https://example.test/sparse-city/fort",
            }
        ],
        "coverage_level": coverage_level,
        "best_season": None,
        "ideal_days": None,
        "budget_tier": None,
    }
    details = build_location_details(
        location_row,
        [_image_row(primary=True, order=1)],
        [],
        [],
        [{"name": "Should Not Appear", "cost_per_night": 1000}],
        [{"name": "Should Not Appear", "cost": 0, "tags": ["heritage"]}],
        [{"slug": "should-not-appear", "name": "Hidden", "source_url": "https://example.test/x"}],
    )

    assert details.coverage_level in {"standard", "basic"}
    assert details.details_limited is True
    assert details.hotels == ()
    assert details.activities == ()
    assert details.nearby_excursions == ()
    assert details.description == location_row["description"]
    assert details.images and len(details.images) == 1
    assert len(details.highlights) == 1
    assert details.highlights[0].name == "Sparse Fort"
    assert details.license_name == "CC BY-SA 4.0"


def test_build_public_trips_handles_empty_and_invalid_stops():
    trip_rows = [
        {
            "id": 1,
            "slug": "demo",
            "title": "Demo",
            "author_name": "Demo traveller",
            "summary": "Summary",
            "days": 3,
            "budget_inr": 10000,
            "travel_modes": None,
            "is_demo": True,
        }
    ]
    stop_rows = [
        {"trip_id": 1, "city": "Chennai", "position": 1, "days": 0, "highlights": []},
        {"trip_id": 1, "city": "Madurai", "position": 2, "days": 3, "highlights": []},
    ]

    trips = build_public_trips(trip_rows, stop_rows)

    assert len(trips) == 1
    assert trips[0].travel_modes == ()
    assert [stop.city for stop in trips[0].stops] == ["Madurai"]


def test_build_location_cards_picks_primary_image_and_trip_counts():
    location_rows = [
        {
            "id": 1,
            "name": "Chennai",
            "slug": "chennai",
            "state": "Tamil Nadu",
            "lat": 13.083,
            "lon": 80.270,
            "description": "Chennai description",
            "currency": "INR",
            "price_checked_at": "2026-12-23",
            "region": "South India",
            "themes": ["heritage", "coastal"],
            "coverage_level": "full",
            "best_season": "November–February",
            "ideal_days": 3,
            "budget_tier": "midrange",
            "last_verified_at": "2026-12-23",
        },
        {
            "id": 2,
            "name": "Ooty",
            "slug": "ooty",
            "state": "Tamil Nadu",
            "lat": 11.410,
            "lon": 76.695,
            "description": None,
            "currency": "INR",
            "price_checked_at": None,
        },
    ]
    image_rows = [
        _image_row(location_id=1, primary=False, order=2),
        _image_row(location_id=1, primary=True, order=1),
    ]
    count_rows = [{"location_id": 1, "public_trip_count": 3}]

    cards = build_location_cards(location_rows, image_rows, count_rows)

    assert [card.name for card in cards] == ["Chennai", "Ooty"]
    assert cards[0].primary_image.file_title == "File:Photo_1.jpg"
    assert cards[0].public_trip_count == 3
    assert cards[0].region == "South India"
    assert cards[0].themes == ("heritage", "coastal")
    assert cards[0].coverage_level == "full"
    assert cards[0].best_season == "November–February"
    assert cards[0].ideal_days == 3
    assert cards[0].budget_tier == "midrange"
    assert cards[0].last_verified_at == date(2026, 12, 23)
    assert cards[1].primary_image is None
    assert cards[1].public_trip_count == 0
    assert cards[1].themes == ()
    assert cards[1].coverage_level == "full"
    assert cards[1].best_season is None
    assert cards[1].last_verified_at is None


def test_build_location_summaries_maps_lightweight_rows_and_skips_blank_names():
    rows = [
        {
            "name": "Chennai",
            "slug": "chennai",
            "state": "Tamil Nadu",
            "lat": "13.083",
            "lon": 80.270,
            "region": "South India",
            "themes": ["heritage", "", None, "coastal"],
            "coverage_level": "full",
            "best_season": "November–February",
            "ideal_days": "3",
            "budget_tier": "midrange",
            "source_url": "https://en.wikipedia.org/wiki/Chennai",
            "last_verified_at": "2026-12-23",
        },
        {
            "name": "Basic Stop",
            "slug": "basic-stop",
            "lat": None,
            "lon": None,
            "themes": None,
            "coverage_level": None,
        },
        {"name": "", "slug": "blank"},
    ]

    summaries = build_location_summaries(rows)

    assert [summary.name for summary in summaries] == ["Chennai", "Basic Stop"]
    chennai = summaries[0]
    assert chennai.slug == "chennai"
    assert chennai.lat == 13.083
    assert chennai.lon == 80.270
    assert chennai.region == "South India"
    assert chennai.themes == ("heritage", "coastal")
    assert chennai.coverage_level == "full"
    assert chennai.best_season == "November–February"
    assert chennai.ideal_days == 3
    assert chennai.budget_tier == "midrange"
    assert chennai.source_url == "https://en.wikipedia.org/wiki/Chennai"
    assert chennai.last_verified_at == date(2026, 12, 23)
    basic = summaries[1]
    assert basic.coverage_level == "full"
    assert basic.themes == ()
    assert basic.lat is None and basic.lon is None


def test_build_catalogue_facets_from_aggregate_rows_is_stable():
    facets = build_catalogue_facets_from_rows(
        [
            {"kind": "total", "value": "4"},
            {"kind": "region", "value": "West India"},
            {"kind": "region", "value": " South India "},
            {"kind": "region", "value": "Northeast India"},
            {"kind": "region", "value": ""},
            {"kind": "theme", "value": "heritage"},
            {"kind": "theme", "value": "beach"},
            {"kind": "theme", "value": "Heritage"},
            {"kind": "season", "value": "October–February"},
            {"kind": "season", "value": "November–February"},
            {"kind": "budget", "value": "premium"},
            {"kind": "budget", "value": "budget"},
            {"kind": "budget", "value": "midrange"},
            {"kind": "budget", "value": "custom"},
            {"kind": "ignored", "value": "value"},
            {"kind": "theme", "value": None},
        ]
    )

    assert facets["total"] == 4
    assert facets["regions"] == ["Northeast India", "South India", "West India"]
    assert facets["themes"] == ["beach", "Heritage", "heritage"]
    assert facets["seasons"] == ["November–February", "October–February"]
    assert facets["budget_tiers"] == ["budget", "midrange", "premium", "custom"]


def test_build_catalogue_facets_handles_empty_rows():
    assert build_catalogue_facets_from_rows([]) == {
        "total": 0,
        "regions": [],
        "themes": [],
        "seasons": [],
        "budget_tiers": [],
    }


def test_build_service_patterns_maps_indicative_windows_and_skips_bad_rows():
    rows = [
        {
            "from_city": "Chennai",
            "to_city": "Rameshwaram",
            "mode": "train",
            "pattern_key": "train-indicative-window",
            "service_name": "Day and overnight rail services (indicative)",
            "frequency_minutes": "180",
            "departures_per_day": None,
            "first_departure": time(5, 30),
            "last_departure": time(22, 0),
            "operating_days": ["daily"],
            "notes": "Indicative planning window only.",
            "source_url": "https://en.wikipedia.org/wiki/Rameswaram",
            "last_verified_at": "2026-12-23",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
        },
        {
            "from_city": "Chennai",
            "to_city": "Rameshwaram",
            "mode": "SPACESHIP",
            "pattern_key": "bad-mode",
            "service_name": "Bad",
            "source_url": "https://example.test/source",
            "last_verified_at": "2026-12-23",
        },
        {
            "from_city": "Chennai",
            "to_city": "Rameshwaram",
            "mode": "BUS",
            "pattern_key": "missing-source",
            "service_name": "Bad",
            "last_verified_at": "2026-12-23",
        },
    ]

    patterns = build_service_patterns(rows)

    assert len(patterns) == 1
    pattern = patterns[0]
    assert pattern.from_city == "Chennai"
    assert pattern.to_city == "Rameshwaram"
    assert pattern.mode is TransportMode.TRAIN
    assert pattern.pattern_key == "train-indicative-window"
    assert pattern.frequency_minutes == 180
    assert pattern.departures_per_day is None
    assert pattern.first_departure == time(5, 30)
    assert pattern.last_departure == time(22, 0)
    assert pattern.operating_days == ("daily",)
    assert pattern.source_url == "https://en.wikipedia.org/wiki/Rameswaram"
    assert pattern.last_verified_at == date(2026, 12, 23)
    assert pattern.license_name == "CC BY-SA 4.0"
    assert pattern.license_url == "https://creativecommons.org/licenses/by-sa/4.0"


def test_missing_location_details_returns_none(monkeypatch):
    repository = PostgresPlanningRepository("postgresql://example")
    connection = _FakeConnection(None)
    monkeypatch.setattr(repository, "_connect", lambda: connection)

    assert repository.get_location_details("Unknown") is None
    assert connection.calls[0][1] == ("Unknown",)
    assert "lower(name) = lower(%s)" in connection.calls[0][0]
