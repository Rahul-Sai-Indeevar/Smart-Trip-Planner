"""Grounded, structured Gemini guides with caching, quotas and safe fallbacks."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable
from urllib.parse import urlparse

from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from config import AISettings, get_ai_settings
from planner.content import PRICING_NOTE
from planner.domain import LocationContext, LocationDetails
from planner.errors import AIRateLimitedError
from planner.schemas import (
    AiDayOut,
    AiItineraryResponse,
    AiSourceOut,
    TripOptionOut,
    TripRequest,
)


logger = logging.getLogger(__name__)

MAX_CACHE_ENTRIES = 128
MAX_NOTE_CACHE_ENTRIES = 256

HTML_TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PRICE_RE = re.compile(
    r"(?i)(?:₹|€|£|\$|\b(?:rs\.?|inr|rupees?|usd|dollars?)\b)"
)
URL_RE = re.compile(r"(?i)(?:https?://|www\.|javascript:)")
MARKDOWN_LINK_RE = re.compile(r"!?\[[^\]\n]+\]\([^)\n]+\)")


class InvalidAiOutput(ValueError):
    """A safe, reason-coded validation failure (never includes model text)."""


class LocationNoteDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    note: str = Field(min_length=10, max_length=600)


class AiDayDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    day: int = Field(ge=1, le=60)
    city: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=3, max_length=100)
    summary: str = Field(min_length=20, max_length=450)
    activities: list[str] = Field(default_factory=list, max_length=3)
    tip: str = Field(default="", max_length=220)


class AiItineraryDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    headline: str = Field(min_length=3, max_length=120)
    overview: str = Field(min_length=20, max_length=600)
    days: list[AiDayDraft] = Field(min_length=1, max_length=60)


@dataclass(frozen=True)
class _DaySkeleton:
    day: int
    city: str
    accommodation: str
    allowed_activities: tuple[str, ...]


class _SlidingWindowLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def consume(self, limits: list[tuple[str, int]], window_seconds: int) -> int:
        """Record a request if all keys are below their limits; return retry delay or 0."""
        now = time.monotonic()
        cutoff = now - window_seconds
        retry_after = 0
        with self._lock:
            for key, _limit in limits:
                events = self._events.get(key)
                if events is None:
                    continue
                while events and events[0] <= cutoff:
                    events.popleft()
                if not events:
                    self._events.pop(key, None)
            for key, limit in limits:
                events = self._events.get(key)
                if events is not None and len(events) >= limit:
                    wait = math.ceil(window_seconds - (now - events[0]))
                    retry_after = max(retry_after, int(max(1, wait)))
            if retry_after:
                return retry_after
            for key, _limit in limits:
                self._events.setdefault(key, deque()).append(now)
            if len(self._events) > 4096:
                stale_cutoff = now - max(window_seconds, 3600)
                stale = [
                    key
                    for key, events in self._events.items()
                    if not events or events[-1] <= stale_cutoff
                ]
                for key in stale:
                    self._events.pop(key, None)
        return 0

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


class _DailyQuota:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, str], int] = {}

    def consume(self, user_id: str, quota: int) -> bool:
        today = datetime.now(timezone.utc).date().isoformat()
        key = (user_id, today)
        with self._lock:
            if len(self._counts) > 1000:
                self._counts = {
                    item_key: count
                    for item_key, count in self._counts.items()
                    if item_key[1] == today
                }
            count = self._counts.get(key, 0)
            if count >= quota:
                return False
            self._counts[key] = count + 1
            return True

    def clear(self) -> None:
        with self._lock:
            self._counts.clear()


class _TTLCache:
    def __init__(self, max_entries: int) -> None:
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._items: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= now:
                self._items.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        now = time.monotonic()
        with self._lock:
            if key not in self._items and len(self._items) >= self._max_entries:
                expires_at, oldest_key = min(
                    ((item[0], item_key) for item_key, item in self._items.items()),
                    default=(0.0, None),
                )
                if oldest_key is not None:
                    self._items.pop(oldest_key, None)
            # Expired entries are dropped on access and compete for eviction.
            self._items[key] = (now + ttl_seconds, value)
            if len(self._items) > self._max_entries:
                for item_key in list(self._items):
                    if self._items[item_key][0] <= now:
                        self._items.pop(item_key, None)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


_limiter = _SlidingWindowLimiter()
_quota = _DailyQuota()
_guide_cache = _TTLCache(MAX_CACHE_ENTRIES)
_note_cache = _TTLCache(MAX_NOTE_CACHE_ENTRIES)


def reset_ai_state() -> None:
    """Clear in-memory limits and caches (used by tests and graceful restarts)."""
    _limiter.clear()
    _quota.clear()
    _guide_cache.clear()
    _note_cache.clear()


def _enforce_rate_limits(user_id: str, client_ip: str | None, settings: AISettings) -> None:
    limits = [(f"user:{user_id}", settings.rate_limit_requests)]
    if client_ip:
        limits.append((f"ip:{client_ip}", settings.ip_rate_limit_requests))
    retry_after = _limiter.consume(limits, settings.rate_limit_window_seconds)
    if retry_after:
        raise AIRateLimitedError(retry_after)


def _plain_db_text(value: str | None, limit: int = 1200) -> str:
    if not value:
        return ""
    text = CONTROL_RE.sub(" ", str(value))
    text = HTML_TAG_RE.sub(" ", text)
    text = text.replace("<", " ").replace(">", " ")
    text = " ".join(text.split())
    return text[:limit].strip()


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}...".strip()


def _safe_http_url(value: str | None) -> str | None:
    if not value:
        return None
    candidate = value.strip()
    if len(candidate) > 2000:
        return None
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return candidate


def _sources_for_stops(
    option: TripOptionOut, contexts_by_city: dict[str, LocationContext]
) -> list[AiSourceOut]:
    sources: list[AiSourceOut] = []
    seen: set[tuple[str, str]] = set()
    for stop in option.itinerary:
        context = contexts_by_city.get(stop.city.casefold())
        url = _safe_http_url(context.source_url) if context else None
        if not url:
            continue
        marker = (stop.city.casefold(), url)
        if marker in seen:
            continue
        seen.add(marker)
        state = _plain_db_text(context.state, 80) if context else ""
        city = stop.city
        label = f"{city}, {state} destination notes" if state else f"{city} destination notes"
        sources.append(AiSourceOut(city=city, label=_shorten(label, 120), url=url))
    return sources


def _build_day_skeleton(option: TripOptionOut) -> list[_DaySkeleton]:
    skeleton: list[_DaySkeleton] = []
    for stop in option.itinerary:
        allowed = tuple(activity.name for activity in stop.activities)
        for _ in range(stop.days):
            skeleton.append(
                _DaySkeleton(
                    day=len(skeleton) + 1,
                    city=stop.city,
                    accommodation=stop.accommodation.name,
                    allowed_activities=allowed,
                )
            )
    return skeleton


def _fallback_guide(
    request: TripRequest,
    option: TripOptionOut,
    contexts_by_city: dict[str, LocationContext],
    *,
    notice: str | None,
) -> AiItineraryResponse:
    total_days = sum(stop.days for stop in option.itinerary)
    stop_names = [stop.city for stop in option.itinerary]
    overview_parts = [
        f"{total_days}-day route from {request.source} through {', '.join(stop_names)}."
    ]
    for stop in option.itinerary:
        context = contexts_by_city.get(stop.city.casefold())
        description = _plain_db_text(context.description if context else None)
        if description:
            overview_parts.append(f"{stop.city}: {_shorten(description, 110)}")
    overview = _shorten(" ".join(overview_parts), 600)
    if len(overview) < 20:
        overview = (
            f"{total_days}-day route from {request.source} through {', '.join(stop_names)}. "
            "Use each day to explore the planned stops at an easy pace."
        )

    days: list[AiDayOut] = []
    day_number = 0
    for stop in option.itinerary:
        allowed = tuple(activity.name for activity in stop.activities)
        context = contexts_by_city.get(stop.city.casefold())
        description = _plain_db_text(context.description if context else None)
        for day_in_stop in range(stop.days):
            day_number += 1
            selected = [allowed[day_in_stop % len(allowed)]] if allowed else []
            if selected:
                title = f"{stop.city}: {selected[0]}"
                if len(title) > 100:
                    title = title[:100].rstrip()
            else:
                title = _shorten(f"Explore {stop.city} at an easy pace", 100)
            if description:
                summary = _shorten(description, 430)
                if len(summary) < 20:
                    summary = (
                        f"Spend day {day_in_stop + 1} of {stop.days} in {stop.city}, "
                        "exploring at an easy pace and enjoying the planned stay."
                    )
            else:
                summary = (
                    f"Spend day {day_in_stop + 1} of {stop.days} in {stop.city}, "
                    "exploring at an easy pace and enjoying the planned stay."
                )
            days.append(
                AiDayOut(
                    day=day_number,
                    city=stop.city,
                    title=title,
                    summary=summary,
                    activities=selected,
                    tip="Keep this day flexible and check local opening hours before heading out.",
                    accommodation=stop.accommodation.name,
                )
            )

    return AiItineraryResponse(
        option_id=option.id,
        option_label=option.label,
        source_city=request.source,
        headline=_shorten(f"{total_days}-day route from {request.source}", 120),
        overview=overview,
        days=days,
        sources=_sources_for_stops(option, contexts_by_city),
        generated_by="planner_fallback",
        cached=False,
        notice=notice,
        pricing_note=PRICING_NOTE,
    )


def _parse_json_text(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("expected_json_object")
    return data


def _location_note_response_schema() -> dict[str, Any]:
    """Minimal schema for Gemini; detailed bounds are enforced by Pydantic after."""
    return {
        "type": "object",
        "properties": {"note": {"type": "string"}},
        "required": ["note"],
        "additionalProperties": False,
    }


def _itinerary_response_schema() -> dict[str, Any]:
    """Minimal response schema avoiding provider-side constraint limits."""
    return {
        "type": "object",
        "properties": {
            "headline": {"type": "string"},
            "overview": {"type": "string"},
            "days": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "day": {"type": "integer"},
                        "city": {"type": "string"},
                        "title": {"type": "string"},
                        "summary": {"type": "string"},
                        "activities": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "tip": {"type": "string"},
                    },
                    "required": [
                        "day",
                        "city",
                        "title",
                        "summary",
                        "activities",
                    ],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["headline", "overview", "days"],
        "additionalProperties": False,
    }


def _is_transient_gemini_error(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError):
        return False
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in {500, 502, 503, 504}:
        return True
    return type(exc).__name__ in {"ServerError", "ServiceUnavailable"}


def _generate_json(
    settings: AISettings,
    *,
    prompt: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    http_options = genai_types.HttpOptions(
        timeout=int(settings.gemini_timeout_seconds * 1000)
    )
    config = genai_types.GenerateContentConfig(
        response_mime_type="application/json",
        response_json_schema=schema,
        temperature=0.35,
    )
    response = None
    for attempt in range(2):
        try:
            client = genai.Client(api_key=settings.gemini_api_key, http_options=http_options)
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=config,
            )
            break
        except Exception as exc:
            if attempt == 0 and _is_transient_gemini_error(exc):
                time.sleep(0.4)
                continue
            raise
    if response is None:
        raise RuntimeError("empty_gemini_response")
    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("empty_gemini_response")
    return _parse_json_text(text)


def _hash_key(payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def _normalize_ai_text(text: str) -> str:
    return " ".join(text.split())


def _validate_ai_text(text: str) -> str:
    normalized = _normalize_ai_text(text)
    if CONTROL_RE.search(text):
        raise InvalidAiOutput("control_characters")
    if "<" in normalized or ">" in normalized or HTML_TAG_RE.search(normalized):
        raise InvalidAiOutput("markup")
    if PRICE_RE.search(normalized):
        raise InvalidAiOutput("price")
    if URL_RE.search(normalized) or MARKDOWN_LINK_RE.search(normalized):
        raise InvalidAiOutput("link")
    return normalized


def _validate_no_unexpected_cities(
    texts: Iterable[str],
    known_cities: Iterable[str],
    allowed_cities: set[str],
) -> None:
    allowed = {city.casefold() for city in allowed_cities if city.strip()}
    patterns = []
    for city in known_cities:
        cleaned = city.strip()
        if not cleaned or cleaned.casefold() in allowed:
            continue
        patterns.append(
            re.compile(rf"(?<![A-Za-z]){re.escape(cleaned)}(?![A-Za-z])", re.IGNORECASE)
        )
    if not patterns:
        return
    for text in texts:
        for pattern in patterns:
            if pattern.search(text):
                raise InvalidAiOutput("unexpected_destination")


def _context_map(contexts: list[LocationContext]) -> dict[str, LocationContext]:
    return {context.name.casefold(): context for context in contexts}


def _validate_guide_draft(
    data: dict[str, Any],
    *,
    request: TripRequest,
    option: TripOptionOut,
    skeleton: list[_DaySkeleton],
    known_cities: Iterable[str],
) -> tuple[str, str, list[AiDayOut]]:
    draft = AiItineraryDraft.model_validate(data)
    if len(draft.days) != len(skeleton):
        raise InvalidAiOutput("day_count")
    if not skeleton:
        raise InvalidAiOutput("empty_plan")

    headline = _validate_ai_text(draft.headline)
    overview = _validate_ai_text(draft.overview)
    texts = [headline, overview]
    for day in draft.days:
        texts.append(day.title)
        texts.append(day.summary)
        if day.tip.strip():
            texts.append(day.tip)
    allowed_cities = {request.source, *(stop.city for stop in option.itinerary)}
    _validate_no_unexpected_cities(texts, known_cities, allowed_cities)

    normalized_days: list[AiDayOut] = []
    for expected, day in zip(skeleton, draft.days):
        if day.day != expected.day:
            raise InvalidAiOutput("day_number")
        if day.city.casefold() != expected.city.casefold():
            raise InvalidAiOutput("city_mismatch")
        title = _validate_ai_text(day.title)
        summary = _validate_ai_text(day.summary)
        tip = _validate_ai_text(day.tip) if day.tip.strip() else None
        allowed_lookup = {
            name.casefold(): name for name in expected.allowed_activities
        }
        selected: list[str] = []
        for raw_name in day.activities:
            canonical = allowed_lookup.get(raw_name.strip().casefold())
            if canonical is None:
                raise InvalidAiOutput("activity_mismatch")
            if canonical not in selected:
                selected.append(canonical)
        if expected.allowed_activities and not selected:
            raise InvalidAiOutput("missing_activity")
        normalized_days.append(
            AiDayOut(
                day=expected.day,
                city=expected.city,
                title=title,
                summary=summary,
                activities=selected,
                tip=tip or None,
                accommodation=expected.accommodation,
            )
        )
    return headline, overview, normalized_days


def _guide_prompt(
    request: TripRequest,
    option: TripOptionOut,
    contexts_by_city: dict[str, LocationContext],
    skeleton: list[_DaySkeleton],
) -> str:
    stops = []
    for stop in option.itinerary:
        context = contexts_by_city.get(stop.city.casefold())
        stored_description = _plain_db_text(context.description if context else None)
        stops.append(
            {
                "city": stop.city,
                "days": stop.days,
                "planned_accommodation": stop.accommodation.name,
                "planned_activities": [activity.name for activity in stop.activities],
                "stored_description": stored_description or "No stored description.",
                "state": _plain_db_text(context.state if context else None, 80),
            }
        )
    facts = {
        "trip": {
            "start_city": request.source,
            "total_days": len(skeleton),
            "travel_style": request.preference,
            "return_to_source": request.return_to_source,
            "option_label": option.label,
        },
        "stops": stops,
        "days": [
            {
                "day": day.day,
                "city": day.city,
                "allowed_activities": list(day.allowed_activities),
            }
            for day in skeleton
        ],
    }
    instructions = (
        "You are a careful trip editor writing a grounded day-by-day guide for a planned India trip. "
        "Return only a JSON object matching the provided schema. Use only the facts supplied below. "
        "Do not add destinations that are not in the days list, and do not mention other places. "
        "Do not invent or mention prices, fees, currencies, opening hours, schedules, transport times, "
        "safety claims, links or sources. Do not use HTML, markdown, backticks or angle brackets. "
        "For every day, copy day and city exactly; choose 1-3 activities from that day's allowed_activities "
        "(use [] only when the list is empty). Write a short title, a 2-3 sentence summary and an optional "
        "practical tip as plain text. Keep the headline and overview concise. "
        "FACTS:\n"
        + json.dumps(facts, ensure_ascii=False, separators=(",", ":"))
    )
    return instructions


def generate_location_note(
    details: LocationDetails,
    *,
    user_id: str,
    client_ip: str | None,
    settings: AISettings | None = None,
) -> tuple[str | None, str | None]:
    """Return (note, notice). Rate limits raise AIRateLimitedError."""
    current = settings or get_ai_settings()
    _enforce_rate_limits(user_id, client_ip, current)
    if not current.gemini_api_key:
        return None, "AI notes are not enabled on this server. The stored description is shown instead."
    description = _plain_db_text(details.description)
    if not description:
        return None, "A stored description is needed before an AI note can be written."

    cache_key = _hash_key(
        {
            "kind": "location_note",
            "model": current.gemini_model,
            "name": details.name,
            "state": _plain_db_text(details.state, 80),
            "description": description,
        }
    )
    cached = _note_cache.get(cache_key)
    if isinstance(cached, str):
        return cached, None

    if not _quota.consume(user_id, current.daily_quota):
        return None, "Daily AI limit reached. The stored description above has you covered."

    prompt = (
        "Write a concise two-sentence travel note for a destination panel. "
        "Use only these facts and do not add prices, fees, timings, schedules, links or safety claims. "
        f"Destination: {details.name}. State or region: {_plain_db_text(details.state, 80) or 'India'}. "
        "Return only JSON matching the provided schema with a single plain-text note field.\n"
        f"Stored description: {description}"
    )
    try:
        data = _generate_json(
            current,
            prompt=prompt,
            schema=_location_note_response_schema(),
        )
        draft = LocationNoteDraft.model_validate(data)
        note = _validate_ai_text(draft.note)
    except InvalidAiOutput as exc:
        logger.warning("Gemini location note rejected for %s (%s)", details.name, exc)
        return None, "An AI note is unavailable right now. The stored description above has you covered."
    except ValidationError:
        logger.warning("Gemini location note rejected for %s (schema)", details.name)
        return None, "An AI note is unavailable right now. The stored description above has you covered."
    except Exception as exc:
        logger.warning(
            "Gemini location note failed for %s (%s)", details.name, type(exc).__name__
        )
        return None, "An AI note is unavailable right now. The stored description above has you covered."

    _note_cache.set(cache_key, note, current.cache_ttl_seconds)
    return note, None


def generate_itinerary_guide(
    *,
    request: TripRequest,
    option: TripOptionOut,
    contexts: list[LocationContext],
    known_cities: Iterable[str],
    user_id: str,
    client_ip: str | None,
    settings: AISettings | None = None,
) -> AiItineraryResponse:
    """Build a structured guide grounded in the validated option and stored notes."""
    current = settings or get_ai_settings()
    _enforce_rate_limits(user_id, client_ip, current)
    contexts_by_city = _context_map(contexts)
    skeleton = _build_day_skeleton(option)

    cache_key = _hash_key(
        {
            "kind": "itinerary_guide",
            "model": current.gemini_model,
            "request": request.model_dump(mode="json"),
            "option": option.model_dump(mode="json"),
            "contexts": [
                {
                    "name": context.name,
                    "state": _plain_db_text(context.state, 80),
                    "description": _plain_db_text(context.description),
                    "source_url": _safe_http_url(context.source_url) or "",
                }
                for context in sorted(contexts, key=lambda item: item.name.casefold())
            ],
        }
    )
    cached = _guide_cache.get(cache_key)
    if isinstance(cached, AiItineraryResponse):
        return cached.model_copy(update={"cached": True})

    if not current.gemini_api_key:
        return _fallback_guide(
            request,
            option,
            contexts_by_city,
            notice=(
                "AI generation is not enabled on this server. This planner summary uses "
                "your validated route and stored destination notes."
            ),
        )
    if not skeleton:
        return _fallback_guide(
            request,
            option,
            contexts_by_city,
            notice="This route has no allocated days yet; showing a planner summary.",
        )
    if not _quota.consume(user_id, current.daily_quota):
        return _fallback_guide(
            request,
            option,
            contexts_by_city,
            notice=(
                "Daily AI limit reached. This planner summary uses your validated route "
                "and stored destination notes."
            ),
        )

    try:
        data = _generate_json(
            current,
            prompt=_guide_prompt(request, option, contexts_by_city, skeleton),
            schema=_itinerary_response_schema(),
        )
        headline, overview, days = _validate_guide_draft(
            data,
            request=request,
            option=option,
            skeleton=skeleton,
            known_cities=known_cities,
        )
        guide = AiItineraryResponse(
            option_id=option.id,
            option_label=option.label,
            source_city=request.source,
            headline=headline,
            overview=overview,
            days=days,
            sources=_sources_for_stops(option, contexts_by_city),
            generated_by="gemini",
            cached=False,
            notice=None,
            pricing_note=PRICING_NOTE,
        )
    except InvalidAiOutput as exc:
        logger.warning("Gemini itinerary guide rejected for option %s (%s)", option.id, exc)
        return _fallback_guide(
            request,
            option,
            contexts_by_city,
            notice=(
                "AI guidance was unavailable for this request. This planner summary uses "
                "your validated route and stored destination notes."
            ),
        )
    except ValidationError:
        logger.warning("Gemini itinerary guide rejected for option %s (schema)", option.id)
        return _fallback_guide(
            request,
            option,
            contexts_by_city,
            notice=(
                "AI guidance was unavailable for this request. This planner summary uses "
                "your validated route and stored destination notes."
            ),
        )
    except Exception as exc:
        logger.warning(
            "Gemini itinerary guide failed for option %s (%s)", option.id, type(exc).__name__
        )
        return _fallback_guide(
            request,
            option,
            contexts_by_city,
            notice=(
                "AI guidance was unavailable for this request. This planner summary uses "
                "your validated route and stored destination notes."
            ),
        )

    _guide_cache.set(cache_key, guide, current.cache_ttl_seconds)
    return guide
