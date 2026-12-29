import logging
from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
from config import CatalogueSettings
from planner.ai import genai as ai_genai
from planner.auth import AuthenticatedUser
from planner.catalogue import (
    catalogue_facets,
    filter_location_cards,
    paginate_location_cards,
)
from planner.domain import (
    CatalogueRecommendations,
    LocationRecommendation,
    LocationSummary,
    PlanningData,
)
from planner.content import PRICING_NOTE
from planner.schemas import TransportMode, TripRequest
from tests.planning_fixtures import (
    demo_location_card,
    demo_location_details,
    demo_planning_data,
    demo_public_trip,
    demo_service_pattern,
    make_location,
)


def _summary_from_card(card) -> LocationSummary:
    return LocationSummary(
        name=card.name,
        slug=card.slug,
        state=card.state,
        lat=card.lat,
        lon=card.lon,
        region=card.region,
        themes=card.themes,
        coverage_level=card.coverage_level,
        best_season=card.best_season,
        ideal_days=card.ideal_days,
        budget_tier=card.budget_tier,
        avg_food_cost_per_day=card.avg_food_cost_per_day,
        source_url=getattr(card, "source_url", None),
        last_verified_at=card.last_verified_at,
    )


class FakeRepository:
    def __init__(
        self,
        data=None,
        error: Exception | None = None,
        description: str | None = None,
        *,
        details=None,
        cards=None,
        trips=None,
        patterns=None,
        patterns_error: Exception | None = None,
        recommendations=None,
    ):
        self.data = data
        self.error = error
        self.description = description
        self.details = details
        self.cards = [] if cards is None else cards
        self.trips = [] if trips is None else trips
        self.patterns = [] if patterns is None else patterns
        self.patterns_error = patterns_error
        self.recommendations = recommendations
        self.last_service_query = None
        self.last_catalogue_query = None
        self.last_recommendations_query = None
        self.calls = {
            "load_snapshot": 0,
            "get_location_details": 0,
            "list_location_cards": 0,
            "list_public_trips": 0,
            "list_service_patterns": 0,
            "browse_catalogue_locations": 0,
            "list_catalogue_suggestions": 0,
            "list_catalogue_map_markers": 0,
            "nearest_catalogue_location": 0,
            "get_catalogue_facets": 0,
            "get_catalogue_recommendations": 0,
        }

    def _raise_error(self):
        if self.error is not None:
            raise self.error

    def load_snapshot(self):
        self.calls["load_snapshot"] += 1
        if self.error is not None:
            raise self.error
        return self.data

    def get_location_description(self, location_name: str):
        return self.description

    def get_location_details(self, location_name: str):
        self.calls["get_location_details"] += 1
        if self.error is not None:
            raise self.error
        return self.details

    def list_location_cards(self):
        self.calls["list_location_cards"] += 1
        self._raise_error()
        return self.cards

    def browse_catalogue_locations(
        self,
        *,
        q=None,
        region=None,
        theme=None,
        season=None,
        budget_tier=None,
        max_days=None,
        page=1,
        page_size=12,
    ):
        self.calls["browse_catalogue_locations"] += 1
        self.last_catalogue_query = {
            "q": q,
            "region": region,
            "theme": theme,
            "season": season,
            "budget_tier": budget_tier,
            "max_days": max_days,
            "page": page,
            "page_size": page_size,
        }
        self._raise_error()
        matched = filter_location_cards(
            self.cards,
            q=q,
            region=region,
            theme=theme,
            season=season,
            budget_tier=budget_tier,
            max_days=max_days,
        )
        page_items, total, _total_pages = paginate_location_cards(
            matched,
            page=page,
            page_size=page_size,
        )
        return [_summary_from_card(card) for card in page_items], total

    def list_catalogue_suggestions(
        self,
        *,
        q=None,
        limit=12,
        plan_ready_only=False,
    ):
        self.calls["list_catalogue_suggestions"] += 1
        self.last_catalogue_query = {
            "q": q,
            "limit": limit,
            "plan_ready_only": plan_ready_only,
        }
        self._raise_error()
        cards = (
            [card for card in self.cards if card.coverage_level == "full"]
            if plan_ready_only
            else self.cards
        )
        matched = filter_location_cards(cards, q=q)
        if q:
            normalized = " ".join(q.casefold().split())
            matched.sort(
                key=lambda card: (
                    0 if card.name.casefold() == normalized else 1,
                    0 if card.name.casefold().startswith(normalized) else 1,
                    card.name.casefold(),
                )
            )
        else:
            matched.sort(key=lambda card: card.name.casefold())
        return [_summary_from_card(card) for card in matched[:limit]]

    def list_catalogue_map_markers(
        self,
        *,
        min_lat,
        max_lat,
        min_lon,
        max_lon,
        limit=250,
    ):
        self.calls["list_catalogue_map_markers"] += 1
        self.last_catalogue_query = {
            "min_lat": min_lat,
            "max_lat": max_lat,
            "min_lon": min_lon,
            "max_lon": max_lon,
            "limit": limit,
        }
        self._raise_error()
        matched = [
            card
            for card in self.cards
            if card.lat is not None
            and card.lon is not None
            and min_lat <= card.lat <= max_lat
            and min_lon <= card.lon <= max_lon
        ]
        coverage_order = {"full": 0, "standard": 1, "basic": 2}
        matched.sort(
            key=lambda card: (
                coverage_order.get(card.coverage_level, 3),
                card.name.casefold(),
            )
        )
        return [_summary_from_card(card) for card in matched[:limit]], len(matched)

    def nearest_catalogue_location(
        self,
        *,
        lat,
        lon,
        plan_ready_only=False,
    ):
        self.calls["nearest_catalogue_location"] += 1
        self.last_catalogue_query = {
            "lat": lat,
            "lon": lon,
            "plan_ready_only": plan_ready_only,
        }
        self._raise_error()
        candidates = [
            card
            for card in self.cards
            if card.lat is not None
            and card.lon is not None
            and (not plan_ready_only or card.coverage_level == "full")
        ]
        if not candidates:
            return None
        nearest = min(
            candidates,
            key=lambda card: (
                (card.lat - lat) ** 2 + (card.lon - lon) ** 2,
                card.name.casefold(),
            ),
        )
        return _summary_from_card(nearest)

    def get_catalogue_facets(self):
        self.calls["get_catalogue_facets"] += 1
        self._raise_error()
        return catalogue_facets(self.cards)

    def get_catalogue_recommendations(self, *, slug, limit=4):
        self.calls["get_catalogue_recommendations"] += 1
        self.last_recommendations_query = {"slug": slug, "limit": limit}
        self._raise_error()
        return self.recommendations

    def list_public_trips(self):
        self.calls["list_public_trips"] += 1
        if self.error is not None:
            raise self.error
        return self.trips

    def list_service_patterns(self, *, from_city=None, to_city=None, mode=None):
        self.calls["list_service_patterns"] += 1
        self.last_service_query = (from_city, to_city, mode)
        if self.patterns_error is not None:
            raise self.patterns_error
        if self.error is not None:
            raise self.error
        matches = list(self.patterns)
        if from_city:
            matches = [
                item
                for item in matches
                if item.from_city.casefold() == from_city.casefold()
            ]
        if to_city:
            matches = [
                item
                for item in matches
                if item.to_city.casefold() == to_city.casefold()
            ]
        if mode:
            matches = [
                item for item in matches if item.mode.value == mode.upper()
            ]
        return matches


@pytest.fixture
def api_client(monkeypatch):
    def _make(
        data=None,
        error: Exception | None = None,
        description: str | None = None,
        **repository_options,
    ):
        repository = FakeRepository(
            data,
            error,
            description,
            **repository_options,
        )
        monkeypatch.setattr(main, "get_planning_repository", lambda: repository)
        test_client = TestClient(main.app)
        test_client.fake_repository = repository
        return test_client

    return _make


def request_payload(**overrides):
    payload = {
        "source": "Hyderabad",
        "destinations": ["Chennai", "Rameshwaram", "Ooty"],
        "days": 6,
        "budget": 100000,
        "preference": "any",
    }
    payload.update(overrides)
    return payload


def total_budget(option):
    budget = option["budget"]
    return (
        budget["transport"]
        + budget["accommodation"]
        + budget["food"]
        + budget["activities"]
        + budget["contingency"]
    )


def test_trip_request_strips_names_and_normalizes_modes():
    request = TripRequest(
        source=" Hyderabad ",
        destinations=[" Chennai "],
        days=3,
        budget=20000,
        travel_modes=["flight", "TRAIN", "flight"],
    )

    assert request.source == "Hyderabad"
    assert request.destinations == ["Chennai"]
    assert request.travel_modes == [TransportMode.FLIGHT, TransportMode.TRAIN]
    assert request.return_to_source is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"destinations": ["Chennai", "chennai"]},
        {"destinations": ["Hyderabad", "Chennai"]},
        {"destinations": ["A", "B", "C", "D", "E", "F", "G", "H", "I"]},
        {"destinations": []},
        {"destinations": ["Chennai", "Ooty"], "days": 1},
        {"days": 0},
        {"days": 61},
        {"budget": 0},
        {"source": "   "},
        {"destinations": ["   "]},
        {"travel_modes": ["SPACESHIP"]},
    ],
)
def test_invalid_requests_are_rejected(overrides):
    with pytest.raises(ValidationError):
        TripRequest(**request_payload(**overrides))


def test_plan_trip_returns_round_trip_in_optimized_order_with_valid_budget(api_client):
    client = api_client(demo_planning_data())
    response = client.post("/plan-trip", json=request_payload())

    assert response.status_code == 200
    plan = response.json()

    assert plan["options"]
    assert sum(1 for option in plan["options"] if option["recommended"]) == 1
    recommended = next(option for option in plan["options"] if option["recommended"])

    assert recommended["id"] == plan["recommended_option_id"]
    assert plan["total_cost"] == recommended["total_cost"]
    assert plan["itinerary"] == recommended["itinerary"]
    assert plan["travel_route"] == recommended["travel_route"]
    assert plan["budget"] == recommended["budget"]
    assert plan["guidance"]["budget"]["requested"] == 100000
    assert plan["guidance"]["budget"]["recommended"] == max(
        option["total_cost"] for option in plan["options"]
    )
    assert plan["guidance"]["time"] == {
        "requested_days": 6,
        "ideal_days": 8,
        "extra_days": 0,
        "note": None,
        "nearby_places": [],
    }

    assert recommended["travel_route"]["legs"][0]["from"] == "Hyderabad"
    assert recommended["travel_route"]["legs"][-1]["to"] == "Hyderabad"
    assert [stop["city"] for stop in recommended["itinerary"]] == [
        "Chennai",
        "Rameshwaram",
        "Ooty",
    ]
    assert sum(stop["days"] for stop in recommended["itinerary"]) == 6
    assert sum(stop["nights"] for stop in recommended["itinerary"]) == 6
    assert all(stop["days"] == stop["nights"] for stop in recommended["itinerary"])

    for option in plan["options"]:
        assert option["total_cost"] <= 100000
        assert option["total_cost"] == total_budget(option)
        assert option["budget"]["remaining"] >= 0
        assert option["budget"]["total"] <= option["budget"]["requested"]


def test_plan_trip_can_omit_the_return_leg(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(return_to_source=False),
    )

    assert response.status_code == 200
    plan = response.json()
    assert plan["travel_route"]["legs"][0]["from"] == "Hyderabad"
    assert plan["travel_route"]["legs"][-1]["to"] != "Hyderabad"


def test_single_mode_filter_returns_only_that_mode(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(
            destinations=["Chennai"],
            days=3,
            budget=50000,
            travel_modes=["flight"],
        ),
    )

    assert response.status_code == 200
    plan = response.json()
    assert plan["options"]
    for option in plan["options"]:
        assert {leg["mode"] for leg in option["travel_route"]["legs"]} == {"FLIGHT"}
        assert option["modes"] == ["FLIGHT"]


def test_alternatives_compare_cheapest_fastest_and_mode_choices(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(
            destinations=["Port Blair"],
            days=4,
            budget=80000,
            preference="any",
        ),
    )

    assert response.status_code == 200
    plan = response.json()
    options = {option["id"]: option for option in plan["options"]}

    assert "cheapest" in options
    assert "fastest" in options
    assert options["cheapest"]["recommended"] is True
    assert options["cheapest"]["total_cost"] <= options["fastest"]["total_cost"]
    assert options["fastest"]["total_time_mins"] < options["cheapest"]["total_time_mins"]

    all_modes = {mode for option in plan["options"] for mode in option["modes"]}
    assert {"FLIGHT", "FERRY"} <= all_modes
    assert any("FERRY" in option["modes"] for option in plan["options"])

    legend_ids = {option["id"] for option in plan["options"]}
    assert "only-ferry" not in legend_ids
    assert "includes-flight" in legend_ids

    for option in plan["options"]:
        assert option["total_cost"] <= 80000


def test_budget_too_low_returns_422_with_minimum_budget(api_client):
    data = demo_planning_data()
    client = api_client(data)

    generous = client.post(
        "/plan-trip",
        json=request_payload(destinations=["Chennai"], days=3, budget=50000),
    )
    assert generous.status_code == 200
    minimum_required = generous.json()["budget"]["minimum_required"]

    response = client.post(
        "/plan-trip",
        json=request_payload(
            destinations=["Chennai"],
            days=3,
            budget=minimum_required - 1,
        ),
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "BUDGET_TOO_LOW"
    assert body["minimum_budget"] == minimum_required
    assert body["requested_budget"] == minimum_required - 1
    assert "below the minimum required" in body["detail"]
    assert "options" not in body


def test_unknown_city_returns_404(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(destinations=["Atlantis"]),
    )

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "CITY_NOT_FOUND"
    assert body["unknown_cities"] == ["Atlantis"]


def test_unknown_city_names_are_resolved_case_insensitively(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(
            source="hyderabad",
            destinations=["chennai"],
            days=3,
            budget=50000,
        ),
    )

    assert response.status_code == 200
    plan = response.json()
    assert plan["travel_route"]["legs"][0]["from"] == "Hyderabad"
    assert plan["itinerary"][0]["city"] == "Chennai"


def test_unreachable_route_returns_404(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(
            destinations=["Chennai"],
            days=3,
            budget=50000,
            travel_modes=["FERRY"],
        ),
    )

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NO_ROUTE"
    assert body["modes"] == ["FERRY"]


def test_missing_hotel_returns_explicit_422(api_client):
    data = demo_planning_data()
    chennai = replace(data.locations["Chennai"], hotels=())
    data = PlanningData(
        locations={**data.locations, "Chennai": chennai},
        adjacency=data.adjacency,
    )
    client = api_client(data)

    response = client.post(
        "/plan-trip",
        json=request_payload(
            destinations=["Chennai"],
            days=3,
            budget=50000,
        ),
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "DATA_INCOMPLETE"
    assert body["missing"] == {"city": "Chennai", "field": "accommodation"}


@pytest.mark.parametrize(
    "payload",
    [
        request_payload(destinations=["Aurangabad"], days=3, budget=50000),
        request_payload(
            source="Aurangabad",
            destinations=["Chennai"],
            days=3,
            budget=50000,
        ),
    ],
)
def test_overview_only_city_returns_planning_unavailable_with_alternatives(
    api_client,
    payload,
):
    data = demo_planning_data()
    aurangabad = make_location(
        "Aurangabad",
        coverage_level="standard",
        ideal_days=3,
        lat=19.88,
        lon=75.32,
        hotels=(),
        activities=(),
    )
    client = api_client(
        PlanningData(
            locations={**data.locations, "Aurangabad": aurangabad},
            adjacency=data.adjacency,
        )
    )

    response = client.post("/plan-trip", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "PLANNING_UNAVAILABLE"
    assert body["city"] == "Aurangabad"
    assert body["coverage_level"] == "standard"
    assert "overview-only" in body["detail"]
    assert "browse Aurangabad" in body["detail"]
    assert "options" not in body
    suggestions = body["suggested_destinations"]
    assert suggestions
    assert "Aurangabad" not in {item["name"] for item in suggestions}
    distances = [item["distance_km"] for item in suggestions]
    assert distances == sorted(distances)
    for item in suggestions:
        assert item["name"] in data.locations
        assert data.locations[item["name"]].coverage_level == "full"
        assert item["slug"]
        assert item["state"]
        assert item["distance_km"] > 0
        assert item["ideal_days"] >= 1


def test_plan_trip_recommends_calculated_budget_for_excess_request(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(destinations=["Chennai"], days=3, budget=500000),
    )

    assert response.status_code == 200
    plan = response.json()
    budget_guidance = plan["guidance"]["budget"]
    recommended = max(option["total_cost"] for option in plan["options"])
    assert budget_guidance == {
        "requested": 500000,
        "recommended": recommended,
        "surplus": 500000 - recommended,
        "note": budget_guidance["note"],
    }
    assert budget_guidance["note"]
    assert "recommended trip budget" in budget_guidance["note"]
    assert "upgraded stays" in budget_guidance["note"]
    assert plan["total_cost"] <= recommended

    exact = client.post(
        "/plan-trip",
        json=request_payload(
            destinations=["Chennai"],
            days=3,
            budget=recommended,
        ),
    )
    assert exact.status_code == 200
    exact_guidance = exact.json()["guidance"]["budget"]
    assert exact_guidance["recommended"] == recommended
    assert exact_guidance["surplus"] == 0
    assert exact_guidance["note"] is None


def test_plan_trip_notes_extra_days_and_suggests_nearby_plan_ready_places(
    api_client,
):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(destinations=["Chennai"], days=10, budget=500000),
    )

    assert response.status_code == 200
    time_guidance = response.json()["guidance"]["time"]
    assert time_guidance["requested_days"] == 10
    assert time_guidance["ideal_days"] == 3
    assert time_guidance["extra_days"] == 7
    assert "3 days" in time_guidance["note"]
    assert "7 extra days" in time_guidance["note"]
    assert "nearby places" in time_guidance["note"]
    nearby = time_guidance["nearby_places"]
    assert {item["name"] for item in nearby} == {"Ooty", "Rameshwaram"}
    assert all(item["nearest_to"] == "Chennai" for item in nearby)
    assert all(item["distance_km"] <= 750 for item in nearby)
    assert all(item["ideal_days"] >= 1 for item in nearby)

    shorter = client.post(
        "/plan-trip",
        json=request_payload(destinations=["Chennai"], days=2, budget=500000),
    )
    assert shorter.status_code == 200
    shorter_time = shorter.json()["guidance"]["time"]
    assert shorter_time["ideal_days"] == 3
    assert shorter_time["extra_days"] == 0
    assert shorter_time["note"] is None
    assert shorter_time["nearby_places"] == []


def test_duplicate_destinations_return_422(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json=request_payload(destinations=["Chennai", "chennai"]),
    )

    assert response.status_code == 422


def test_unexpected_errors_are_logged_without_leaking_details(api_client, caplog):
    client = api_client(error=RuntimeError("database password leaked"))

    with caplog.at_level(logging.ERROR):
        response = client.post("/plan-trip", json=request_payload())

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to build a trip plan right now."
    assert "database password leaked" not in response.text
    assert "Unexpected error while planning a trip" in caplog.text


def test_location_info_returns_images_description_and_public_trips(api_client, monkeypatch):
    client = api_client(details=demo_location_details())
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    response = client.get("/location-info/chennai?include_ai=false")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Chennai"
    assert body["slug"] == "chennai"
    assert body["description"] == "A city beside the Bay of Bengal."
    assert body["source_url"] == "https://en.wikipedia.org/wiki/Chennai"
    assert body["ai_pitch"] is None
    assert body["currency"] == "INR"
    assert body["price_checked_at"] == "2026-12-23"
    assert body["region"] == "South India"
    assert body["themes"] == ["heritage", "food", "city", "coastal"]
    assert body["coverage_level"] == "full"
    assert body["best_season"] == "November–February"
    assert body["ideal_days"] == 3
    assert body["budget_tier"] == "midrange"
    assert body["avg_food_cost_per_day"] == 1200
    assert body["last_verified_at"] == "2026-12-23"
    assert body["license_name"] == "CC BY-SA 4.0"
    assert body["license_url"].startswith("https://creativecommons.org/")
    assert body["details_limited"] is False
    assert body["coverage_note"] is None
    assert body["highlights"] == [
        {
            "name": "Kapaleeshwarar Temple",
            "description": "A Dravidian temple in Mylapore with a painted gopuram and tank.",
            "category": "heritage",
            "source_url": "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple",
        },
        {
            "name": "Marina Beach",
            "description": "A long city beach promenade facing the Bay of Bengal.",
            "category": "coast",
            "source_url": "https://en.wikipedia.org/wiki/Marina_Beach",
        },
    ]
    assert body["pricing_note"] == PRICING_NOTE
    assert body["image_url"].startswith("https://thumb.wikimedia.org/")
    assert "picsum.photos" not in response.text

    images = body["images"]
    assert len(images) == 2
    assert images[0]["is_primary"] is True
    assert images[0]["author"] == "Test Photographer"
    assert images[0]["license_name"] == "CC BY-SA 4.0"
    assert images[0]["license_url"].startswith("https://creativecommons.org/")
    assert images[0]["source_page_url"].startswith(
        "https://commons.wikimedia.org/wiki/File:"
    )
    assert images[0]["attribution"] == (
        "Test Photographer (CC BY-SA 4.0), via Wikimedia Commons"
    )

    trips = body["public_trips"]
    assert len(trips) == 1
    assert trips[0]["title"] == "Tamil Nadu temples and coast"
    assert trips[0]["author_name"] == "Demo traveller: Priya"
    assert trips[0]["is_demo"] is True
    assert trips[0]["travel_modes"] == ["TRAIN", "BUS"]
    assert [stop["city"] for stop in trips[0]["stops"]] == [
        "Chennai",
        "Rameshwaram",
        "Madurai",
    ]
    assert sum(stop["days"] for stop in trips[0]["stops"]) == trips[0]["days"]

    hotels = body["hotels"]
    assert len(hotels) == 1
    assert hotels[0]["name"] == "Chennai Budget Stay"
    assert hotels[0]["cost_per_night"] == 900
    assert hotels[0]["source_url"] == "https://en.wikipedia.org/wiki/Chennai"
    assert hotels[0]["last_verified_at"] == "2026-12-23"
    assert hotels[0]["license_name"] == "CC BY-SA 4.0"
    assert hotels[0]["license_url"].startswith("https://creativecommons.org/")

    activities = body["activities"]
    assert len(activities) == 1
    assert activities[0]["name"] == "Kapaleeshwarar Temple and Mylapore Walk"
    assert activities[0]["cost"] == 0
    assert activities[0]["category"] == "heritage-walk"
    assert activities[0]["source_url"] == (
        "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple"
    )
    assert activities[0]["license_name"] == "CC BY-SA 4.0"
    assert activities[0]["license_url"].startswith("https://creativecommons.org/")

    excursions = body["nearby_excursions"]
    assert len(excursions) == 1
    assert excursions[0]["slug"] == "mahabalipuram"
    assert excursions[0]["distance_km"] == 55.0
    assert excursions[0]["travel_time_mins"] == 90
    assert excursions[0]["ideal_duration_hours"] == 6.0
    assert excursions[0]["source_url"] == "https://en.wikipedia.org/wiki/Mamallapuram"
    assert excursions[0]["license_name"] == "CC BY-SA 4.0"
    assert excursions[0]["license_url"].startswith("https://creativecommons.org/")


@pytest.mark.parametrize(
    ("coverage_level", "expected_label", "expected_phrase"),
    [
        ("standard", "standard coverage", "verified stay, activity"),
        ("basic", "basic coverage", "core curated destination profile"),
    ],
)
def test_location_info_non_full_coverage_is_limited_and_hides_deep_details(
    api_client, coverage_level, expected_label, expected_phrase
):
    sparse = replace(
        demo_location_details(),
        name="Sparse City",
        slug="sparse-city",
        state="Rajasthan",
        coverage_level=coverage_level,
        best_season=None,
        ideal_days=None,
        budget_tier=None,
        avg_food_cost_per_day=None,
    )
    client = api_client(details=sparse)

    response = client.get("/location-info/Sparse%20City?include_ai=false")

    assert response.status_code == 200
    body = response.json()
    assert body["coverage_level"] == coverage_level
    assert body["details_limited"] is True
    assert body["coverage_note"].startswith("Details limited:")
    assert expected_label in body["coverage_note"]
    assert body["description"] == sparse.description
    assert body["license_name"] == "CC BY-SA 4.0"
    assert body["images"]
    assert body["public_trips"]
    assert body["highlights"] == [
        {
            "name": "Kapaleeshwarar Temple",
            "description": "A Dravidian temple in Mylapore with a painted gopuram and tank.",
            "category": "heritage",
            "source_url": "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple",
        },
        {
            "name": "Marina Beach",
            "description": "A long city beach promenade facing the Bay of Bengal.",
            "category": "coast",
            "source_url": "https://en.wikipedia.org/wiki/Marina_Beach",
        },
    ]
    assert body["hotels"] == []
    assert body["activities"] == []
    assert body["nearby_excursions"] == []
    assert body["avg_food_cost_per_day"] is None
    assert expected_phrase in body["coverage_note"]


def authenticated_test_user():
    return AuthenticatedUser(id="test-user-id", email="traveler@example.com")


def test_location_info_ai_pitch_is_opt_in_and_grounded(api_client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(main, "get_request_user", lambda _request: authenticated_test_user())
    prompt_seen = {}

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            prompt_seen["model"] = model
            prompt_seen["contents"] = contents
            prompt_seen["config"] = config
            return type(
                "FakeResponse",
                (),
                {"text": '{"note": "A coastal cultural gateway."}'},
            )()

    class FakeClient:
        def __init__(self, api_key, **kwargs):
            prompt_seen["api_key"] = api_key
            prompt_seen["http_options"] = kwargs.get("http_options")
            self.models = FakeModels()

    monkeypatch.setattr(ai_genai, "Client", FakeClient)
    client = api_client(details=demo_location_details())

    response = client.get("/location-info/Chennai?include_ai=true")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    body = response.json()
    assert body["description"] == "A city beside the Bay of Bengal."
    assert body["ai_pitch"] == "A coastal cultural gateway."
    assert body["ai_notice"] is None
    assert "A city beside the Bay of Bengal." in prompt_seen["contents"]
    assert "Use only these facts" in prompt_seen["contents"]
    assert prompt_seen["model"] == "gemini-3.5-flash-lite"
    assert prompt_seen["api_key"] == "test-key"
    assert prompt_seen["http_options"].timeout == 12000
    assert prompt_seen["config"].response_mime_type == "application/json"
    assert prompt_seen["config"].response_json_schema == {
        "type": "object",
        "properties": {"note": {"type": "string"}},
        "required": ["note"],
        "additionalProperties": False,
    }


def test_location_info_can_skip_ai_note_for_fast_panel_load(api_client, monkeypatch):
    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("Gemini should not be called when include_ai=false")

    monkeypatch.setattr(ai_genai, "Client", unexpected_client)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client = api_client(details=demo_location_details())

    response = client.get("/location-info/Chennai?include_ai=false")

    assert response.status_code == 200
    body = response.json()
    assert body["ai_pitch"] is None
    assert body["ai_notice"] is None
    assert body["description"] == "A city beside the Bay of Bengal."
    assert len(body["images"]) == 2


def test_location_info_gemini_failure_is_logged_without_secret_leak(
    api_client, monkeypatch, caplog
):
    monkeypatch.setattr(main, "get_request_user", lambda _request: authenticated_test_user())

    class BrokenClient:
        def __init__(self, api_key, **_kwargs):
            raise RuntimeError(f"provider failed for key {api_key}")

    monkeypatch.setattr(ai_genai, "Client", BrokenClient)
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-test-key")
    client = api_client(details=demo_location_details())

    with caplog.at_level(logging.WARNING):
        response = client.get("/location-info/Chennai?include_ai=true")

    assert response.status_code == 200
    assert response.json()["ai_pitch"] is None
    assert "AI note is unavailable" in response.json()["ai_notice"]
    assert "super-secret-test-key" not in response.text
    assert "super-secret-test-key" not in caplog.text
    assert "Gemini location note failed for Chennai" in caplog.text


def test_service_patterns_endpoint_filters_and_serializes_indicative_windows(api_client):
    train = demo_service_pattern()
    bus = demo_service_pattern(
        mode=TransportMode.BUS,
        pattern_key="bus-indicative-window",
        service_name="Day and overnight intercity buses (indicative)",
        frequency_minutes=120,
    )
    other = demo_service_pattern(
        from_city="Madurai",
        to_city="Chennai",
        pattern_key="train-indicative-window",
    )
    client = api_client(patterns=[train, bus, other], patterns_error=None)

    response = client.get("/service-patterns?from=Chennai&to=Rameshwaram&mode=TRAIN")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    pattern = body[0]
    assert pattern["from_city"] == "Chennai"
    assert pattern["to_city"] == "Rameshwaram"
    assert pattern["mode"] == "TRAIN"
    assert pattern["pattern_key"] == "train-indicative-window"
    assert pattern["service_name"] == "Day and overnight rail services (indicative)"
    assert pattern["frequency_minutes"] == 180
    assert pattern["departures_per_day"] is None
    assert pattern["first_departure"] == "05:30:00"
    assert pattern["last_departure"] == "22:00:00"
    assert pattern["operating_days"] == ["daily"]
    assert pattern["notes"].startswith("Indicative planning window only")
    assert pattern["source_url"] == "https://en.wikipedia.org/wiki/Rameswaram"
    assert pattern["last_verified_at"] == "2026-12-23"

    assert client.get("/service-patterns?mode=SPACESHIP").status_code == 422


def test_plan_trip_attaches_service_patterns_to_matching_legs(api_client):
    patterns = [
        demo_service_pattern(),
        demo_service_pattern(
            from_city="Rameshwaram",
            to_city="Chennai",
        ),
        demo_service_pattern(
            mode=TransportMode.BUS,
            pattern_key="bus-indicative-window",
            service_name="Day and overnight intercity buses (indicative)",
            frequency_minutes=120,
        ),
        demo_service_pattern(
            from_city="Rameshwaram",
            to_city="Chennai",
            mode=TransportMode.BUS,
            pattern_key="bus-indicative-window",
            service_name="Day and overnight intercity buses (indicative)",
            frequency_minutes=120,
        ),
    ]
    client = api_client(demo_planning_data(), patterns=patterns)

    response = client.post("/plan-trip", json=request_payload())

    assert response.status_code == 200
    plan = response.json()
    legs = [
        leg
        for option in plan["options"]
        for leg in option["travel_route"]["legs"]
    ]
    assert legs
    matched = [
        leg
        for leg in legs
        if {leg["from"], leg["to"]} == {"Chennai", "Rameshwaram"}
        and leg["mode"] in {"TRAIN", "BUS"}
    ]
    assert matched
    for leg in matched:
        assert len(leg["service_patterns"]) == 1
        pattern = leg["service_patterns"][0]
        assert pattern["from_city"] == leg["from"]
        assert pattern["to_city"] == leg["to"]
        assert pattern["mode"] == leg["mode"]
        assert "Indicative planning window" in pattern["notes"]
    for leg in legs:
        if leg in matched:
            continue
        assert leg["service_patterns"] == []


def test_plan_trip_succeeds_when_service_pattern_enrichment_fails(api_client):
    client = api_client(
        demo_planning_data(),
        patterns=[demo_service_pattern()],
        patterns_error=RuntimeError("database password leak"),
    )

    response = client.post("/plan-trip", json=request_payload())

    assert response.status_code == 200
    assert response.json()["options"]
    assert "database password leak" not in response.text
    for option in response.json()["options"]:
        for leg in option["travel_route"]["legs"]:
            assert leg["service_patterns"] == []


def test_service_patterns_endpoint_hides_unexpected_database_errors(api_client, caplog):
    client = api_client(error=RuntimeError("database password leaked"))

    with caplog.at_level(logging.ERROR):
        response = client.get("/service-patterns?from=Chennai")

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to load service patterns right now."
    assert "database password leaked" not in response.text
    assert "Unexpected error while listing service patterns" in caplog.text


def test_unknown_location_info_returns_structured_404(api_client):
    client = api_client(details=None)

    response = client.get("/location-info/Atlantis?include_ai=false")

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "CITY_NOT_FOUND"
    assert body["unknown_cities"] == ["Atlantis"]


def test_locations_endpoint_returns_attributed_cards(api_client):
    client = api_client(cards=[demo_location_card()])

    response = client.get("/locations")

    assert response.status_code == 200
    cards = response.json()
    assert len(cards) == 1
    card = cards[0]
    assert card["name"] == "Chennai"
    assert card["state"] == "Tamil Nadu"
    assert card["public_trip_count"] == 2
    assert card["price_checked_at"] == "2026-12-23"
    assert card["region"] == "South India"
    assert card["themes"] == ["heritage", "food", "city", "coastal"]
    assert card["coverage_level"] == "full"
    assert card["best_season"] == "November–February"
    assert card["ideal_days"] == 3
    assert card["budget_tier"] == "midrange"
    assert card["last_verified_at"] == "2026-12-23"
    image = card["primary_image"]
    assert image["is_primary"] is True
    assert image["license_name"] == "CC BY-SA 4.0"
    assert image["source_page_url"].startswith("https://commons.wikimedia.org/")


def test_public_trips_endpoint_returns_demo_itineraries(api_client):
    client = api_client(trips=[demo_public_trip()])

    response = client.get("/public-trips")
    repeated = client.get("/public-trips")

    assert response.status_code == 200
    assert repeated.status_code == 200
    assert response.headers["Cache-Control"] == (
        "public, max-age=300, stale-while-revalidate=60"
    )
    trips = response.json()
    assert repeated.json() == trips
    assert client.fake_repository.calls["list_public_trips"] == 1
    assert len(trips) == 1
    assert trips[0]["slug"] == "tamil-nadu-demo-circuit"
    assert trips[0]["days"] == 6
    assert sum(stop["days"] for stop in trips[0]["stops"]) == 6
    assert all(stop["highlights"] for stop in trips[0]["stops"])


def test_catalogue_browsing_supports_filters_pagination_and_facets(api_client):
    base = demo_location_card()
    cards = [
        base,
        replace(
            base,
            name="Hampi",
            slug="hampi",
            state="Karnataka",
            description="Boulder-strewn ruins and riverside trails.",
            themes=("heritage", "nature", "adventure", "photography"),
            best_season="October–February",
            budget_tier="budget",
        ),
        replace(
            base,
            name="Goa",
            slug="goa",
            state="Goa",
            region="West India",
            description="A coastal state of beaches and forts.",
            themes=("beach", "nightlife", "heritage", "food"),
            best_season="November–February",
            ideal_days=4,
            budget_tier="premium",
        ),
    ]
    client = api_client(cards=cards)

    response = client.get(
        "/catalogue/locations?region=South%20India&theme=heritage&page=1&page_size=1"
    )
    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body["items"]] == ["Chennai"]
    assert body["page"] == 1
    assert body["page_size"] == 1
    assert body["total"] == 2
    assert body["total_pages"] == 2

    response = client.get("/catalogue/locations?season=October%E2%80%93February&budget_tier=budget")
    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body["items"]] == ["Hampi"]
    assert body["total"] == 1

    response = client.get("/catalogue/locations?q=beach&max_days=3")
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0

    response = client.get("/catalogue/locations?q=beach&max_days=4")
    assert response.status_code == 200
    assert [item["name"] for item in response.json()["items"]] == ["Goa"]

    response = client.get("/catalogue/facets")
    assert response.status_code == 200
    facets = response.json()
    assert facets["total"] == 3
    assert facets["regions"] == ["South India", "West India"]
    assert "adventure" in facets["themes"]
    assert facets["seasons"] == [
        "November–February",
        "October–February",
    ]
    assert facets["budget_tiers"] == ["budget", "midrange", "premium"]

    assert client.get("/catalogue/locations?page=0").status_code == 422
    assert client.get("/catalogue/locations?page_size=51").status_code == 422
    assert client.get("/catalogue/locations?budget_tier=luxury").status_code == 422
    assert client.get("/catalogue/locations?max_days=61").status_code == 422


def test_catalogue_suggest_map_nearest_and_lightweight_payloads(api_client):
    base = demo_location_card()
    cards = [
        base,
        replace(
            base,
            name="Hampi",
            slug="hampi",
            state="Karnataka",
            lat=15.335,
            lon=76.46,
            description="Boulder-strewn ruins and riverside trails.",
            themes=("heritage", "nature"),
            best_season="October–February",
            budget_tier="budget",
        ),
        replace(
            base,
            name="Goa",
            slug="goa",
            state="Goa",
            lat=15.299,
            lon=74.124,
            region="West India",
            description="A coastal state of beaches and forts.",
            themes=("beach", "heritage"),
            budget_tier="premium",
        ),
        replace(
            base,
            name="Aurangabad",
            slug="aurangabad",
            state="Maharashtra",
            lat=19.88,
            lon=75.32,
            region="West India",
            description="A historic Deccan city with cave heritage nearby.",
            themes=("heritage",),
            coverage_level="standard",
            budget_tier="budget",
        ),
        replace(
            base,
            name="Mumbai",
            slug="mumbai",
            state="Maharashtra",
            lat=19.076,
            lon=72.8777,
            region="West India",
            description="A coastal metropolis and gateway city.",
            themes=("city", "food", "coastal"),
            budget_tier="premium",
        ),
    ]
    client = api_client(cards=cards)

    response = client.get("/catalogue/locations?q=beach&page=1&page_size=5")
    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body["items"]] == ["Goa"]
    item = body["items"][0]
    assert "description" not in item
    assert "primary_image" not in item
    assert "hotels" not in item
    assert "activities" not in item
    assert item["slug"] == "goa"
    assert "source_url" in item
    assert "last_verified_at" in item
    assert client.fake_repository.last_catalogue_query["q"] == "beach"

    response = client.get("/catalogue/suggest?q=ham&limit=5")
    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Hampi"]
    assert response.headers["Cache-Control"] == (
        "public, max-age=300, stale-while-revalidate=60"
    )
    assert client.fake_repository.last_catalogue_query == {
        "q": "ham",
        "limit": 5,
        "plan_ready_only": False,
    }

    response = client.get("/catalogue/suggest?q=ham&plan_ready=true")
    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Hampi"]
    assert client.fake_repository.last_catalogue_query == {
        "q": "ham",
        "limit": 12,
        "plan_ready_only": True,
    }

    response = client.get(
        "/catalogue/map?bbox=73,14,77,17&limit=10"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 10
    assert body["truncated"] is False
    assert [item["name"] for item in body["items"]] == ["Goa", "Hampi"]
    assert response.headers["Cache-Control"] == (
        "public, max-age=300, stale-while-revalidate=60"
    )
    assert client.fake_repository.last_catalogue_query == {
        "min_lat": 14.0,
        "max_lat": 17.0,
        "min_lon": 73.0,
        "max_lon": 77.0,
        "limit": 10,
    }

    response = client.get("/catalogue/map?bbox=73,14,77,17&limit=1")
    assert response.status_code == 200
    assert response.json()["truncated"] is True
    assert len(response.json()["items"]) == 1

    response = client.get("/catalogue/nearest?lat=15.31&lon=76.45")
    assert response.status_code == 200
    assert response.json()["name"] == "Hampi"
    assert response.headers["Cache-Control"] == "private, no-store"

    response = client.get("/catalogue/nearest?lat=19.88&lon=75.32")
    assert response.status_code == 200
    assert response.json()["name"] == "Aurangabad"
    response = client.get(
        "/catalogue/nearest?lat=19.88&lon=75.32&plan_ready=true"
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Mumbai"
    assert response.headers["Cache-Control"] == "private, no-store"
    assert client.fake_repository.last_catalogue_query == {
        "lat": 19.88,
        "lon": 75.32,
        "plan_ready_only": True,
    }

    response = client.get("/catalogue/suggest?q=aur")
    assert [item["name"] for item in response.json()] == ["Aurangabad"]
    response = client.get("/catalogue/suggest?q=aur&plan_ready=true")
    assert response.status_code == 200
    assert response.json() == []
    assert client.fake_repository.last_catalogue_query == {
        "q": "aur",
        "limit": 12,
        "plan_ready_only": True,
    }
    response = client.get("/catalogue/suggest?q=mum&plan_ready=true")
    assert [item["name"] for item in response.json()] == ["Mumbai"]

    assert client.get("/catalogue/suggest?limit=26").status_code == 422
    assert client.get(f"/catalogue/suggest?q={'a' * 81}").status_code == 422
    assert client.get("/catalogue/map?bbox=73,17,77,14").status_code == 422
    assert client.get("/catalogue/map?bbox=73,14,77,17&limit=501").status_code == 422
    for invalid_nearest in (
        "/catalogue/nearest?lat=91&lon=76",
        "/catalogue/nearest?lat=15&lon=181",
        "/catalogue/nearest?lat=nan&lon=76",
    ):
        invalid = client.get(invalid_nearest)
        assert invalid.status_code == 422
        assert invalid.headers["Cache-Control"] == "private, no-store"


def _recommendation_fixture() -> CatalogueRecommendations:
    def summary(
        name: str,
        slug: str,
        state: str,
        *,
        themes: tuple[str, ...],
        coverage_level: str = "full",
    ) -> LocationSummary:
        return LocationSummary(
            name=name,
            slug=slug,
            state=state,
            lat=None,
            lon=None,
            region="North India",
            themes=themes,
            coverage_level=coverage_level,
            best_season="October–March",
            ideal_days=3,
            budget_tier="midrange",
            avg_food_cost_per_day=1100,
            source_url=f"https://en.wikipedia.org/wiki/{name}",
            last_verified_at=date(2026, 12, 27),
        )

    return CatalogueRecommendations(
        location=summary(
            "Delhi",
            "delhi",
            "Delhi",
            themes=("heritage", "food", "city"),
        ),
        nearby=(
            LocationRecommendation(
                location=summary(
                    "Agra",
                    "agra",
                    "Uttar Pradesh",
                    themes=("heritage", "culture"),
                ),
                distance_km=178.0,
                shared_themes=("heritage",),
            ),
        ),
        similar=(
            LocationRecommendation(
                location=summary(
                    "Mumbai",
                    "mumbai",
                    "Maharashtra",
                    themes=("city", "food", "heritage"),
                ),
                shared_themes=("heritage", "food", "city"),
                shared_activity_tags=("culture", "food"),
            ),
        ),
    )


def test_catalogue_recommendations_returns_nearby_and_similar_with_public_cache(
    api_client,
):
    client = api_client(recommendations=_recommendation_fixture())

    response = client.get("/catalogue/locations/delhi/recommendations?limit=3")
    repeated = client.get("/catalogue/locations/delhi/recommendations?limit=3")

    assert response.status_code == 200
    assert repeated.status_code == 200
    assert repeated.json() == response.json()
    assert response.headers["Cache-Control"] == (
        "public, max-age=300, stale-while-revalidate=60"
    )
    assert client.fake_repository.calls["get_catalogue_recommendations"] == 1
    assert client.fake_repository.last_recommendations_query == {
        "slug": "delhi",
        "limit": 3,
    }
    body = response.json()
    assert body["location"]["slug"] == "delhi"
    assert body["location"]["avg_food_cost_per_day"] == 1100
    assert body["nearby"][0]["name"] == "Agra"
    assert body["nearby"][0]["distance_km"] == 178.0
    assert body["nearby"][0]["shared_themes"] == ["heritage"]
    assert body["nearby"][0]["shared_activity_tags"] == []
    assert body["similar"][0]["name"] == "Mumbai"
    assert body["similar"][0]["shared_themes"] == ["heritage", "food", "city"]
    assert body["similar"][0]["shared_activity_tags"] == ["culture", "food"]
    assert client.get(
        "/catalogue/locations/delhi/recommendations?limit=9"
    ).status_code == 422


def test_catalogue_recommendations_unknown_destination_is_404(api_client):
    client = api_client(recommendations=None)

    response = client.get("/catalogue/locations/atlantis/recommendations")

    assert response.status_code == 404
    assert response.json()["detail"] == "Destination not found."
    assert "public" not in response.headers.get("cache-control", "")


def test_catalogue_suggest_and_nearest_handle_empty_catalogue(api_client):
    client = api_client(cards=[])

    suggestions = client.get("/catalogue/suggest?q=ch")
    nearest = client.get("/catalogue/nearest?lat=13.08&lon=80.27")

    assert suggestions.status_code == 200
    assert suggestions.json() == []
    assert nearest.status_code == 404
    assert nearest.headers["Cache-Control"] == "private, no-store"


def test_catalogue_endpoints_hide_unexpected_database_errors(api_client, caplog):
    client = api_client(error=RuntimeError("database password leaked"))

    for path in (
        "/locations",
        "/catalogue/locations?page=1&page_size=5",
        "/catalogue/suggest?q=ch",
        "/catalogue/map?bbox=73,14,77,17",
        "/catalogue/nearest?lat=15&lon=76",
        "/catalogue/locations/delhi/recommendations",
        "/catalogue/facets",
    ):
        with caplog.at_level(logging.ERROR):
            response = client.get(path)

        assert response.status_code == 500
        assert response.json()["detail"] == "Unable to load destinations right now."
        assert "database password leaked" not in response.text
        assert "Unexpected error while listing locations" in caplog.text
        if path.startswith("/catalogue/nearest"):
            assert response.headers["Cache-Control"] == "private, no-store"


def test_default_frontend_payload_still_works(api_client):
    client = api_client(demo_planning_data())
    response = client.post(
        "/plan-trip",
        json={
            "source": "Hyderabad",
            "destinations": ["Chennai", "Port Blair"],
            "days": 3,
            "budget": 20000,
            "preference": "adventure",
        },
    )

    assert response.status_code == 200
    plan = response.json()
    assert plan["total_cost"] <= 20000
    assert plan["travel_route"]["legs"]
    assert plan["itinerary"]
    assert plan["options"]
    for stop in plan["itinerary"]:
        for activity in stop["activities"]:
            assert "adventure" in activity["tags"]


def test_public_catalogue_reads_use_cache_headers_and_cache_facets(api_client):
    client = api_client(cards=[demo_location_card()])

    locations = client.get("/locations")
    catalogue = client.get(
        "/catalogue/locations?region=South%20India&page=1&page_size=5"
    )
    facets = client.get("/catalogue/facets")
    repeated_facets = client.get("/catalogue/facets")

    assert locations.status_code == 200
    assert catalogue.status_code == 200
    assert facets.status_code == 200
    for response in (locations, catalogue, facets, repeated_facets):
        assert response.headers["Cache-Control"] == (
            "public, max-age=300, stale-while-revalidate=60"
        )
    assert client.fake_repository.calls["list_location_cards"] == 1
    assert client.fake_repository.calls["browse_catalogue_locations"] == 1
    assert client.fake_repository.calls["get_catalogue_facets"] == 1


def test_service_pattern_and_planning_reads_reuse_ttl_cache(api_client):
    client = api_client(demo_planning_data(), patterns=[demo_service_pattern()])

    first = client.get(
        "/service-patterns?from=Chennai&to=Rameshwaram&mode=TRAIN"
    )
    second = client.get(
        "/service-patterns?from=CHENNAI&to=RAMESHWARAM&mode=TRAIN"
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert first.headers["Cache-Control"].startswith("public, max-age=300")
    assert client.fake_repository.calls["list_service_patterns"] == 1

    payload = request_payload()
    first_plan = client.post("/plan-trip", json=payload)
    second_plan = client.post("/plan-trip", json=payload)

    assert first_plan.status_code == 200
    assert second_plan.status_code == 200
    assert second_plan.json() == first_plan.json()
    assert client.fake_repository.calls["load_snapshot"] == 1
    assert client.fake_repository.calls["list_service_patterns"] == 2


def test_fast_location_info_is_cached_and_cache_ttl_zero_sends_no_store(
    api_client, monkeypatch
):
    client = api_client(
        details=demo_location_details(),
        cards=[demo_location_card()],
    )

    first = client.get("/location-info/Chennai?include_ai=false")
    second = client.get("/location-info/CHENNAI?include_ai=false")

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert client.fake_repository.calls["get_location_details"] == 1
    assert first.headers["Cache-Control"] == (
        "public, max-age=300, stale-while-revalidate=60"
    )

    monkeypatch.setattr(
        main,
        "get_catalogue_settings",
        lambda: CatalogueSettings(cache_ttl_seconds=0),
    )
    for _ in range(2):
        response = client.get("/locations")
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
    assert client.fake_repository.calls["list_location_cards"] == 2


def test_oversized_request_is_rejected_before_planning_with_security_headers(api_client):
    client = api_client(demo_planning_data())
    oversized = b"{" + b" " * main.MAX_REQUEST_BODY_BYTES + b"}"

    response = client.post(
        "/plan-trip",
        content=oversized,
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Request body is too large."
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-request-id"]
    assert client.fake_repository.calls["load_snapshot"] == 0
