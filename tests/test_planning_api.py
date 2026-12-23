import logging
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
from planner.ai import genai as ai_genai
from planner.auth import AuthenticatedUser
from planner.domain import PlanningData
from planner.content import PRICING_NOTE
from planner.schemas import TransportMode, TripRequest
from tests.planning_fixtures import (
    demo_location_card,
    demo_location_details,
    demo_planning_data,
    demo_public_trip,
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
    ):
        self.data = data
        self.error = error
        self.description = description
        self.details = details
        self.cards = [] if cards is None else cards
        self.trips = [] if trips is None else trips

    def load_snapshot(self):
        if self.error is not None:
            raise self.error
        return self.data

    def get_location_description(self, location_name: str):
        return self.description

    def get_location_details(self, location_name: str):
        if self.error is not None:
            raise self.error
        return self.details

    def list_location_cards(self):
        if self.error is not None:
            raise self.error
        return self.cards

    def list_public_trips(self):
        if self.error is not None:
            raise self.error
        return self.trips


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
        return TestClient(main.app)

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
    assert body["last_verified_at"] == "2026-12-23"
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

    activities = body["activities"]
    assert len(activities) == 1
    assert activities[0]["name"] == "Kapaleeshwarar Temple and Mylapore Walk"
    assert activities[0]["cost"] == 0
    assert activities[0]["category"] == "heritage-walk"
    assert activities[0]["source_url"] == (
        "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple"
    )

    excursions = body["nearby_excursions"]
    assert len(excursions) == 1
    assert excursions[0]["slug"] == "mahabalipuram"
    assert excursions[0]["distance_km"] == 55.0
    assert excursions[0]["travel_time_mins"] == 90
    assert excursions[0]["ideal_duration_hours"] == 6.0
    assert excursions[0]["source_url"] == "https://en.wikipedia.org/wiki/Mamallapuram"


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

    assert response.status_code == 200
    trips = response.json()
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


def test_catalogue_endpoints_hide_unexpected_database_errors(api_client, caplog):
    client = api_client(error=RuntimeError("database password leaked"))

    for path in (
        "/locations",
        "/catalogue/locations?page=1&page_size=5",
        "/catalogue/facets",
    ):
        with caplog.at_level(logging.ERROR):
            response = client.get(path)

        assert response.status_code == 500
        assert response.json()["detail"] == "Unable to load destinations right now."
        assert "database password leaked" not in response.text
        assert "Unexpected error while listing locations" in caplog.text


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
