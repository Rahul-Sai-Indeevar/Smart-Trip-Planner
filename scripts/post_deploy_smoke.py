"""Deployment smoke checks for the Smart Trip Planner API and frontend.

Usage (never commit credentials; prefer environment variables in CI/providers):

    python scripts/post_deploy_smoke.py \
        --api-url https://<api-host> --web-url https://<frontend-host>

Optional authenticated journey:
    SMOKE_EMAIL / SMOKE_PASSWORD          existing confirmed test account
    or SMOKE_SIGNUP_EMAIL / SMOKE_SIGNUP_PASSWORD (staging only; account remains)

Set ``--expect-fallback`` on a staging deployment with GEMINI_API_KEY unset to
prove the deterministic planner fallback path. In production either Gemini or
fallback is accepted unless ``--expect-gemini`` is passed.

The script stores/deletes one saved trip for the authenticated test account and
prints only statuses/check names, never tokens, passwords or keys.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_REQUEST = {
    "source": "Hyderabad",
    "destinations": ["Chennai", "Rameshwaram", "Ooty"],
    "days": 6,
    "budget": 100000,
    "preference": "any",
    "travel_modes": [],
    "return_to_source": True,
}

SUMMARY_KEYS = {
    "name",
    "slug",
    "state",
    "lat",
    "lon",
    "region",
    "themes",
    "coverage_level",
    "best_season",
    "ideal_days",
    "budget_tier",
    "avg_food_cost_per_day",
    "source_url",
    "last_verified_at",
}
HEAVY_LOCATION_KEYS = {
    "description",
    "primary_image",
    "currency",
    "price_checked_at",
    "hotels",
    "activities",
}


def _is_lightweight_summary(item: Any) -> bool:
    return (
        isinstance(item, dict)
        and SUMMARY_KEYS <= set(item)
        and not (HEAVY_LOCATION_KEYS & set(item))
        and bool(item.get("slug"))
        and isinstance(item.get("themes"), list)
        and str(item.get("source_url") or "").startswith("https://")
        and bool(item.get("last_verified_at"))
    )


class SmokeFailure(RuntimeError):
    pass


def _request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: Any = None,
    timeout: float = 20.0,
) -> tuple[int, dict[str, str], Any]:
    data = None
    request_headers = dict(headers or {})
    request_headers.setdefault("Accept", "application/json")
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        request_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(
        url, data=data, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            response_headers = {key.lower(): value for key, value in response.headers.items()}
            raw = response.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        response_headers = {key.lower(): value for key, value in exc.headers.items()}
        raw = exc.read()
    except urllib.error.URLError as exc:
        raise SmokeFailure(f"Unable to reach {urllib.parse.urlsplit(url).netloc}.") from exc
    if not raw:
        return status, response_headers, None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = raw.decode("utf-8", errors="replace")
    return status, response_headers, payload


def _require(condition: bool, message: str, checks: dict[str, Any]) -> None:
    checks[message] = bool(condition)
    if not condition:
        raise SmokeFailure(message)


def _jwt_subject(token: str) -> str | None:
    try:
        payload = token.split(".", 2)[1]
        padded = payload + "=" * (-len(payload) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        subject = decoded.get("sub")
        return str(subject) if subject else None
    except Exception:  # noqa: BLE001
        return None


def run_smoke(
    *,
    api_url: str,
    web_url: str,
    timeout: float = 20.0,
    request_payload: dict[str, Any] | None = None,
    email: str | None = None,
    password: str | None = None,
    signup_email: str | None = None,
    signup_password: str | None = None,
    require_auth: bool = False,
    expect_fallback: bool = False,
    expect_gemini: bool = False,
) -> dict[str, Any]:
    api = api_url.rstrip("/")
    web = web_url.rstrip("/")
    plan_request = request_payload or DEFAULT_REQUEST
    checks: dict[str, Any] = {}

    status, _headers, payload = _request("GET", f"{api}/health", timeout=timeout)
    _require(
        status == 200 and isinstance(payload, dict) and payload.get("status") == "ok",
        "api_health",
        checks,
    )

    status, _headers, payload = _request("GET", f"{api}/ready", timeout=timeout)
    _require(
        status == 200
        and isinstance(payload, dict)
        and payload.get("status") == "ready"
        and payload.get("checks", {}).get("database") == "ok",
        "api_ready_database",
        checks,
    )

    status, _headers, locations = _request("GET", f"{api}/locations", timeout=timeout)
    _require(
        status == 200
        and isinstance(locations, list)
        and len(locations) > 0
        and any(card.get("name") == "Hampi" and card.get("region") for card in locations),
        "public_locations",
        checks,
    )

    status, catalogue_headers, catalogue_page = _request(
        "GET",
        f"{api}/catalogue/locations?region=South%20India&theme=heritage&page=1&page_size=5",
        timeout=timeout,
    )
    _require(
        status == 200
        and isinstance(catalogue_page, dict)
        and isinstance(catalogue_page.get("items"), list)
        and 0 < len(catalogue_page.get("items", [])) <= 5
        and catalogue_page.get("page") == 1
        and catalogue_page.get("page_size") == 5
        and isinstance(catalogue_page.get("total"), int)
        and catalogue_page.get("total", 0) >= len(catalogue_page.get("items", []))
        and isinstance(catalogue_page.get("total_pages"), int)
        and all(
            _is_lightweight_summary(item)
            and item.get("region") == "South India"
            and "heritage" in item.get("themes", [])
            for item in catalogue_page.get("items", [])
        )
        and "public, max-age=" in catalogue_headers.get("cache-control", ""),
        "catalogue_filters_pagination",
        checks,
    )

    status, facets_headers, facets = _request(
        "GET", f"{api}/catalogue/facets", timeout=timeout
    )
    _require(
        status == 200
        and isinstance(facets, dict)
        and facets.get("total", 0) >= 25
        and "South India" in facets.get("regions", [])
        and "heritage" in facets.get("themes", [])
        and bool(facets.get("seasons"))
        and {"budget", "midrange", "premium"} <= set(facets.get("budget_tiers", []))
        and "public, max-age=" in facets_headers.get("cache-control", ""),
        "catalogue_facets",
        checks,
    )

    status, suggest_headers, suggestions = _request(
        "GET", f"{api}/catalogue/suggest?q=ch&limit=5", timeout=timeout
    )
    _require(
        status == 200
        and isinstance(suggestions, list)
        and 0 < len(suggestions) <= 5
        and any(item.get("name") == "Chennai" for item in suggestions)
        and all(_is_lightweight_summary(item) for item in suggestions)
        and "public, max-age=" in suggest_headers.get("cache-control", ""),
        "catalogue_suggestions",
        checks,
    )

    status, ready_headers, ready_suggestions = _request(
        "GET",
        f"{api}/catalogue/suggest?q=mumbai&limit=5&plan_ready=true",
        timeout=timeout,
    )
    status_overview, _overview_headers, overview_suggestions = _request(
        "GET",
        f"{api}/catalogue/suggest?q=aurangabad&limit=5&plan_ready=true",
        timeout=timeout,
    )
    _require(
        status == 200
        and status_overview == 200
        and isinstance(ready_suggestions, list)
        and 0 < len(ready_suggestions) <= 5
        and any(item.get("name") == "Mumbai" for item in ready_suggestions)
        and all(
            item.get("coverage_level") == "full"
            for item in ready_suggestions
        )
        and isinstance(overview_suggestions, list)
        and all(item.get("name") != "Aurangabad" for item in overview_suggestions)
        and "public, max-age=" in ready_headers.get("cache-control", ""),
        "catalogue_suggest_plan_ready",
        checks,
    )

    status, map_headers, map_page = _request(
        "GET",
        f"{api}/catalogue/map?bbox=72.5,8,80.5,16&limit=10",
        timeout=timeout,
    )
    map_items = map_page.get("items", []) if isinstance(map_page, dict) else []
    map_total = map_page.get("total", 0) if isinstance(map_page, dict) else 0
    _require(
        status == 200
        and isinstance(map_page, dict)
        and isinstance(map_items, list)
        and 0 < len(map_items) <= 10
        and isinstance(map_total, int)
        and map_total >= len(map_items)
        and map_page.get("limit") == 10
        and map_page.get("truncated") is (map_total > len(map_items))
        and all(
            _is_lightweight_summary(item)
            and isinstance(item.get("lat"), (int, float))
            and isinstance(item.get("lon"), (int, float))
            and 8 <= item["lat"] <= 16
            and 72.5 <= item["lon"] <= 80.5
            for item in map_items
        )
        and "public, max-age=" in map_headers.get("cache-control", ""),
        "catalogue_map_viewport",
        checks,
    )

    status, nearest_headers, nearest = _request(
        "GET",
        f"{api}/catalogue/nearest?lat=13.0827&lon=80.2707",
        timeout=timeout,
    )
    _require(
        status == 200
        and _is_lightweight_summary(nearest)
        and nearest.get("name") == "Chennai"
        and nearest_headers.get("cache-control") == "private, no-store",
        "catalogue_nearest_private",
        checks,
    )

    status, ready_nearest_headers, ready_nearest = _request(
        "GET",
        f"{api}/catalogue/nearest?lat=19.88&lon=75.32&plan_ready=true",
        timeout=timeout,
    )
    _require(
        status == 200
        and _is_lightweight_summary(ready_nearest)
        and ready_nearest.get("coverage_level") == "full"
        and ready_nearest.get("name") != "Aurangabad"
        and ready_nearest_headers.get("cache-control") == "private, no-store",
        "catalogue_nearest_plan_ready_private",
        checks,
    )

    status, _headers, patterns = _request(
        "GET",
        f"{api}/service-patterns?from=Bengaluru&to=Hampi&mode=TRAIN",
        timeout=timeout,
    )
    _require(
        status == 200
        and isinstance(patterns, list)
        and len(patterns) >= 1
        and all(
            pattern.get("from_city") == "Bengaluru"
            and pattern.get("to_city") == "Hampi"
            and pattern.get("mode") == "TRAIN"
            and pattern.get("service_name")
            and bool(pattern.get("notes"))
            and "Indicative planning window only" in pattern.get("notes", "")
            and str(pattern.get("source_url", "")).startswith("https://")
            and bool(pattern.get("last_verified_at"))
            and (
                pattern.get("frequency_minutes") is not None
                or pattern.get("departures_per_day") is not None
                or (
                    pattern.get("first_departure")
                    and pattern.get("last_departure")
                )
            )
            for pattern in patterns
        ),
        "curated_service_patterns",
        checks,
    )

    status, _headers, details = _request(
        "GET",
        f"{api}/location-info/Chennai?include_ai=false",
        timeout=timeout,
    )
    _require(
        status == 200
        and isinstance(details, dict)
        and bool(details.get("description"))
        and details.get("slug") == "chennai"
        and isinstance(details.get("avg_food_cost_per_day"), int)
        and details.get("avg_food_cost_per_day", 0) > 0
        and bool(details.get("region"))
        and isinstance(details.get("images"), list)
        and isinstance(details.get("hotels"), list)
        and len(details.get("hotels", [])) > 0
        and isinstance(details.get("activities"), list)
        and len(details.get("activities", [])) > 0
        and isinstance(details.get("nearby_excursions"), list)
        and len(details.get("nearby_excursions", [])) > 0,
        "public_location_info_fast_path",
        checks,
    )

    status, _headers, pilot_details = _request(
        "GET",
        f"{api}/location-info/Amritsar?include_ai=false",
        timeout=timeout,
    )
    _require(
        status == 200
        and isinstance(pilot_details, dict)
        and pilot_details.get("slug") == "amritsar"
        and pilot_details.get("coverage_level") == "full"
        and pilot_details.get("details_limited") is False
        and bool(pilot_details.get("best_season"))
        and pilot_details.get("ideal_days", 0) >= 1
        and pilot_details.get("avg_food_cost_per_day") == 850
        and len(pilot_details.get("hotels", [])) == 2
        and len(pilot_details.get("activities", [])) == 4
        and len(pilot_details.get("nearby_excursions", [])) == 2,
        "public_pilot_full_location_depth",
        checks,
    )

    status, _headers, standard_details = _request(
        "GET",
        f"{api}/location-info/Chandigarh?include_ai=false",
        timeout=timeout,
    )
    _require(
        status == 200
        and isinstance(standard_details, dict)
        and standard_details.get("coverage_level") == "standard"
        and standard_details.get("details_limited") is True
        and str(standard_details.get("coverage_note", "")).startswith(
            "Details limited:"
        )
        and isinstance(standard_details.get("images"), list)
        and len(standard_details.get("images", [])) >= 2
        and isinstance(standard_details.get("highlights"), list)
        and len(standard_details.get("highlights", [])) == 3
        and all(
            item.get("name")
            and item.get("description")
            and str(item.get("source_url", "")).startswith("https://")
            for item in standard_details.get("highlights", [])
        )
        and standard_details.get("best_season") == "October–March"
        and standard_details.get("ideal_days") == 2
        and standard_details.get("budget_tier") == "midrange"
        and standard_details.get("avg_food_cost_per_day") == 950
        and standard_details.get("hotels") == []
        and standard_details.get("activities") == []
        and standard_details.get("nearby_excursions") == [],
        "public_standard_location_metadata_highlights",
        checks,
    )

    status, recommendation_headers, recommendations = _request(
        "GET",
        f"{api}/catalogue/locations/delhi/recommendations?limit=4",
        timeout=timeout,
    )
    _require(
        status == 200
        and isinstance(recommendations, dict)
        and recommendations.get("location", {}).get("slug") == "delhi"
        and recommendations.get("location", {}).get("avg_food_cost_per_day", 0) > 0
        and any(
            item.get("name") == "Agra"
            and item.get("distance_km", 0) > 0
            and "heritage" in item.get("shared_themes", [])
            for item in recommendations.get("nearby", [])
        )
        and bool(recommendations.get("similar"))
        and all(
            item.get("shared_themes") or item.get("shared_activity_tags")
            for item in recommendations.get("similar", [])
        )
        and "public, max-age=" in recommendation_headers.get("cache-control", ""),
        "catalogue_recommendations",
        checks,
    )

    status, _headers, unauth_note = _request(
        "GET", f"{api}/location-info/Chennai?include_ai=true", timeout=timeout
    )
    _require(
        status == 401
        and isinstance(unauth_note, dict)
        and unauth_note.get("code") == "AUTH_REQUIRED",
        "ai_note_requires_auth",
        checks,
    )

    status, _headers, unauth_guide = _request(
        "POST",
        f"{api}/ai/itinerary",
        body={"request": plan_request},
        timeout=timeout,
    )
    _require(
        status == 401
        and isinstance(unauth_guide, dict)
        and unauth_guide.get("code") == "AUTH_REQUIRED",
        "ai_guide_requires_auth",
        checks,
    )

    status, oversized_headers, oversized_body = _request(
        "POST",
        f"{api}/plan-trip",
        body={"source": "x" * (65 * 1024)},
        timeout=timeout,
    )
    _require(
        status == 413
        and isinstance(oversized_body, dict)
        and oversized_body.get("detail") == "Request body is too large."
        and oversized_headers.get("x-content-type-options") == "nosniff",
        "oversized_request_rejected",
        checks,
    )

    status, _headers, plan = _request(
        "POST", f"{api}/plan-trip", body=plan_request, timeout=timeout
    )
    _require(
        status == 200
        and isinstance(plan, dict)
        and bool(plan.get("options"))
        and float(plan.get("total_cost", 0)) <= float(plan_request["budget"]),
        "plan_trip_within_budget",
        checks,
    )
    recommended_id = plan.get("recommended_option_id")
    option = next(
        (item for item in plan.get("options", []) if item.get("id") == recommended_id),
        plan.get("options", [{}])[0],
    )
    _require(
        bool(option and option.get("id")),
        "plan_trip_has_recommended_option",
        checks,
    )
    plan_legs = [
        leg
        for item in plan.get("options", [])
        for leg in item.get("travel_route", {}).get("legs", [])
    ]
    plan_patterns = [
        pattern
        for leg in plan_legs
        for pattern in leg.get("service_patterns", [])
    ]
    _require(
        bool(plan_patterns)
        and all(
            pattern.get("from_city") == leg.get("from")
            and pattern.get("to_city") == leg.get("to")
            and pattern.get("mode") == leg.get("mode")
            and "Indicative planning window only" in pattern.get("notes", "")
            for leg in plan_legs
            for pattern in leg.get("service_patterns", [])
        )
        and all(
            isinstance(leg.get("service_patterns", []), list)
            for leg in plan_legs
        ),
        "plan_trip_service_patterns",
        checks,
    )

    guidance = plan.get("guidance") if isinstance(plan, dict) else None
    budget_guidance = (
        guidance.get("budget") if isinstance(guidance, dict) else None
    )
    time_guidance = guidance.get("time") if isinstance(guidance, dict) else None
    max_option_cost = max(
        float(item.get("total_cost", 0)) for item in plan.get("options", [])
    )
    _require(
        isinstance(guidance, dict)
        and isinstance(budget_guidance, dict)
        and budget_guidance.get("requested") == plan_request["budget"]
        and budget_guidance.get("recommended") == max_option_cost
        and budget_guidance.get("surplus")
        == max(0, plan_request["budget"] - max_option_cost)
        and isinstance(time_guidance, dict)
        and time_guidance.get("requested_days") == plan_request["days"]
        and isinstance(time_guidance.get("nearby_places"), list)
        and (
            time_guidance.get("ideal_days") is None
            or (
                isinstance(time_guidance.get("ideal_days"), int)
                and time_guidance["ideal_days"] >= 1
            )
        )
        and (
            time_guidance.get("extra_days") is None
            or (
                time_guidance.get("ideal_days") is not None
                and time_guidance["extra_days"]
                == max(0, plan_request["days"] - time_guidance["ideal_days"])
            )
        ),
        "plan_trip_guidance",
        checks,
    )

    status, _headers, excess_plan = _request(
        "POST",
        f"{api}/plan-trip",
        body={
            **plan_request,
            "destinations": ["Chennai"],
            "days": 10,
            "budget": 500000,
        },
        timeout=timeout,
    )
    excess_guidance = (
        excess_plan.get("guidance") if isinstance(excess_plan, dict) else None
    )
    excess_budget = (
        excess_guidance.get("budget") if isinstance(excess_guidance, dict) else None
    )
    excess_time = (
        excess_guidance.get("time") if isinstance(excess_guidance, dict) else None
    )
    excess_nearby = (
        excess_time.get("nearby_places", []) if isinstance(excess_time, dict) else []
    )
    _require(
        status == 200
        and isinstance(excess_plan, dict)
        and isinstance(excess_budget, dict)
        and bool(excess_budget.get("note"))
        and excess_budget.get("recommended", 0) < 500000
        and excess_budget.get("surplus")
        == 500000 - excess_budget.get("recommended", 0)
        and isinstance(excess_time, dict)
        and isinstance(excess_time.get("extra_days"), int)
        and excess_time["extra_days"] > 0
        and bool(excess_time.get("note"))
        and isinstance(excess_nearby, list)
        and 0 < len(excess_nearby) <= 3
        and all(
            item.get("name") != "Chennai"
            and isinstance(item.get("distance_km"), (int, float))
            and item["distance_km"] <= 750
            and item.get("ideal_days") is not None
            for item in excess_nearby
        ),
        "plan_trip_guidance_excess",
        checks,
    )

    status, _headers, unavailable = _request(
        "POST",
        f"{api}/plan-trip",
        body={
            **plan_request,
            "destinations": ["Aurangabad"],
            "days": 3,
            "budget": 50000,
        },
        timeout=timeout,
    )
    unavailable_suggestions = (
        unavailable.get("suggested_destinations", [])
        if isinstance(unavailable, dict)
        else []
    )
    _require(
        status == 422
        and isinstance(unavailable, dict)
        and unavailable.get("code") == "PLANNING_UNAVAILABLE"
        and unavailable.get("city") == "Aurangabad"
        and unavailable.get("coverage_level") == "standard"
        and "overview-only" in unavailable.get("detail", "")
        and isinstance(unavailable_suggestions, list)
        and 0 < len(unavailable_suggestions) <= 3
        and all(
            item.get("name")
            and isinstance(item.get("distance_km"), (int, float))
            and item.get("ideal_days") is not None
            for item in unavailable_suggestions
        )
        and "Traceback" not in json.dumps(unavailable),
        "planning_unavailable_overview_city",
        checks,
    )

    status, _headers, missing = _request(
        "GET",
        f"{api}/location-info/Atlantis?include_ai=false",
        timeout=timeout,
    )
    _require(
        status == 404
        and isinstance(missing, dict)
        and missing.get("code") == "CITY_NOT_FOUND"
        and "Traceback" not in json.dumps(missing),
        "safe_404_error",
        checks,
    )

    status, headers, _home = _request("GET", f"{web}/", timeout=timeout)
    csp = headers.get("content-security-policy", "")
    _require(
        status == 200
        and "default-src 'self'" in csp
        and "frame-ancestors 'none'" in csp
        and headers.get("x-content-type-options") == "nosniff"
        and headers.get("x-frame-options") == "DENY"
        and "x-powered-by" not in headers,
        "frontend_security_headers",
        checks,
    )

    supabase_url = (
        os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or ""
    ).rstrip("/")
    supabase_key = (
        os.getenv("SUPABASE_ANON_KEY")
        or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
        or os.getenv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
        or ""
    ).strip()

    access_token: str | None = None
    user_id: str | None = None
    signup_email = signup_email or os.getenv("SMOKE_SIGNUP_EMAIL")
    signup_password = signup_password or os.getenv("SMOKE_SIGNUP_PASSWORD")
    email = email or os.getenv("SMOKE_EMAIL")
    password = password or os.getenv("SMOKE_PASSWORD")

    if (email and password) or (signup_email and signup_password):
        _require(bool(supabase_url and supabase_key), "smoke_supabase_env_present", checks)
        if email and password:
            status, _headers, auth = _request(
                "POST",
                f"{supabase_url}/auth/v1/token?grant_type=password",
                headers={"apikey": supabase_key},
                body={"email": email, "password": password},
                timeout=timeout,
            )
        else:
            status, _headers, auth = _request(
                "POST",
                f"{supabase_url}/auth/v1/signup",
                headers={"apikey": supabase_key},
                body={"email": signup_email, "password": signup_password},
                timeout=timeout,
            )
        access_token = auth.get("access_token") if isinstance(auth, dict) else None
        if not access_token and isinstance(auth, dict):
            access_token = (auth.get("session") or {}).get("access_token")
        user_id = (
            ((auth.get("user") or auth.get("session", {}).get("user") or {}).get("id"))
            if isinstance(auth, dict)
            else None
        )
        if not user_id and access_token:
            user_id = _jwt_subject(access_token)
        _require(
            status == 200 and bool(access_token) and bool(user_id),
            "supabase_auth_session",
            checks,
        )
    elif require_auth:
        raise SmokeFailure(
            "Authenticated smoke requested; set SMOKE_EMAIL/SMOKE_PASSWORD "
            "or SMOKE_SIGNUP_EMAIL/SMOKE_SIGNUP_PASSWORD."
        )
    else:
        checks["authenticated_journey"] = "skipped"

    if access_token and user_id:
        auth_headers = {"Authorization": f"Bearer {access_token}"}
        status, _headers, guide = _request(
            "POST",
            f"{api}/ai/itinerary",
            headers=auth_headers,
            body={"request": plan_request, "option_id": option["id"]},
            timeout=max(timeout, 45.0),
        )
        _require(
            status == 200
            and isinstance(guide, dict)
            and guide.get("generated_by") in {"gemini", "planner_fallback"}
            and isinstance(guide.get("days"), list)
            and len(guide["days"]) > 0
            and isinstance(guide.get("sources"), list)
            and "html_itinerary" not in guide,
            "authenticated_ai_guide_grounded",
            checks,
        )
        if expect_fallback:
            _require(
                guide.get("generated_by") == "planner_fallback"
                and bool(guide.get("notice")),
                "ai_failure_fallback",
                checks,
            )
        elif expect_gemini:
            _require(
                guide.get("generated_by") == "gemini",
                "ai_gemini_grounded",
                checks,
            )
        else:
            checks["ai_generated_by"] = guide.get("generated_by")

        rest_url = f"{supabase_url}/rest/v1"
        rest_headers = {
            "apikey": supabase_key,
            "Authorization": f"Bearer {access_token}",
            "Prefer": "return=representation",
        }
        status, _headers, saved = _request(
            "POST",
            f"{rest_url}/saved_trips?select=id,share_token",
            headers=rest_headers,
            body={
                "user_id": user_id,
                "title": "Post-deploy smoke test trip",
                "request": plan_request,
                "plan": plan,
                "selected_option_id": option["id"],
            },
            timeout=timeout,
        )
        saved_row = saved[0] if isinstance(saved, list) and saved else None
        _require(
            status == 201 and isinstance(saved_row, dict) and bool(saved_row.get("id")),
            "saved_trip_insert",
            checks,
        )
        trip_id = saved_row["id"]
        share_token = saved_row.get("share_token")
        try:
            query_id = urllib.parse.quote(str(trip_id), safe="")
            status, _headers, owned = _request(
                "GET",
                f"{rest_url}/saved_trips?id=eq.{query_id}&select=id,title",
                headers=rest_headers,
                timeout=timeout,
            )
            _require(
                status == 200
                and isinstance(owned, list)
                and len(owned) == 1
                and owned[0].get("id") == trip_id,
                "saved_trip_reopen_owner",
                checks,
            )
            status, _headers, anon_private = _request(
                "GET",
                f"{rest_url}/saved_trips?id=eq.{query_id}&select=id",
                headers={"apikey": supabase_key},
                timeout=timeout,
            )
            _require(
                status == 200
                and isinstance(anon_private, list)
                and anon_private == [],
                "anonymous_cannot_read_private_saved_trip",
                checks,
            )

            status, _headers, updated = _request(
                "PATCH",
                f"{rest_url}/saved_trips?id=eq.{query_id}&select=is_public",
                headers=rest_headers,
                body={"is_public": True},
                timeout=timeout,
            )
            _require(
                status == 200
                and isinstance(updated, list)
                and len(updated) == 1
                and updated[0].get("is_public") is True,
                "saved_trip_publish",
                checks,
            )

            if share_token:
                token_query = urllib.parse.quote(str(share_token), safe="")
                status, _headers, shared = _request(
                    "GET",
                    f"{rest_url}/shared_trips?share_token=eq.{token_query}&select=*",
                    headers={"apikey": supabase_key},
                    timeout=timeout,
                )
                _require(
                    status == 200
                    and isinstance(shared, list)
                    and len(shared) == 1
                    and shared[0].get("id") == trip_id
                    and "user_id" not in shared[0],
                    "public_shared_trip_view",
                    checks,
                )
                status, _headers, _anon_owner_column = _request(
                    "GET",
                    f"{rest_url}/saved_trips?select=user_id&limit=1",
                    headers={"apikey": supabase_key},
                    timeout=timeout,
                )
                _require(
                    status in {401, 403},
                    "anonymous_cannot_read_saved_trip_owner_column",
                    checks,
                )
        finally:
            status, _headers, _deleted = _request(
                "DELETE",
                f"{rest_url}/saved_trips?id=eq.{urllib.parse.quote(str(trip_id), safe='')}&select=id",
                headers=rest_headers,
                timeout=timeout,
            )
            if status not in {200, 204}:
                checks["cleanup_delete_saved_trip"] = False
                raise SmokeFailure("cleanup_delete_saved_trip")
            checks["cleanup_delete_saved_trip"] = True

    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=os.getenv("SMOKE_API_URL", ""))
    parser.add_argument("--web-url", default=os.getenv("SMOKE_WEB_URL", ""))
    parser.add_argument("--require-auth", action="store_true")
    parser.add_argument("--expect-fallback", action="store_true")
    parser.add_argument("--expect-gemini", action="store_true")
    args = parser.parse_args(argv)
    if not args.api_url or not args.web_url:
        parser.error("--api-url and --web-url are required (or SMOKE_API_URL / SMOKE_WEB_URL)")
    if args.expect_fallback and args.expect_gemini:
        parser.error("choose only one of --expect-fallback or --expect-gemini")
    try:
        checks = run_smoke(
            api_url=args.api_url,
            web_url=args.web_url,
            timeout=float(os.getenv("SMOKE_TIMEOUT_SECONDS", "20")),
            require_auth=args.require_auth,
            expect_fallback=args.expect_fallback,
            expect_gemini=args.expect_gemini,
        )
    except SmokeFailure as exc:
        print(json.dumps({"ok": False, "failed": str(exc)}, indent=2))
        return 1
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "failed": type(exc).__name__}, indent=2))
        return 1
    print(json.dumps({"ok": True, "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
