import logging
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
from planner.domain import PlanningData
from planner.schemas import TransportMode, TripRequest
from tests.planning_fixtures import demo_planning_data


class FakeRepository:
    def __init__(
        self,
        data=None,
        error: Exception | None = None,
        description: str | None = None,
    ):
        self.data = data
        self.error = error
        self.description = description

    def load_snapshot(self):
        if self.error is not None:
            raise self.error
        return self.data

    def get_location_description(self, location_name: str):
        return self.description


@pytest.fixture
def api_client(monkeypatch):
    def _make(
        data=None,
        error: Exception | None = None,
        description: str | None = None,
    ):
        repository = FakeRepository(data, error, description)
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


def test_location_info_reads_description_from_repository(api_client, monkeypatch):
    client = api_client(description="A city beside the Bay of Bengal.")
    original_getenv = main.os.getenv
    monkeypatch.setattr(
        main.os,
        "getenv",
        lambda key, default=None: None if key == "GEMINI_API_KEY" else original_getenv(key, default),
    )

    response = client.get("/location-info/Chennai")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Chennai"
    assert "A city beside the Bay of Bengal." in body["description"]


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
