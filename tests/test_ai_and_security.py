from __future__ import annotations

import json
import logging
import urllib.error
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
import planner.ai as ai_module
import planner.auth as auth_module
from config import (
    ConfigError,
    get_ai_settings,
    get_catalogue_settings,
    parse_gemini_model,
    parse_supabase_url,
)
from planner.ai import genai as ai_genai
from planner.auth import AuthenticatedUser, verify_bearer_token
from planner.domain import LocationContext
from planner.errors import AuthenticationError, AuthUnavailableError
from planner.schemas import AiItineraryRequest, LocationCardOut, PublicTripOut
from planner.content import PRICING_NOTE
from seed_db import slugify
from tests.planning_fixtures import demo_location_contexts, demo_location_details, demo_planning_data

REQUEST = {
    "source": "Hyderabad",
    "destinations": ["Chennai", "Rameshwaram", "Ooty"],
    "days": 6,
    "budget": 100000,
    "preference": "any",
}

AI_ENV_NAMES = (
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_TIMEOUT_SECONDS",
    "AI_CACHE_TTL_SECONDS",
    "AI_RATE_LIMIT_REQUESTS",
    "AI_IP_RATE_LIMIT_REQUESTS",
    "AI_RATE_LIMIT_WINDOW_SECONDS",
    "AI_DAILY_QUOTA",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_AUTH_TIMEOUT_SECONDS",
)


class FakeRepository:
    def __init__(
        self,
        data=None,
        *,
        contexts: list[LocationContext] | None = None,
        details=None,
        error: Exception | None = None,
    ):
        self.data = data
        self.contexts = demo_location_contexts() if contexts is None else contexts
        self.details = details
        self.error = error
        self.context_requests: list[list[str]] = []

    def load_snapshot(self):
        if self.error is not None:
            raise self.error
        return self.data

    def get_location_contexts(self, city_names):
        if self.error is not None:
            raise self.error
        self.context_requests.append(list(city_names))
        wanted = {name.casefold() for name in city_names}
        return [item for item in self.contexts if item.name.casefold() in wanted]

    def get_location_details(self, location_name):
        if self.error is not None:
            raise self.error
        return self.details


@pytest.fixture
def ai_env(monkeypatch):
    for name in AI_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GEMINI_TIMEOUT_SECONDS", "4")


@pytest.fixture
def signed_in(monkeypatch):
    state = {"user": AuthenticatedUser(id="user-1", email="one@example.com")}
    monkeypatch.setattr(main, "get_request_user", lambda _request: state["user"])
    return state


@pytest.fixture
def repo(monkeypatch):
    fake = FakeRepository(demo_planning_data(), details=demo_location_details())
    monkeypatch.setattr(main, "get_planning_repository", lambda: fake)
    return fake


def _plan_and_option(client: TestClient, request: dict | None = None):
    response = client.post("/plan-trip", json=request or REQUEST)
    assert response.status_code == 200
    plan = response.json()
    return plan, plan["recommended_option_id"]


def _valid_guide_from_prompt(contents: str) -> dict:
    facts = json.loads(contents.split("FACTS:\n", 1)[1])
    days = []
    for day in facts["days"]:
        allowed = day["allowed_activities"]
        days.append(
            {
                "day": day["day"],
                "city": day["city"],
                "title": f"Explore {day['city']}",
                "summary": (
                    f"Take an easy day in {day['city']} with time for the planned "
                    "stops and a relaxed local walk."
                ),
                "activities": allowed[:2],
                "tip": "Keep the day flexible.",
            }
        )
    return {
        "headline": "Your grounded route through Tamil Nadu",
        "overview": (
            "This guide follows the validated route, planned stays and stored "
            "destination notes for each stop."
        ),
        "days": days,
    }


class FakeGemini:
    def __init__(self, handler=None):
        self.calls: list[dict] = []
        self.handler = handler or (lambda model, contents, config: _valid_guide_from_prompt(contents))

    def install(self, monkeypatch):
        fake = self

        class FakeModels:
            def generate_content(self, *, model, contents, config):
                fake.calls.append({"model": model, "contents": contents, "config": config})
                payload = fake.handler(model, contents, config)
                return SimpleNamespace(text=json.dumps(payload))

        class FakeClient:
            def __init__(self, api_key, **kwargs):
                fake.calls.append({"api_key": api_key, "http_options": kwargs.get("http_options")})
                self.models = FakeModels()

        monkeypatch.setattr(ai_genai, "Client", FakeClient)
        return fake


def _ai_payload(option_id: str | None = None, request: dict | None = None) -> dict:
    payload = {"request": request or REQUEST}
    if option_id is not None:
        payload["option_id"] = option_id
    return payload


def _expected_skeleton(plan_option: dict) -> list[dict]:
    days = []
    for stop in plan_option["itinerary"]:
        for _ in range(stop["days"]):
            days.append(
                {
                    "city": stop["city"],
                    "accommodation": stop["accommodation"]["name"],
                    "activities": [activity["name"] for activity in stop["activities"]],
                }
            )
    return days


def _assert_trusted_days(days: list[dict], skeleton: list[dict]) -> None:
    assert len(days) == len(skeleton)
    for index, (day, expected) in enumerate(zip(days, skeleton), start=1):
        assert day["day"] == index
        assert day["city"] == expected["city"]
        assert day["accommodation"] == expected["accommodation"]
        assert set(day["activities"]) <= set(expected["activities"])
        assert all(activity in expected["activities"] for activity in day["activities"])


# --- Endpoint authentication, structure, grounding and caching ---


def test_ai_itinerary_requires_authentication(repo, ai_env, monkeypatch):
    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("Gemini must not be called without authentication")

    monkeypatch.setattr(ai_genai, "Client", unexpected_client)
    client = TestClient(main.app)

    response = client.post("/ai/itinerary", json=_ai_payload("cheapest"))

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_REQUIRED"
    assert response.headers["www-authenticate"] == "Bearer"
    assert "detail" in response.json()


def test_location_info_ai_note_requires_authentication(repo, ai_env):
    client = TestClient(main.app)

    response = client.get("/location-info/Chennai?include_ai=true")

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_REQUIRED"
    fast = client.get("/location-info/Chennai?include_ai=false")
    assert fast.status_code == 200
    assert fast.json()["ai_pitch"] is None


def test_ai_guide_is_structured_grounded_and_uses_trusted_fields(
    repo, ai_env, signed_in, monkeypatch
):
    fake = FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    plan, option_id = _plan_and_option(client)
    recommended = next(option for option in plan["options"] if option["id"] == option_id)

    response = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    guide = response.json()
    assert guide["option_id"] == option_id
    assert guide["option_label"] == recommended["label"]
    assert guide["source_city"] == "Hyderabad"
    assert guide["generated_by"] == "gemini"
    assert guide["cached"] is False
    assert guide["notice"] is None
    assert guide["pricing_note"] == PRICING_NOTE
    skeleton = _expected_skeleton(recommended)
    _assert_trusted_days(guide["days"], skeleton)
    assert all(day["summary"] and day["title"] for day in guide["days"])
    assert all(day["tip"] for day in guide["days"])
    assert [source["city"] for source in guide["sources"]] == [
        "Chennai",
        "Rameshwaram",
        "Ooty",
    ]
    assert all(source["url"].startswith("https://example.test/") for source in guide["sources"])
    assert "html_itinerary" not in guide
    assert "Book your" not in response.text

    assert len(fake.calls) == 2
    client_call, model_call = fake.calls
    assert client_call["api_key"] == "test-gemini-key"
    assert client_call["http_options"].timeout == 4000
    assert model_call["model"] == "gemini-3.5-flash-lite"
    assert model_call["config"].response_mime_type == "application/json"
    assert "stored_description" in model_call["contents"]
    assert "A coastal city with long beaches" in model_call["contents"]
    assert "Do not add destinations" in model_call["contents"]
    assert model_call["config"].response_json_schema["required"] == [
        "headline",
        "overview",
        "days",
    ]
    assert set(model_call["config"].response_json_schema["properties"]) == {
        "headline",
        "overview",
        "days",
    }

    # The server asked for descriptions only for the planned destinations.
    assert repo.context_requests == [["Chennai", "Rameshwaram", "Ooty"]]


def test_ai_guide_defaults_to_recommended_option_and_caches(repo, ai_env, signed_in, monkeypatch):
    fake = FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    plan, option_id = _plan_and_option(client)

    first = client.post("/ai/itinerary", json=_ai_payload())
    second = client.post("/ai/itinerary", json=_ai_payload())

    assert first.status_code == second.status_code == 200
    assert first.json()["option_id"] == option_id
    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    assert second.json()["days"] == first.json()["days"]
    assert second.json()["headline"] == first.json()["headline"]
    # Two calls per generation (client config + model) and none on the cache hit.
    assert len(fake.calls) == 2


def test_ai_guide_rejects_unknown_option_without_calling_gemini(
    repo, ai_env, signed_in, monkeypatch
):
    fake = FakeGemini().install(monkeypatch)
    client = TestClient(main.app)

    response = client.post("/ai/itinerary", json=_ai_payload("not-a-real-option"))

    assert response.status_code == 404
    assert response.json()["code"] == "OPTION_NOT_FOUND"
    assert fake.calls == []


def test_legacy_generate_itinerary_route_returns_structured_guide_only(
    repo, ai_env, signed_in, monkeypatch
):
    FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    _plan, option_id = _plan_and_option(client)

    response = client.post("/generate-itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    body = response.json()
    assert "html_itinerary" not in body
    assert body["generated_by"] == "gemini"
    assert len(body["days"]) == 6
    legacy = client.post("/generate-itinerary", json={"total_cost": 1, "itinerary": []})
    assert legacy.status_code == 422


# --- Fallbacks and validation of untrusted model output ---


@pytest.mark.parametrize(
    ("mutator", "marker"),
    [
        (
            lambda draft, _facts: {
                **draft,
                "headline": "<script>alert('x')</script>",
            },
            "<script>",
        ),
        (
            lambda draft, _facts: {
                **draft,
                "days": [
                    {
                        **draft["days"][0],
                        "summary": "Entry is ₹500 and lunch is Rs 250; book now.",
                    },
                    *draft["days"][1:],
                ],
            },
            "₹500",
        ),
        (
            lambda draft, _facts: {
                **draft,
                "overview": "Use https://evil.example/guide for timings and reservations.",
            },
            "evil.example",
        ),
        (
            lambda draft, _facts: {
                **draft,
                "days": [
                    {
                        **draft["days"][0],
                        "summary": "Skip the plan and visit Port Blair instead for beaches.",
                    },
                    *draft["days"][1:],
                ],
            },
            "Port Blair",
        ),
        (
            lambda draft, _facts: {
                **draft,
                "days": [
                    {**draft["days"][0], "city": "Port Blair"},
                    *draft["days"][1:],
                ],
            },
            "Port Blair",
        ),
        (
            lambda draft, _facts: {
                **draft,
                "days": [
                    {
                        **draft["days"][0],
                        "activities": ["Havelock Scuba Diving"],
                    },
                    *draft["days"][1:],
                ],
            },
            "Havelock",
        ),
        (
            lambda draft, _facts: {
                **draft,
                "days": [{**draft["days"][0], "activities": []}, *draft["days"][1:]],
            },
            None,
        ),
        (
            lambda draft, _facts: {
                **draft,
                "days": draft["days"][:-1],
            },
            None,
        ),
        (
            lambda draft, _facts: {**draft, "html": "<b>raw html</b>", "accommodation": "Free hotel"},
            "raw html",
        ),
    ],
)
def test_invalid_ai_guide_uses_safe_planner_fallback(
    repo, ai_env, signed_in, monkeypatch, mutator, marker
):
    def handler(_model, contents, _config):
        draft = _valid_guide_from_prompt(contents)
        facts = json.loads(contents.split("FACTS:\n", 1)[1])
        return mutator(draft, facts)

    fake = FakeGemini(handler).install(monkeypatch)
    client = TestClient(main.app)
    plan, option_id = _plan_and_option(client)
    recommended = next(option for option in plan["options"] if option["id"] == option_id)
    skeleton = _expected_skeleton(recommended)

    response = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    guide = response.json()
    assert guide["generated_by"] == "planner_fallback"
    assert guide["cached"] is False
    assert "planner summary" in guide["notice"]
    _assert_trusted_days(guide["days"], skeleton)
    assert len(guide["sources"]) == 3
    if marker is not None:
        assert marker not in response.text
    assert len(fake.calls) == 2


def test_ai_guide_without_gemini_key_is_useful_fallback(
    repo, ai_env, signed_in, monkeypatch
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    def unexpected_client(*_args, **_kwargs):
        raise AssertionError("Gemini must not be called without a key")

    monkeypatch.setattr(ai_genai, "Client", unexpected_client)
    client = TestClient(main.app)
    plan, option_id = _plan_and_option(client)
    recommended = next(option for option in plan["options"] if option["id"] == option_id)
    skeleton = _expected_skeleton(recommended)

    response = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    guide = response.json()
    assert guide["generated_by"] == "planner_fallback"
    assert "not enabled" in guide["notice"]
    _assert_trusted_days(guide["days"], skeleton)
    assert guide["headline"].startswith("6-day route")
    assert "Rameshwaram" in guide["overview"]
    assert "Ooty" in guide["overview"]
    assert len(guide["sources"]) == 3
    assert all("₹" not in day["summary"] for day in guide["days"])


def test_ai_guide_provider_timeout_falls_back_without_secret_leak(
    repo, ai_env, signed_in, monkeypatch, caplog
):
    secret = "super-secret-gemini-key"

    class BrokenClient:
        def __init__(self, api_key, **kwargs):
            raise TimeoutError(f"timed out with key {api_key}")

    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setattr(ai_genai, "Client", BrokenClient)
    client = TestClient(main.app)
    plan, option_id = _plan_and_option(client)
    recommended = next(option for option in plan["options"] if option["id"] == option_id)

    with caplog.at_level(logging.WARNING):
        response = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    guide = response.json()
    assert guide["generated_by"] == "planner_fallback"
    assert "AI guidance was unavailable" in guide["notice"]
    _assert_trusted_days(guide["days"], _expected_skeleton(recommended))
    assert secret not in response.text
    assert secret not in caplog.text
    assert "Gemini itinerary guide failed for option" in caplog.text


def test_ai_guide_handles_malformed_json_and_empty_provider_output(
    repo, ai_env, signed_in, monkeypatch
):
    class MalformedModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text="not-json")

    class MalformedClient:
        def __init__(self, api_key, **kwargs):
            self.models = MalformedModels()

    monkeypatch.setattr(ai_genai, "Client", MalformedClient)
    client = TestClient(main.app)
    plan, option_id = _plan_and_option(client)
    recommended = next(option for option in plan["options"] if option["id"] == option_id)

    response = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    assert response.json()["generated_by"] == "planner_fallback"
    _assert_trusted_days(response.json()["days"], _expected_skeleton(recommended))


def test_ai_guide_retries_one_transient_gemini_error(repo, ai_env, signed_in, monkeypatch):
    class ServerError(Exception):
        code = 503

    calls = {"generate": 0, "sleep": []}

    class FlakyModels:
        def generate_content(self, *, model, contents, config):
            calls["generate"] += 1
            if calls["generate"] == 1:
                raise ServerError("temporarily unavailable")
            return SimpleNamespace(text=json.dumps(_valid_guide_from_prompt(contents)))

    class FlakyClient:
        def __init__(self, api_key, **kwargs):
            self.models = FlakyModels()

    monkeypatch.setattr(ai_genai, "Client", FlakyClient)
    monkeypatch.setattr(ai_module.time, "sleep", lambda seconds: calls["sleep"].append(seconds))
    client = TestClient(main.app)
    _plan, option_id = _plan_and_option(client)

    response = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert response.status_code == 200
    assert response.json()["generated_by"] == "gemini"
    assert calls["generate"] == 2
    assert calls["sleep"] == [0.4]


def test_ai_guide_unexpected_repository_error_is_safe(repo, ai_env, signed_in, caplog):
    repo.error = RuntimeError("postgres password should not leak")
    client = TestClient(main.app)

    with caplog.at_level(logging.ERROR):
        response = client.post("/ai/itinerary", json=_ai_payload())

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to generate a trip guide right now."
    assert "postgres password should not leak" not in response.text
    assert "Unexpected error while generating an AI itinerary guide" in caplog.text


# --- Quotas, rate limits and caching interaction ---


def test_ai_rate_limit_is_per_user_and_returns_retry_after(
    repo, ai_env, signed_in, monkeypatch
):
    monkeypatch.setenv("AI_RATE_LIMIT_REQUESTS", "1")
    monkeypatch.setenv("AI_RATE_LIMIT_WINDOW_SECONDS", "120")
    fake = FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    _plan, option_id = _plan_and_option(client)

    first = client.post("/ai/itinerary", json=_ai_payload(option_id))
    second = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert first.status_code == 200
    assert second.status_code == 429
    body = second.json()
    assert body["code"] == "AI_RATE_LIMITED"
    assert body["retry_after_seconds"] > 0
    assert second.headers["retry-after"] == str(body["retry_after_seconds"])
    assert "Too many AI requests" in body["detail"]
    assert len(fake.calls) == 2

    signed_in["user"] = AuthenticatedUser(id="user-2")
    third = client.post(
        "/ai/itinerary",
        json=_ai_payload(option_id),
        headers={"X-Forwarded-For": "203.0.113.20"},
    )
    assert third.status_code == 200


def test_ai_rate_limit_is_per_client_ip(repo, ai_env, signed_in, monkeypatch):
    monkeypatch.setenv("AI_RATE_LIMIT_REQUESTS", "5")
    monkeypatch.setenv("AI_IP_RATE_LIMIT_REQUESTS", "1")
    FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    _plan, option_id = _plan_and_option(client)
    headers = {"X-Forwarded-For": "203.0.113.9"}

    first = client.post("/ai/itinerary", json=_ai_payload(option_id), headers=headers)
    signed_in["user"] = AuthenticatedUser(id="user-2")
    blocked = client.post("/ai/itinerary", json=_ai_payload(option_id), headers=headers)
    other_ip = client.post(
        "/ai/itinerary",
        json=_ai_payload(option_id),
        headers={"X-Forwarded-For": "203.0.113.10"},
    )

    assert first.status_code == 200
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "AI_RATE_LIMITED"
    assert other_ip.status_code == 200


def test_ai_daily_quota_falls_back_then_resets_per_user(repo, ai_env, signed_in, monkeypatch):
    monkeypatch.setenv("AI_DAILY_QUOTA", "1")
    monkeypatch.setenv("AI_RATE_LIMIT_REQUESTS", "10")
    monkeypatch.setenv("AI_IP_RATE_LIMIT_REQUESTS", "10")
    fake = FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    _, option_id = _plan_and_option(client)
    second_request = {**REQUEST, "preference": "scenery", "budget": 110000}

    first = client.post("/ai/itinerary", json=_ai_payload(option_id))
    second = client.post("/ai/itinerary", json=_ai_payload(option_id, second_request))

    assert first.status_code == second.status_code == 200
    assert first.json()["generated_by"] == "gemini"
    assert second.json()["generated_by"] == "planner_fallback"
    assert "Daily AI limit" in second.json()["notice"]
    assert len(fake.calls) == 2  # only the first guide reached Gemini

    signed_in["user"] = AuthenticatedUser(id="user-2")
    third = client.post("/ai/itinerary", json=_ai_payload(option_id, second_request))
    assert third.status_code == 200
    assert third.json()["generated_by"] == "gemini"
    assert len(fake.calls) == 4


def test_ai_cache_hit_does_not_consume_quota(repo, ai_env, signed_in, monkeypatch):
    monkeypatch.setenv("AI_DAILY_QUOTA", "1")
    fake = FakeGemini().install(monkeypatch)
    client = TestClient(main.app)
    _, option_id = _plan_and_option(client)

    first = client.post("/ai/itinerary", json=_ai_payload(option_id))
    second = client.post("/ai/itinerary", json=_ai_payload(option_id))

    assert first.status_code == second.status_code == 200
    assert first.json()["generated_by"] == "gemini"
    assert second.json()["generated_by"] == "gemini"
    assert second.json()["cached"] is True
    assert len(fake.calls) == 2


# --- Location note validation and caching ---


def test_location_note_rejects_markup_and_prices(repo, ai_env, signed_in, monkeypatch):
    fake = FakeGemini(lambda *_args: {"note": "<b>Book now</b> for ₹500 and a free towel."}).install(
        monkeypatch
    )
    client = TestClient(main.app)

    response = client.get("/location-info/Chennai?include_ai=true")

    assert response.status_code == 200
    body = response.json()
    assert body["ai_pitch"] is None
    assert "AI note is unavailable" in body["ai_notice"]
    assert "<b>" not in response.text
    assert "₹500" not in response.text
    assert len(fake.calls) == 2


def test_location_note_is_cached_and_rate_limited(repo, ai_env, signed_in, monkeypatch):
    monkeypatch.setenv("AI_RATE_LIMIT_REQUESTS", "1")
    fake = FakeGemini(
        lambda *_args: {"note": "A coastal cultural gateway with beaches and heritage streets."}
    ).install(monkeypatch)
    client = TestClient(main.app)

    first = client.get("/location-info/Chennai?include_ai=true")
    second = client.get("/location-info/Chennai?include_ai=true")

    assert first.status_code == 200
    assert first.json()["ai_pitch"].startswith("A coastal cultural gateway")
    assert second.status_code == 429
    assert second.json()["code"] == "AI_RATE_LIMITED"

    signed_in["user"] = AuthenticatedUser(id="user-2")
    cached = client.get(
        "/location-info/Chennai?include_ai=true",
        headers={"X-Forwarded-For": "203.0.113.30"},
    )
    assert cached.status_code == 200
    assert cached.json()["ai_pitch"] == first.json()["ai_pitch"]
    assert len(fake.calls) == 2


# --- Authentication verifier and configuration ---


class _FakeUrlResponse:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int):
        return self.payload


def test_verify_bearer_token_checks_supabase_user_endpoint(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return _FakeUrlResponse(b'{"id":"abc-123","email":"person@example.com"}')

    monkeypatch.setattr(auth_module.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co/")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    monkeypatch.setenv("SUPABASE_AUTH_TIMEOUT_SECONDS", "3")

    user = verify_bearer_token("header.payload.signature")

    assert user == AuthenticatedUser(id="abc-123", email="person@example.com")
    request = captured["request"]
    assert request.full_url == "https://demo.supabase.co/auth/v1/user"
    headers = {key.lower(): value for key, value in request.headers.items()}
    assert headers["apikey"] == "public-anon-key"
    assert headers["authorization"] == "Bearer header.payload.signature"
    assert captured["timeout"] == 3


def test_verify_bearer_token_maps_failures_safely(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    token = "tok-secret-value"

    def unauthorized(_request, timeout):
        raise urllib.error.HTTPError(
            "https://demo.supabase.co/auth/v1/user", 401, "Unauthorized", {}, None
        )

    monkeypatch.setattr(auth_module.urllib.request, "urlopen", unauthorized)
    with pytest.raises(AuthenticationError) as exc_info:
        verify_bearer_token(token)
    assert token not in str(exc_info.value)
    assert "public-anon-key" not in str(exc_info.value)

    def unavailable(_request, timeout):
        raise urllib.error.URLError("network down")

    monkeypatch.setattr(auth_module.urllib.request, "urlopen", unavailable)
    with pytest.raises(AuthUnavailableError):
        verify_bearer_token(token)

    def bad_payload(_request, timeout):
        return _FakeUrlResponse(b'{"email":"missing-id@example.com"}')

    monkeypatch.setattr(auth_module.urllib.request, "urlopen", bad_payload)
    with pytest.raises(AuthUnavailableError):
        verify_bearer_token(token)

    with pytest.raises(AuthenticationError):
        verify_bearer_token("contains space")
    with pytest.raises(AuthenticationError):
        verify_bearer_token("x" * 9000)


def test_verify_bearer_token_requires_server_auth_configuration(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)

    with pytest.raises(AuthUnavailableError) as exc_info:
        verify_bearer_token("header.payload.signature")
    assert "SUPABASE_URL" in str(exc_info.value)
    assert "header.payload.signature" not in str(exc_info.value)


def test_ai_settings_defaults_validate_and_redact_secrets(monkeypatch):
    for name in AI_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "secret-gemini-key")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co/")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "secret-anon-key")

    settings = get_ai_settings()

    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.gemini_timeout_seconds == 12.0
    assert settings.cache_ttl_seconds == 3600
    assert settings.rate_limit_requests == 12
    assert settings.ip_rate_limit_requests == 60
    assert settings.rate_limit_window_seconds == 300
    assert settings.daily_quota == 25
    assert settings.supabase_url == "https://example.supabase.co"
    assert settings.auth_timeout_seconds == 5.0
    assert settings.gemini_configured is True
    assert settings.auth_configured is True
    rendered = repr(settings)
    assert "secret-gemini-key" not in rendered
    assert "secret-anon-key" not in rendered

    monkeypatch.setenv("GEMINI_TIMEOUT_SECONDS", "999")
    with pytest.raises(ConfigError):
        get_ai_settings()

    assert parse_supabase_url("https://example.supabase.co/") == "https://example.supabase.co"
    assert parse_supabase_url("") is None
    with pytest.raises(ConfigError):
        parse_supabase_url("https://example.supabase.co/path")
    assert parse_gemini_model("models/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"


def test_catalogue_settings_validate_cache_ttl(monkeypatch):
    monkeypatch.delenv("CATALOGUE_CACHE_TTL_SECONDS", raising=False)
    assert get_catalogue_settings().cache_ttl_seconds == 300

    monkeypatch.setenv("CATALOGUE_CACHE_TTL_SECONDS", "0")
    assert get_catalogue_settings().cache_ttl_seconds == 0

    monkeypatch.setenv("CATALOGUE_CACHE_TTL_SECONDS", "86400")
    assert get_catalogue_settings().cache_ttl_seconds == 86400

    for invalid in ("-1", "86401", "not-a-number"):
        monkeypatch.setenv("CATALOGUE_CACHE_TTL_SECONDS", invalid)
        with pytest.raises(ConfigError):
            get_catalogue_settings()


# --- Security headers, slugs and seed helpers ---


def test_api_responses_include_security_headers():
    client = TestClient(main.app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=(self)" in response.headers["permissions-policy"]
    assert response.headers["cross-origin-opener-policy"] == "same-origin"
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    assert "max-age=63072000" in response.headers["strict-transport-security"]
    assert "x-powered-by" not in {key.lower() for key in response.headers}


def test_response_slugs_and_option_ids_are_url_safe():
    assert LocationCardOut(name="Ooty", slug="ooty", currency="INR").slug == "ooty"
    assert PublicTripOut(
        slug="tamil-nadu-demo-circuit",
        title="Demo",
        author_name="Guide",
        summary="Summary",
        days=6,
        budget_inr=42000,
        travel_modes=[],
        is_demo=True,
        stops=[],
    ).slug == "tamil-nadu-demo-circuit"
    for bad_slug in ("Bad Slug", "ooty/../x", "ooty_lake", "-leading", "a--b", "x" * 81):
        with pytest.raises(ValidationError):
            LocationCardOut(name="X", slug=bad_slug, currency="INR")
    with pytest.raises(ValidationError):
        AiItineraryRequest(request=REQUEST, option_id="../cheapest")
    assert AiItineraryRequest(request=REQUEST, option_id="only-ferry").option_id == "only-ferry"
    assert slugify("  Coorg & Mysuru Trip!!  ") == "coorg-mysuru-trip"
    assert slugify("***") == "item"
    assert len(slugify("a" * 200)) == 80


def test_readiness_endpoint_checks_database_and_fails_closed(monkeypatch, caplog):
    class ReadyRepository:
        def ping(self):
            return None

    monkeypatch.setattr(main, "get_planning_repository", lambda: ReadyRepository())
    client = TestClient(main.app)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}

    class BrokenRepository:
        def ping(self):
            raise RuntimeError("postgres://user:secret@db.internal unavailable")

    monkeypatch.setattr(main, "get_planning_repository", lambda: BrokenRepository())
    with caplog.at_level(logging.WARNING, logger="main"):
        response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": "error"},
    }
    assert "secret" not in response.text
    assert "RuntimeError" in caplog.text
    assert "secret" not in caplog.text


def test_structured_request_logs_and_request_id(caplog):
    client = TestClient(main.app)
    caplog.set_level(logging.INFO, logger="stp.access")
    response = client.get(
        "/health",
        headers={
            "X-Request-ID": "smoke-request-1",
            "Authorization": "Bearer secret-token-value",
        },
    )
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "smoke-request-1"
    records = [record.getMessage() for record in caplog.records if record.name == "stp.access"]
    assert records
    payload = json.loads(records[-1])
    assert payload["event"] == "http_request"
    assert payload["request_id"] == "smoke-request-1"
    assert payload["method"] == "GET"
    assert payload["path"] == "/health"
    assert payload["status"] == 200
    assert isinstance(payload["duration_ms"], (int, float))
    assert "secret-token-value" not in records[-1]

    generated = client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
    assert generated.headers["x-request-id"] != "bad id with spaces"
    assert len(generated.headers["x-request-id"]) == 32
