"""Chunked, validated JSONL/CSV catalogue ingestion for Smart Trip Planner (Phase 7C).

The importer streams one entity kind per JSONL/NDJSON/CSV file (or a directory
of standard ``<kind>.jsonl``/``<kind>.csv`` files) and idempotently upserts
compact catalogue metadata into hosted Supabase PostgreSQL.

Safety rules enforced before any database write:

* bounded row size (32 KiB) and bounded chunk size (default 500, max 1000);
* strict per-kind field schemas with unknown-field rejection;
* mandatory public ``source_url``, ``license_name``, ``license_url`` and ISO
  ``last_verified_at`` on every row;
* stable natural keys (slug, location slug + name, route tuple, pattern key);
* reference checks against the existing database plus rows in the same import;
* deep stay/activity/excursion rows only for ``full`` coverage destinations;
* indicative service patterns must carry an explicit "indicative" note;
* no network fetching/scraping and no image blobs or timetable dumps.

Dry-run is the default. Pass ``--apply`` to write in validated chunks; rerunning
the same files is safe because every write is an ``ON CONFLICT ... DO UPDATE``.
"""

from __future__ import annotations

import argparse
import csv
import ipaddress
import json
import math
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, time as clock_time
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from config import ConfigError, get_settings

DEFAULT_CHUNK_SIZE = 500
MAX_CHUNK_SIZE = 1000
MAX_ROW_BYTES = 32 * 1024
MAX_REPORT_ERRORS = 100
MAX_FIELD_LENGTH = 1200

KINDS = (
    "locations",
    "hotels",
    "activities",
    "routes",
    "service_patterns",
    "nearby_excursions",
)
KIND_ORDER = KINDS
SUPPORTED_SUFFIXES = (".jsonl", ".ndjson", ".csv")
ALLOWED_REGIONS = (
    "North India",
    "West India",
    "South India",
    "East India",
    "Central India",
    "Northeast India",
    "Islands",
)
COVERAGE_LEVELS = ("full", "standard", "basic")
BUDGET_TIERS = ("budget", "midrange", "premium")
MODES = ("FLIGHT", "TRAIN", "FERRY", "BUS", "ROAD")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
SERVICE_DAYS = ("daily", *WEEKDAYS)
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TOKEN_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CLOCK_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
INT_RE = re.compile(r"^-?\d+$")
NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")

# Fields older bodies must not smuggle into the catalogue through this tool.
HIGHLIGHT_FIELDS = frozenset({"name", "category", "description", "source_url"})

FORBIDDEN_FIELDS = frozenset(
    {
        "image",
        "image_blob",
        "image_data",
        "image_base64",
        "photo",
        "photo_blob",
        "timetable",
        "timetable_dump",
        "full_timetable",
        "raw_schedule",
        "schedule_dump",
        "html",
        "raw_html",
        "scraped_payload",
    }
)

ALLOWED_FIELDS: dict[str, frozenset[str]] = {
    "locations": frozenset(
        {
            "slug",
            "name",
            "state",
            "country",
            "lat",
            "lon",
            "avg_food_cost_per_day",
            "description",
            "currency",
            "region",
            "themes",
            "coverage_level",
            "best_season",
            "ideal_days",
            "budget_tier",
            "nearest_hub_slug",
            "highlights",
            "source_url",
            "license_name",
            "license_url",
            "last_verified_at",
        }
    ),
    "hotels": frozenset(
        {
            "location_slug",
            "name",
            "type",
            "cost_per_night",
            "area",
            "amenities",
            "booking_note",
            "source_url",
            "license_name",
            "license_url",
            "last_verified_at",
        }
    ),
    "activities": frozenset(
        {
            "location_slug",
            "name",
            "cost",
            "tags",
            "duration_hours",
            "description",
            "category",
            "opening_hours",
            "closed_days",
            "booking_note",
            "source_url",
            "license_name",
            "license_url",
            "last_verified_at",
        }
    ),
    "routes": frozenset(
        {
            "from_slug",
            "to_slug",
            "mode",
            "cost",
            "time_mins",
            "service_notes",
            "source_url",
            "license_name",
            "license_url",
            "last_verified_at",
        }
    ),
    "service_patterns": frozenset(
        {
            "from_slug",
            "to_slug",
            "mode",
            "pattern_key",
            "service_name",
            "frequency_minutes",
            "departures_per_day",
            "first_departure",
            "last_departure",
            "operating_days",
            "notes",
            "source_url",
            "license_name",
            "license_url",
            "last_verified_at",
        }
    ),
    "nearby_excursions": frozenset(
        {
            "hub_slug",
            "slug",
            "name",
            "description",
            "themes",
            "distance_km",
            "travel_time_mins",
            "ideal_duration_hours",
            "best_season",
            "source_url",
            "license_name",
            "license_url",
            "last_verified_at",
        }
    ),
}


class RowValidationError(ValueError):
    def __init__(self, field_name: str, message: str):
        super().__init__(message)
        self.field = field_name
        self.message = message


class IngestInputError(ValueError):
    pass


class IngestError(RuntimeError):
    pass


@dataclass(frozen=True)
class IngestFile:
    kind: str
    path: Path


@dataclass(frozen=True)
class RawRow:
    line: int
    data: Mapping[str, Any] | None = None
    error: str | None = None


@dataclass
class ExistingState:
    location_coverage: dict[str, str] = field(default_factory=dict)
    location_names: dict[str, str] = field(default_factory=dict)  # slug -> casefold name
    slug_by_name: dict[str, str] = field(default_factory=dict)
    nearest_hubs: dict[str, str] = field(default_factory=dict)
    detail_counts: dict[str, int] = field(default_factory=dict)
    location_ids: dict[str, int] = field(default_factory=dict)
    route_ids: dict[tuple[str, str, str], int] = field(default_factory=dict)
    excursion_slugs: dict[str, str] = field(default_factory=dict)  # slug -> hub slug
    existing_keys: dict[str, set[Any]] = field(
        default_factory=lambda: {kind: set() for kind in KINDS}
    )


@dataclass
class ValidationResult:
    files: list[IngestFile]
    errors: list[dict[str, Any]]
    error_count: int
    file_stats: dict[str, dict[str, int]]
    counts: dict[str, dict[str, int]]
    total_bytes: int
    database_checked: bool

    @property
    def ok(self) -> bool:
        return self.error_count == 0


@dataclass
class ApplyState:
    location_ids: dict[str, int]
    location_slugs_by_id: dict[int, str]
    route_ids: dict[tuple[str, str, str], int]
    nearest_updates: dict[str, str] = field(default_factory=dict)


def _error(field_name: str, message: str) -> None:
    raise RowValidationError(field_name, message)


def _text(
    raw: Mapping[str, Any],
    field_name: str,
    *,
    required: bool = False,
    min_len: int = 1,
    max_len: int = 500,
) -> str | None:
    value = raw.get(field_name)
    if value is None:
        if required:
            _error(field_name, f"{field_name} is required")
        return None
    if not isinstance(value, str):
        _error(field_name, f"{field_name} must be text")
    cleaned = value.strip()
    if not cleaned:
        if required:
            _error(field_name, f"{field_name} is required")
        return None
    if len(cleaned) < min_len or len(cleaned) > max_len:
        _error(
            field_name,
            f"{field_name} must be between {min_len} and {max_len} characters",
        )
    if "\x00" in cleaned:
        _error(field_name, f"{field_name} contains a NUL byte")
    return cleaned


def _int_value(
    raw: Mapping[str, Any],
    field_name: str,
    *,
    required: bool = False,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    value = raw.get(field_name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            _error(field_name, f"{field_name} is required")
        return None
    if isinstance(value, bool):
        _error(field_name, f"{field_name} must be an integer")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and INT_RE.fullmatch(value.strip()):
        number = int(value.strip())
    else:
        _error(field_name, f"{field_name} must be an integer")
    if minimum is not None and number < minimum:
        _error(field_name, f"{field_name} must be at least {minimum}")
    if maximum is not None and number > maximum:
        _error(field_name, f"{field_name} must be at most {maximum}")
    return number


def _number_value(
    raw: Mapping[str, Any],
    field_name: str,
    *,
    required: bool = False,
    minimum: float | None = None,
    maximum: float | None = None,
    exclusive_min: bool = False,
) -> float | None:
    value = raw.get(field_name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            _error(field_name, f"{field_name} is required")
        return None
    if isinstance(value, bool):
        _error(field_name, f"{field_name} must be a number")
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str) and NUMBER_RE.fullmatch(value.strip()):
        number = float(value.strip())
    else:
        _error(field_name, f"{field_name} must be a number")
    if not math.isfinite(number):
        _error(field_name, f"{field_name} must be finite")
    if minimum is not None:
        if exclusive_min and number <= minimum:
            _error(field_name, f"{field_name} must be greater than {minimum}")
        if not exclusive_min and number < minimum:
            _error(field_name, f"{field_name} must be at least {minimum}")
    if maximum is not None and number > maximum:
        _error(field_name, f"{field_name} must be at most {maximum}")
    return number


def _slug_value(raw: Mapping[str, Any], field_name: str, *, required: bool = True) -> str | None:
    value = _text(raw, field_name, required=required, min_len=1, max_len=80)
    if value is None:
        return None
    if not SLUG_RE.fullmatch(value):
        _error(field_name, f"{field_name} must be a lowercase URL-safe slug")
    return value


def _token_list(
    raw: Mapping[str, Any],
    field_name: str,
    *,
    required: bool = False,
    allowed: tuple[str, ...] | None = None,
    max_items: int = 8,
) -> list[str]:
    parsed = _parse_list(raw.get(field_name), field_name, max_items=max_items)
    if required and not parsed:
        _error(field_name, f"{field_name} requires at least one entry")
    seen: set[str] = set()
    result: list[str] = []
    for item in parsed:
        if not isinstance(item, str):
            _error(field_name, f"{field_name} entries must be text")
        value = item.strip()
        if not value:
            _error(field_name, f"{field_name} entries cannot be empty")
        if allowed is not None:
            if value not in allowed:
                _error(field_name, f"{field_name} contains an unsupported value")
        elif len(value) > 30 or not TOKEN_RE.fullmatch(value):
            _error(field_name, f"{field_name} contains an invalid token")
        if value in seen:
            _error(field_name, f"{field_name} must not contain duplicates")
        seen.add(value)
        result.append(value)
    return result


def _text_list(
    raw: Mapping[str, Any],
    field_name: str,
    *,
    required: bool = False,
    max_items: int = 20,
    max_item_length: int = 60,
) -> list[str]:
    parsed = _parse_list(raw.get(field_name), field_name, max_items=max_items)
    if required and not parsed:
        _error(field_name, f"{field_name} requires at least one entry")
    seen: set[str] = set()
    result: list[str] = []
    for item in parsed:
        if not isinstance(item, str):
            _error(field_name, f"{field_name} entries must be text")
        value = item.strip()
        if not value:
            _error(field_name, f"{field_name} entries cannot be empty")
        if len(value) > max_item_length or "\x00" in value:
            _error(field_name, f"{field_name} entry exceeds {max_item_length} chars")
        if value in seen:
            _error(field_name, f"{field_name} must not contain duplicates")
        seen.add(value)
        result.append(value)
    return result


def _parse_list(value: Any, field_name: str, *, max_items: int) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = list(value)
    elif isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return []
        if cleaned.startswith("["):
            try:
                parsed = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                raise RowValidationError(field_name, f"{field_name} has invalid JSON list") from exc
            if not isinstance(parsed, list):
                _error(field_name, f"{field_name} must be a list")
            items = parsed
        else:
            items = [part for part in (piece.strip() for piece in cleaned.split("|")) if part]
    else:
        _error(field_name, f"{field_name} must be a list")
    if len(items) > max_items:
        _error(field_name, f"{field_name} can contain at most {max_items} entries")
    return items


def _highlights_value(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    parsed = _parse_list(raw.get("highlights"), "highlights", max_items=6)
    if raw.get("highlights") in (None, ""):
        return []
    seen_names: set[str] = set()
    result: list[dict[str, Any]] = []
    for index, item in enumerate(parsed, start=1):
        prefix = f"highlights[{index}]"
        if not isinstance(item, Mapping):
            _error("highlights", f"{prefix} must be an object")
        unknown = sorted(key for key in item if key not in HIGHLIGHT_FIELDS)
        if unknown:
            blocked = sorted(str(key) for key in unknown if str(key) in FORBIDDEN_FIELDS)
            if blocked:
                _error(
                    str(blocked[0]),
                    "blobs, timetable dumps and scraped payloads are not accepted in highlights",
                )
            _error(str(unknown[0]), f"unsupported field {unknown[0]!r} for highlights")
        name = _text(item, "name", required=True, min_len=1, max_len=120)
        assert name is not None
        if name.casefold() in seen_names:
            _error("highlights", f"{prefix} duplicates a highlight name")
        seen_names.add(name.casefold())
        category = _text(item, "category", max_len=40)
        if category is not None and not TOKEN_RE.fullmatch(category):
            _error("category", f"{prefix} category must be a lowercase hyphenated token")
        description = _text(item, "description", required=True, min_len=20, max_len=500)
        assert description is not None
        source_url = _public_http_url(
            item.get("source_url"), "source_url", required=True
        )
        assert source_url is not None
        result.append(
            {
                "name": name,
                "category": category,
                "description": description,
                "source_url": source_url,
            }
        )
    return result


def _public_http_url(value: Any, field_name: str, *, required: bool = True) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            _error(field_name, f"{field_name} is required")
        return None
    if not isinstance(value, str):
        _error(field_name, f"{field_name} must be an HTTP(S) URL")
    url = value.strip()
    if len(url) > 500 or any(character.isspace() for character in url):
        _error(field_name, f"{field_name} must be a compact HTTP(S) URL")
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise RowValidationError(field_name, f"{field_name} is not a valid URL") from exc
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        _error(field_name, f"{field_name} must use http(s) with a public host")
    if parsed.username or parsed.password:
        _error(field_name, f"{field_name} must not embed credentials")
    hostname = parsed.hostname.rstrip(".").casefold()
    if not hostname or "." not in hostname:
        _error(field_name, f"{field_name} needs a public hostname")
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        _error(field_name, f"{field_name} must not point at a local host")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        _error(field_name, f"{field_name} must not point at a private or reserved address")
    return url


def _license_fields(raw: Mapping[str, Any]) -> tuple[str, str]:
    license_name = _text(raw, "license_name", required=True, min_len=2, max_len=120)
    assert license_name is not None
    lowered = license_name.casefold()
    if (
        lowered in {"unknown", "none", "n/a", "proprietary", "unlicensed"}
        or "all rights reserved" in lowered
    ):
        _error("license_name", "license_name must identify a public licence")
    license_url = _public_http_url(raw.get("license_url"), "license_url", required=True)
    assert license_url is not None
    return license_name, license_url


def _verified_date(raw: Mapping[str, Any]) -> date:
    value = raw.get("last_verified_at")
    if not isinstance(value, str) or not DATE_RE.fullmatch(value.strip()):
        _error("last_verified_at", "last_verified_at must be an ISO YYYY-MM-DD date")
    try:
        parsed = date.fromisoformat(value.strip())
    except ValueError as exc:
        raise RowValidationError(
            "last_verified_at", "last_verified_at has an invalid calendar date"
        ) from exc
    if parsed > date.today():
        _error("last_verified_at", "last_verified_at cannot be in the future")
    return parsed


def _clock_value(raw: Mapping[str, Any], field_name: str) -> clock_time | None:
    value = _text(raw, field_name, required=False, max_len=5)
    if value is None:
        return None
    if not CLOCK_RE.fullmatch(value):
        _error(field_name, f"{field_name} must use 24-hour HH:MM format")
    return clock_time.fromisoformat(value)


def _mode_value(raw: Mapping[str, Any]) -> str:
    value = _text(raw, "mode", required=True, max_len=12)
    assert value is not None
    mode = value.upper()
    if mode not in MODES:
        _error("mode", "mode must be FLIGHT, TRAIN, FERRY, BUS or ROAD")
    return mode


def _provenance(raw: Mapping[str, Any]) -> dict[str, Any]:
    license_name, license_url = _license_fields(raw)
    return {
        "source_url": _public_http_url(raw.get("source_url"), "source_url", required=True),
        "license_name": license_name,
        "license_url": license_url,
        "last_verified_at": _verified_date(raw),
    }


def _require_keys(raw: Mapping[str, Any], kind: str) -> None:
    if not isinstance(raw, Mapping):
        _error("row", "row must be an object")
    keys = set(raw)
    unknown = sorted(
        key for key in keys if not isinstance(key, str) or key not in ALLOWED_FIELDS[kind]
    )
    if unknown:
        blocked = sorted(str(key) for key in unknown if str(key) in FORBIDDEN_FIELDS)
        if blocked:
            _error(blocked[0], "blobs, timetable dumps and scraped payloads are not accepted")
        _error(str(unknown[0]), f"unsupported field {unknown[0]!r} for {kind}")


def normalize_row(kind: str, raw: Mapping[str, Any]) -> dict[str, Any]:
    """Validate one raw JSONL/CSV row and return a normalized record."""
    if kind not in ALLOWED_FIELDS:
        raise ValueError(f"Unsupported import kind: {kind}")
    _require_keys(raw, kind)

    if kind == "locations":
        coverage_level = _text(raw, "coverage_level", required=True, max_len=12)
        assert coverage_level is not None
        coverage_level = coverage_level.lower()
        if coverage_level not in COVERAGE_LEVELS:
            _error("coverage_level", "coverage_level must be full, standard or basic")
        slug = _slug_value(raw, "slug")
        name = _text(raw, "name", required=True, min_len=1, max_len=120)
        state = _text(raw, "state", required=True, min_len=1, max_len=80)
        country = _text(raw, "country", max_len=80) or "India"
        lat = _number_value(raw, "lat", required=True, minimum=-90, maximum=90)
        lon = _number_value(raw, "lon", required=True, minimum=-180, maximum=180)
        description = _text(raw, "description", required=True, min_len=40, max_len=1200)
        currency = (_text(raw, "currency", max_len=3) or "INR").upper()
        if not CURRENCY_RE.fullmatch(currency):
            _error("currency", "currency must be a three-letter ISO code such as INR")
        region = _text(raw, "region", max_len=80)
        if region is not None and region not in ALLOWED_REGIONS:
            _error("region", "region must be a supported Indian catalogue region")
        themes = _token_list(raw, "themes", required=coverage_level in {"full", "standard"})
        if coverage_level in {"full", "standard"} and region is None:
            _error("region", f"region is required for {coverage_level} coverage")
        best_season = _text(raw, "best_season", max_len=80)
        ideal_days = _int_value(raw, "ideal_days", minimum=1, maximum=60)
        budget_tier = _text(raw, "budget_tier", max_len=16)
        if budget_tier is not None and budget_tier not in BUDGET_TIERS:
            _error("budget_tier", "budget_tier must be budget, midrange or premium")
        if coverage_level == "full" and (
            best_season is None or ideal_days is None or budget_tier is None
        ):
            _error(
                "coverage_level",
                "full coverage needs best_season, ideal_days and budget_tier",
            )
        nearest_hub_slug = _slug_value(raw, "nearest_hub_slug", required=False)
        if nearest_hub_slug is not None and nearest_hub_slug == slug:
            _error("nearest_hub_slug", "nearest_hub_slug cannot reference the location itself")
        return {
            "slug": slug,
            "name": name,
            "state": state,
            "country": country,
            "lat": lat,
            "lon": lon,
            "avg_food_cost_per_day": _int_value(
                raw, "avg_food_cost_per_day", minimum=0, maximum=1_000_000_000
            ),
            "description": description,
            "currency": currency,
            "region": region,
            "themes": themes,
            "highlights": _highlights_value(raw),
            "coverage_level": coverage_level,
            "best_season": best_season,
            "ideal_days": ideal_days,
            "budget_tier": budget_tier,
            "nearest_hub_slug": nearest_hub_slug,
            **(_provenance(raw)),
        }

    if kind == "hotels":
        location_slug = _slug_value(raw, "location_slug")
        name = _text(raw, "name", required=True, min_len=1, max_len=120)
        hotel_type = _text(raw, "type", max_len=60)
        cost_per_night = _int_value(
            raw, "cost_per_night", minimum=0, maximum=1_000_000_000
        )
        area = _text(raw, "area", max_len=100)
        amenities = _text_list(raw, "amenities", max_items=20, max_item_length=60)
        booking_note = _text(raw, "booking_note", max_len=500)
        if area is None and not amenities and booking_note is None:
            _error("area", "hotel needs at least one detail field (area, amenities or booking_note)")
        return {
            "location_slug": location_slug,
            "name": name,
            "type": hotel_type,
            "cost_per_night": cost_per_night,
            "area": area,
            "amenities": amenities,
            "booking_note": booking_note,
            **(_provenance(raw)),
        }

    if kind == "activities":
        location_slug = _slug_value(raw, "location_slug")
        name = _text(raw, "name", required=True, min_len=1, max_len=120)
        cost = _int_value(raw, "cost", minimum=0, maximum=1_000_000_000)
        tags = _text_list(raw, "tags", required=True, max_items=12, max_item_length=40)
        duration_hours = _number_value(
            raw, "duration_hours", minimum=0, maximum=24, exclusive_min=True
        )
        description = _text(raw, "description", min_len=20, max_len=1200)
        category = _text(raw, "category", max_len=40)
        if category is not None and not TOKEN_RE.fullmatch(category):
            _error("category", "category must be a lowercase hyphenated token")
        opening_hours = _text(raw, "opening_hours", max_len=120)
        closed_days = _token_list(raw, "closed_days", allowed=WEEKDAYS, max_items=7)
        booking_note = _text(raw, "booking_note", max_len=500)
        if (
            description is None
            and category is None
            and opening_hours is None
            and not closed_days
            and booking_note is None
        ):
            _error(
                "description",
                "activity needs at least one detail field (description, category, hours, closed days or booking_note)",
            )
        return {
            "location_slug": location_slug,
            "name": name,
            "cost": cost,
            "tags": tags,
            "duration_hours": duration_hours,
            "description": description,
            "category": category,
            "opening_hours": opening_hours,
            "closed_days": closed_days,
            "booking_note": booking_note,
            **(_provenance(raw)),
        }

    if kind == "routes":
        from_slug = _slug_value(raw, "from_slug")
        to_slug = _slug_value(raw, "to_slug")
        if from_slug == to_slug:
            _error("to_slug", "routes cannot start and end at the same location")
        mode = _mode_value(raw)
        cost = _int_value(raw, "cost", required=True, minimum=0, maximum=1_000_000_000)
        time_mins = _int_value(
            raw, "time_mins", required=True, minimum=1, maximum=10080
        )
        service_notes = _text(raw, "service_notes", required=True, min_len=1, max_len=500)
        return {
            "from_slug": from_slug,
            "to_slug": to_slug,
            "mode": mode,
            "cost": cost,
            "time_mins": time_mins,
            "service_notes": service_notes,
            **(_provenance(raw)),
        }

    if kind == "service_patterns":
        from_slug = _slug_value(raw, "from_slug")
        to_slug = _slug_value(raw, "to_slug")
        if from_slug == to_slug:
            _error("to_slug", "service patterns cannot start and end at the same location")
        mode = _mode_value(raw)
        pattern_key = _slug_value(raw, "pattern_key")
        assert pattern_key is not None
        if len(pattern_key) > 60:
            _error("pattern_key", "pattern_key must be at most 60 characters")
        service_name = _text(raw, "service_name", required=True, min_len=1, max_len=120)
        frequency_minutes = _int_value(
            raw, "frequency_minutes", minimum=1, maximum=10080
        )
        departures_per_day = _int_value(
            raw, "departures_per_day", minimum=1, maximum=200
        )
        first_departure = _clock_value(raw, "first_departure")
        last_departure = _clock_value(raw, "last_departure")
        if (first_departure is None) != (last_departure is None):
            _error(
                "last_departure",
                "provide both first_departure and last_departure or neither",
            )
        if (
            frequency_minutes is None
            and departures_per_day is None
            and first_departure is None
            and last_departure is None
        ):
            _error(
                "frequency_minutes",
                "service pattern needs at least one indicative schedule indicator",
            )
        raw_operating_days = raw.get("operating_days")
        operating_days = (
            _token_list(
                raw,
                "operating_days",
                allowed=SERVICE_DAYS,
                max_items=7,
            )
            if raw_operating_days not in (None, "")
            else ["daily"]
        )
        if not operating_days:
            _error("operating_days", "operating_days cannot be empty")
        if "daily" in operating_days and len(operating_days) > 1:
            _error("operating_days", "operating_days cannot combine daily with weekdays")
        notes = _text(raw, "notes", required=True, min_len=20, max_len=500)
        assert notes is not None
        if "indicative" not in notes.casefold():
            _error(
                "notes",
                "indicative service patterns must label the cadence as indicative planning only",
            )
        return {
            "from_slug": from_slug,
            "to_slug": to_slug,
            "mode": mode,
            "pattern_key": pattern_key,
            "service_name": service_name,
            "frequency_minutes": frequency_minutes,
            "departures_per_day": departures_per_day,
            "first_departure": first_departure,
            "last_departure": last_departure,
            "operating_days": operating_days,
            "notes": notes,
            **(_provenance(raw)),
        }

    # nearby_excursions
    hub_slug = _slug_value(raw, "hub_slug")
    slug = _slug_value(raw, "slug")
    name = _text(raw, "name", required=True, min_len=1, max_len=120)
    description = _text(raw, "description", min_len=20, max_len=1200)
    themes = _token_list(raw, "themes", max_items=8)
    distance_km = _number_value(raw, "distance_km", minimum=0, maximum=5000)
    travel_time_mins = _int_value(raw, "travel_time_mins", minimum=1, maximum=10080)
    ideal_duration_hours = _number_value(
        raw,
        "ideal_duration_hours",
        minimum=0,
        maximum=168,
        exclusive_min=True,
    )
    best_season = _text(raw, "best_season", max_len=80)
    if (
        description is None
        and not themes
        and distance_km is None
        and travel_time_mins is None
        and ideal_duration_hours is None
        and best_season is None
    ):
        _error(
            "description",
            "excursion needs at least one detail field (description, themes, distance, travel time, duration or season)",
        )
    return {
        "hub_slug": hub_slug,
        "slug": slug,
        "name": name,
        "description": description,
        "themes": themes,
        "distance_km": distance_km,
        "travel_time_mins": travel_time_mins,
        "ideal_duration_hours": ideal_duration_hours,
        "best_season": best_season,
        **(_provenance(raw)),
    }


def row_key(kind: str, row: Mapping[str, Any]) -> Any:
    if kind == "locations":
        return row["slug"]
    if kind == "hotels":
        return (row["location_slug"], row["name"])
    if kind == "activities":
        return (row["location_slug"], row["name"])
    if kind == "routes":
        return (row["from_slug"], row["to_slug"], row["mode"])
    if kind == "service_patterns":
        return (
            row["from_slug"],
            row["to_slug"],
            row["mode"],
            row["pattern_key"],
        )
    return (row["hub_slug"], row["slug"])


def key_label(kind: str, key: Any) -> str:
    if isinstance(key, tuple):
        return "/".join(str(part) for part in key)
    return str(key)


def _iter_jsonl(path: Path, kind: str) -> Iterable[RawRow]:
    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate key {key!r}")
            result[key] = value
        return result

    with path.open("r", encoding="utf-8-sig") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            if len(line.encode("utf-8")) > MAX_ROW_BYTES:
                yield RawRow(
                    line_no,
                    error=f"row exceeds the {MAX_ROW_BYTES // 1024} KiB row limit",
                )
                continue
            try:
                raw = json.loads(line, object_pairs_hook=no_duplicates)
            except (json.JSONDecodeError, ValueError) as exc:
                yield RawRow(line_no, error=f"invalid JSON row: {type(exc).__name__}")
                continue
            if not isinstance(raw, dict):
                yield RawRow(line_no, error="row must be a JSON object")
                continue
            yield RawRow(line_no, data=raw)


def _iter_csv(path: Path, kind: str) -> Iterable[RawRow]:
    csv.field_size_limit(MAX_ROW_BYTES)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header: list[str] | None = None
        for cells in reader:
            if not cells or all(not cell.strip() for cell in cells):
                continue
            if header is None:
                header = [cell.strip() for cell in cells]
                if any(not name for name in header):
                    raise IngestInputError("CSV header contains an empty column name")
                if len(set(header)) != len(header):
                    raise IngestInputError("CSV header contains duplicate column names")
                unknown = sorted(
                    name for name in header if name not in ALLOWED_FIELDS[kind]
                )
                if unknown:
                    if any(name in FORBIDDEN_FIELDS for name in unknown):
                        raise IngestInputError(
                            "CSV header includes blobs, timetable dumps or scraped payloads"
                        )
                    raise IngestInputError(
                        f"CSV header has unsupported column(s) for {kind}: {', '.join(unknown)}"
                    )
                continue
            line_no = reader.line_num
            if len(cells) != len(header):
                yield RawRow(
                    line_no,
                    error="CSV row column count does not match the header",
                )
                continue
            row_bytes = sum(len(cell.encode("utf-8")) for cell in cells)
            if row_bytes > MAX_ROW_BYTES:
                yield RawRow(
                    line_no,
                    error=f"row exceeds the {MAX_ROW_BYTES // 1024} KiB row limit",
                )
                continue
            raw = {
                name: (cell if cell.strip() else None)
                for name, cell in zip(header, cells, strict=True)
            }
            yield RawRow(line_no, data=raw)
        if header is None:
            raise IngestInputError("CSV file has no header row")


def iter_raw_rows(file: IngestFile) -> Iterable[RawRow]:
    suffix = file.path.suffix.lower()
    if suffix in {".jsonl", ".ndjson"}:
        yield from _iter_jsonl(file.path, file.kind)
    elif suffix == ".csv":
        yield from _iter_csv(file.path, file.kind)
    else:
        raise IngestInputError(f"unsupported input suffix {suffix}")


def discover_files(input_path: Path, kind: str | None = None) -> list[IngestFile]:
    path = Path(input_path)
    if not path.exists():
        raise IngestInputError("input path does not exist")
    if path.is_file():
        if kind is None or kind not in KINDS:
            raise IngestInputError("--kind is required for a single file")
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise IngestInputError("input file must be .jsonl, .ndjson or .csv")
        return [IngestFile(kind, path)]
    if not path.is_dir():
        raise IngestInputError("input must be a JSONL/CSV file or directory")
    if kind is not None:
        raise IngestInputError("--kind applies only to a single input file")
    files: list[IngestFile] = []
    for current_kind in KIND_ORDER:
        candidates = []
        for candidate in path.iterdir():
            if not candidate.is_file() or candidate.suffix.lower() not in SUPPORTED_SUFFIXES:
                continue
            stem = candidate.stem.casefold()
            if (
                stem == current_kind
                or stem.startswith(f"{current_kind}-")
                or stem.startswith(f"{current_kind}_")
            ):
                candidates.append(candidate)
        for candidate in sorted(candidates, key=lambda item: item.name.casefold()):
            files.append(IngestFile(current_kind, candidate))
    if not files:
        raise IngestInputError("directory contains no recognised catalogue input files")
    return files


def load_existing_state(connection) -> ExistingState:
    """Load only bounded key/coverage metadata needed for reference checks."""
    state = ExistingState()
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            select l.id, l.name, l.slug, l.coverage_level,
                   hub.slug as nearest_hub_slug,
                   (
                       (select count(*) from public.hotels as h where h.location_id = l.id)
                       + (select count(*) from public.activities as a where a.location_id = l.id)
                       + (
                           select count(*)
                           from public.nearby_excursions as e
                           where e.hub_location_id = l.id
                       )
                   )::int as detail_count
            from public.locations as l
            left join public.locations as hub on hub.id = l.nearest_hub_id
            order by l.id
            """
        )
        for row in cursor.fetchall():
            slug = str(row["slug"])
            state.location_coverage[slug] = str(row["coverage_level"] or "full")
            state.location_names[slug] = str(row["name"]).casefold()
            state.slug_by_name[str(row["name"]).casefold()] = slug
            state.location_ids[slug] = int(row["id"])
            state.detail_counts[slug] = int(row["detail_count"] or 0)
            if row.get("nearest_hub_slug"):
                state.nearest_hubs[slug] = str(row["nearest_hub_slug"])
            state.existing_keys["locations"].add(slug)

        cursor.execute(
            """
            select l.slug as location_slug, h.name
            from public.hotels as h
            join public.locations as l on l.id = h.location_id
            """
        )
        for row in cursor.fetchall():
            state.existing_keys["hotels"].add(
                (str(row["location_slug"]), str(row["name"]))
            )

        cursor.execute(
            """
            select l.slug as location_slug, a.name
            from public.activities as a
            join public.locations as l on l.id = a.location_id
            """
        )
        for row in cursor.fetchall():
            state.existing_keys["activities"].add(
                (str(row["location_slug"]), str(row["name"]))
            )

        cursor.execute(
            """
            select origin.slug as from_slug, destination.slug as to_slug, r.mode, r.id
            from public.transport_routes as r
            join public.locations as origin on origin.id = r.from_location_id
            join public.locations as destination on destination.id = r.to_location_id
            where r.provider = ''
            order by r.id
            """
        )
        for row in cursor.fetchall():
            key = (str(row["from_slug"]), str(row["to_slug"]), str(row["mode"]))
            state.existing_keys["routes"].add(key)
            state.route_ids[key] = int(row["id"])

        cursor.execute(
            """
            select origin.slug as from_slug, destination.slug as to_slug,
                   r.mode, sp.pattern_key
            from public.service_patterns as sp
            join public.transport_routes as r on r.id = sp.route_id
            join public.locations as origin on origin.id = r.from_location_id
            join public.locations as destination on destination.id = r.to_location_id
            """
        )
        for row in cursor.fetchall():
            state.existing_keys["service_patterns"].add(
                (
                    str(row["from_slug"]),
                    str(row["to_slug"]),
                    str(row["mode"]),
                    str(row["pattern_key"]),
                )
            )

        cursor.execute(
            """
            select l.slug as hub_slug, e.slug
            from public.nearby_excursions as e
            join public.locations as l on l.id = e.hub_location_id
            """
        )
        for row in cursor.fetchall():
            hub_slug = str(row["hub_slug"])
            excursion_slug = str(row["slug"])
            state.existing_keys["nearby_excursions"].add((hub_slug, excursion_slug))
            state.excursion_slugs[excursion_slug] = hub_slug
    return state


def _record_error(
    errors: list[dict[str, Any]],
    *,
    file: IngestFile,
    line: int,
    field_name: str,
    message: str,
) -> int:
    if len(errors) < MAX_REPORT_ERRORS:
        errors.append(
            {
                "file": str(file.path),
                "kind": file.kind,
                "line": line,
                "field": field_name,
                "message": message,
            }
        )
    return 1


def validate_files(
    files: list[IngestFile],
    existing: ExistingState | None = None,
    *,
    database_checked: bool = False,
) -> ValidationResult:
    """Validate complete imports before any database writes."""
    existing = existing or ExistingState()
    location_coverage = dict(existing.location_coverage)
    location_names = dict(existing.location_names)
    slug_by_name = dict(existing.slug_by_name)
    excursion_slugs = dict(existing.excursion_slugs)
    nearest_hubs = dict(existing.nearest_hubs)
    route_keys = set(existing.existing_keys["routes"])
    local_keys: dict[str, set[Any]] = {kind: set() for kind in KINDS}
    counts: dict[str, dict[str, int]] = {
        kind: {
            "rows": 0,
            "valid_rows": 0,
            "invalid_rows": 0,
            "insert_candidates": 0,
            "update_candidates": 0,
        }
        for kind in KINDS
    }
    file_stats: dict[str, dict[str, int]] = {
        str(file.path): {"rows": 0, "valid_rows": 0, "invalid_rows": 0}
        for file in files
    }
    errors: list[dict[str, Any]] = []
    error_count = 0
    total_bytes = 0
    pending_nearest: list[tuple[IngestFile, int, str, str]] = []

    for file in files:
        stats = file_stats[str(file.path)]
        try:
            total_bytes += file.path.stat().st_size
        except OSError:
            error_count += _record_error(
                errors,
                file=file,
                line=0,
                field_name="file",
                message="unable to read input file metadata",
            )
            continue
        try:
            rows = iter_raw_rows(file)
            for parsed in rows:
                line_no = parsed.line
                stats["rows"] += 1
                counts[file.kind]["rows"] += 1
                if parsed.error is not None or parsed.data is None:
                    stats["invalid_rows"] += 1
                    counts[file.kind]["invalid_rows"] += 1
                    error_count += _record_error(
                        errors,
                        file=file,
                        line=line_no,
                        field_name="row",
                        message=parsed.error or "row could not be parsed",
                    )
                    continue
                try:
                    normalized = normalize_row(file.kind, parsed.data)
                except RowValidationError as exc:
                    stats["invalid_rows"] += 1
                    counts[file.kind]["invalid_rows"] += 1
                    error_count += _record_error(
                        errors,
                        file=file,
                        line=line_no,
                        field_name=exc.field,
                        message=exc.message,
                    )
                    continue
                key = row_key(file.kind, normalized)
                row_errors: list[tuple[str, str]] = []
                if key in local_keys[file.kind]:
                    row_errors.append(
                        (
                            "key",
                            "duplicate stable key in import; merge rows before ingesting",
                        )
                    )

                if file.kind == "locations":
                    slug = normalized["slug"]
                    name_key = normalized["name"].casefold()
                    owner = slug_by_name.get(name_key)
                    if owner is not None and owner != slug:
                        row_errors.append(
                            (
                                "name",
                                "location name already belongs to another catalogue slug",
                            )
                        )
                    if (
                        normalized["coverage_level"] != "full"
                        and existing.detail_counts.get(slug, 0) > 0
                    ):
                        row_errors.append(
                            (
                                "coverage_level",
                                "cannot lower a destination with existing deep details; remove details first",
                            )
                        )
                elif file.kind == "routes":
                    for endpoint_field, endpoint_key in (
                        ("from_slug", normalized["from_slug"]),
                        ("to_slug", normalized["to_slug"]),
                    ):
                        if endpoint_key not in location_coverage:
                            row_errors.append(
                                (endpoint_field, "route references an unknown location slug")
                            )
                elif file.kind == "service_patterns":
                    route_key = (
                        normalized["from_slug"],
                        normalized["to_slug"],
                        normalized["mode"],
                    )
                    if route_key not in route_keys:
                        row_errors.append(
                            (
                                "from_slug",
                                "service pattern references a route that is not in the database or earlier routes input",
                            )
                        )
                elif file.kind in {"hotels", "activities"}:
                    location_slug = normalized["location_slug"]
                    if location_slug not in location_coverage:
                        row_errors.append(
                            ("location_slug", "detail row references an unknown location slug")
                        )
                    elif location_coverage[location_slug] != "full":
                        row_errors.append(
                            (
                                "location_slug",
                                "deep details require a full coverage destination",
                            )
                        )
                elif file.kind == "nearby_excursions":
                    hub_slug = normalized["hub_slug"]
                    excursion_slug = normalized["slug"]
                    if hub_slug not in location_coverage:
                        row_errors.append(
                            ("hub_slug", "excursion references an unknown hub slug")
                        )
                    elif location_coverage[hub_slug] != "full":
                        row_errors.append(
                            (
                                "hub_slug",
                                "deep details require a full coverage hub destination",
                            )
                        )
                    if excursion_slug in location_coverage:
                        row_errors.append(
                            ("slug", "excursion slug must not duplicate a location slug")
                        )
                    owner_hub = excursion_slugs.get(excursion_slug)
                    if owner_hub is not None and owner_hub != hub_slug:
                        row_errors.append(
                            (
                                "slug",
                                "excursion slug is already used under another hub",
                            )
                        )

                if row_errors:
                    stats["invalid_rows"] += 1
                    counts[file.kind]["invalid_rows"] += 1
                    for field_name, message in row_errors:
                        error_count += _record_error(
                            errors,
                            file=file,
                            line=line_no,
                            field_name=field_name,
                            message=message,
                        )
                    continue

                local_keys[file.kind].add(key)
                stats["valid_rows"] += 1
                counts[file.kind]["valid_rows"] += 1
                if key in existing.existing_keys[file.kind]:
                    counts[file.kind]["update_candidates"] += 1
                else:
                    counts[file.kind]["insert_candidates"] += 1

                if file.kind == "locations":
                    slug = normalized["slug"]
                    old_name = location_names.get(slug)
                    if old_name is not None and old_name != name_key:
                        if slug_by_name.get(old_name) == slug:
                            del slug_by_name[old_name]
                    location_names[slug] = name_key
                    slug_by_name[name_key] = slug
                    location_coverage[slug] = normalized["coverage_level"]
                    hub_slug = normalized.get("nearest_hub_slug")
                    if hub_slug is not None:
                        pending_nearest.append((file, line_no, slug, hub_slug))
                elif file.kind == "routes":
                    route_keys.add(key)
                elif file.kind == "nearby_excursions":
                    excursion_slugs[normalized["slug"]] = normalized["hub_slug"]

        except (OSError, csv.Error, UnicodeError, IngestInputError) as exc:
            error_count += _record_error(
                errors,
                file=file,
                line=0,
                field_name="file",
                message=(
                    str(exc)
                    if isinstance(exc, IngestInputError)
                    else "unable to decode or read input file"
                ),
            )

    for file, line_no, slug, hub_slug in pending_nearest:
        if hub_slug not in location_coverage:
            error_count += _record_error(
                errors,
                file=file,
                line=line_no,
                field_name="nearest_hub_slug",
                message="nearest_hub_slug references an unknown location slug",
            )
        else:
            nearest_hubs[slug] = hub_slug

    for start in sorted(location_coverage):
        trail: set[str] = set()
        current: str | None = start
        while current is not None:
            if current in trail:
                error_count += _record_error(
                    errors,
                    file=files[0],
                    line=0,
                    field_name="nearest_hub_slug",
                    message="nearest hub references form a cycle",
                )
                break
            trail.add(current)
            current = nearest_hubs.get(current)

    return ValidationResult(
        files=files,
        errors=errors,
        error_count=error_count,
        file_stats=file_stats,
        counts=counts,
        total_bytes=total_bytes,
        database_checked=database_checked,
    )


def _batch_upsert(
    cursor,
    *,
    table: str,
    columns: tuple[str, ...],
    rows: list[tuple[Any, ...]],
    conflict_columns: tuple[str, ...],
    update_columns: tuple[str, ...],
    returning_sql: str,
) -> list[Mapping[str, Any]]:
    if not rows:
        return []
    placeholders = ", ".join(
        "(" + ", ".join(["%s"] * len(columns)) + ")" for _ in rows
    )
    assignments = ", ".join(
        f"{column} = excluded.{column}" for column in update_columns
    )
    sql = (
        f"insert into public.{table} ({', '.join(columns)}) "
        f"values {placeholders} "
        f"on conflict ({', '.join(conflict_columns)}) do update set "
        f"{assignments}, updated_at = now() "
        f"returning {returning_sql}"
    )
    params = [value for row in rows for value in row]
    cursor.execute(sql, params)
    return list(cursor.fetchall())


def _safe_database_error(exc: BaseException) -> str:
    sqlstate = getattr(exc, "sqlstate", None)
    constraint = ""
    diag = getattr(exc, "diag", None)
    if diag is not None:
        sqlstate = sqlstate or getattr(diag, "sqlstate", None)
        constraint = getattr(diag, "constraint_name", None) or ""
    detail = f"database rejected chunk (SQLSTATE {sqlstate or 'unknown'}"
    if constraint:
        detail += f", constraint {constraint}"
    return detail + "). No row values or connection details were logged."


def _apply_chunk(
    connection,
    *,
    kind: str,
    rows: list[dict[str, Any]],
    state: ApplyState,
) -> tuple[int, int]:
    inserted = 0
    updated = 0
    with connection.transaction():
        with connection.cursor(row_factory=dict_row) as cursor:
            if kind == "locations":
                columns = (
                    "name",
                    "slug",
                    "state",
                    "country",
                    "lat",
                    "lon",
                    "avg_food_cost_per_day",
                    "description",
                    "currency",
                    "source_url",
                    "price_checked_at",
                    "region",
                    "themes",
                    "highlights",
                    "coverage_level",
                    "best_season",
                    "ideal_days",
                    "budget_tier",
                    "last_verified_at",
                    "license_name",
                    "license_url",
                )
                values = [
                    (
                        row["name"],
                        row["slug"],
                        row["state"],
                        row["country"],
                        row["lat"],
                        row["lon"],
                        row["avg_food_cost_per_day"],
                        row["description"],
                        row["currency"],
                        row["source_url"],
                        row["last_verified_at"],
                        row["region"],
                        row["themes"],
                        Jsonb(row["highlights"]),
                        row["coverage_level"],
                        row["best_season"],
                        row["ideal_days"],
                        row["budget_tier"],
                        row["last_verified_at"],
                        row["license_name"],
                        row["license_url"],
                    )
                    for row in rows
                ]
                results = _batch_upsert(
                    cursor,
                    table="locations",
                    columns=columns,
                    rows=values,
                    conflict_columns=("slug",),
                    update_columns=columns[0:1] + columns[2:],
                    returning_sql="id, slug, (xmax = 0) as inserted",
                )
                for row in rows:
                    hub_slug = row.get("nearest_hub_slug")
                    if hub_slug:
                        state.nearest_updates[row["slug"]] = hub_slug
            elif kind == "routes":
                columns = (
                    "from_location_id",
                    "to_location_id",
                    "mode",
                    "provider",
                    "cost",
                    "currency",
                    "time_mins",
                    "price_checked_at",
                    "service_notes",
                    "source_url",
                    "last_verified_at",
                    "license_name",
                    "license_url",
                )
                values = []
                for row in rows:
                    try:
                        from_id = state.location_ids[row["from_slug"]]
                        to_id = state.location_ids[row["to_slug"]]
                    except KeyError as exc:
                        raise IngestError("route references an unresolved location") from exc
                    values.append(
                        (
                            from_id,
                            to_id,
                            row["mode"],
                            "",
                            row["cost"],
                            "INR",
                            row["time_mins"],
                            row["last_verified_at"],
                            row["service_notes"],
                            row["source_url"],
                            row["last_verified_at"],
                            row["license_name"],
                            row["license_url"],
                        )
                    )
                results = _batch_upsert(
                    cursor,
                    table="transport_routes",
                    columns=columns,
                    rows=values,
                    conflict_columns=(
                        "from_location_id",
                        "to_location_id",
                        "mode",
                        "provider",
                    ),
                    update_columns=columns[4:],
                    returning_sql=(
                        "id, from_location_id, to_location_id, mode, "
                        "(xmax = 0) as inserted"
                    ),
                )
                for result in results:
                    from_slug = state.location_slugs_by_id[int(result["from_location_id"])]
                    to_slug = state.location_slugs_by_id[int(result["to_location_id"])]
                    state.route_ids[(from_slug, to_slug, str(result["mode"]))] = int(
                        result["id"]
                    )
            elif kind == "hotels":
                columns = (
                    "location_id",
                    "name",
                    "type",
                    "cost_per_night",
                    "currency",
                    "price_checked_at",
                    "area",
                    "amenities",
                    "booking_note",
                    "source_url",
                    "last_verified_at",
                    "license_name",
                    "license_url",
                )
                values = []
                for row in rows:
                    try:
                        location_id = state.location_ids[row["location_slug"]]
                    except KeyError as exc:
                        raise IngestError("hotel references an unresolved location") from exc
                    values.append(
                        (
                            location_id,
                            row["name"],
                            row["type"],
                            row["cost_per_night"],
                            "INR",
                            row["last_verified_at"],
                            row["area"],
                            row["amenities"],
                            row["booking_note"],
                            row["source_url"],
                            row["last_verified_at"],
                            row["license_name"],
                            row["license_url"],
                        )
                    )
                results = _batch_upsert(
                    cursor,
                    table="hotels",
                    columns=columns,
                    rows=values,
                    conflict_columns=("location_id", "name"),
                    update_columns=columns[2:],
                    returning_sql="id, (xmax = 0) as inserted",
                )
            elif kind == "activities":
                columns = (
                    "location_id",
                    "name",
                    "cost",
                    "tags",
                    "duration_hours",
                    "currency",
                    "price_checked_at",
                    "description",
                    "category",
                    "opening_hours",
                    "closed_days",
                    "booking_note",
                    "source_url",
                    "last_verified_at",
                    "license_name",
                    "license_url",
                )
                values = []
                for row in rows:
                    try:
                        location_id = state.location_ids[row["location_slug"]]
                    except KeyError as exc:
                        raise IngestError("activity references an unresolved location") from exc
                    values.append(
                        (
                            location_id,
                            row["name"],
                            row["cost"],
                            row["tags"],
                            row["duration_hours"],
                            "INR",
                            row["last_verified_at"],
                            row["description"],
                            row["category"],
                            row["opening_hours"],
                            row["closed_days"],
                            row["booking_note"],
                            row["source_url"],
                            row["last_verified_at"],
                            row["license_name"],
                            row["license_url"],
                        )
                    )
                results = _batch_upsert(
                    cursor,
                    table="activities",
                    columns=columns,
                    rows=values,
                    conflict_columns=("location_id", "name"),
                    update_columns=columns[2:],
                    returning_sql="id, (xmax = 0) as inserted",
                )
            elif kind == "service_patterns":
                columns = (
                    "route_id",
                    "pattern_key",
                    "service_name",
                    "frequency_minutes",
                    "departures_per_day",
                    "first_departure",
                    "last_departure",
                    "operating_days",
                    "notes",
                    "source_url",
                    "last_verified_at",
                    "license_name",
                    "license_url",
                )
                values = []
                for row in rows:
                    route_key = (row["from_slug"], row["to_slug"], row["mode"])
                    try:
                        route_id = state.route_ids[route_key]
                    except KeyError as exc:
                        raise IngestError(
                            "service pattern references an unresolved route"
                        ) from exc
                    values.append(
                        (
                            route_id,
                            row["pattern_key"],
                            row["service_name"],
                            row["frequency_minutes"],
                            row["departures_per_day"],
                            row["first_departure"],
                            row["last_departure"],
                            row["operating_days"],
                            row["notes"],
                            row["source_url"],
                            row["last_verified_at"],
                            row["license_name"],
                            row["license_url"],
                        )
                    )
                results = _batch_upsert(
                    cursor,
                    table="service_patterns",
                    columns=columns,
                    rows=values,
                    conflict_columns=("route_id", "pattern_key"),
                    update_columns=columns[2:],
                    returning_sql="id, (xmax = 0) as inserted",
                )
            elif kind == "nearby_excursions":
                columns = (
                    "hub_location_id",
                    "slug",
                    "name",
                    "description",
                    "themes",
                    "distance_km",
                    "travel_time_mins",
                    "ideal_duration_hours",
                    "best_season",
                    "source_url",
                    "last_verified_at",
                    "license_name",
                    "license_url",
                )
                values = []
                for row in rows:
                    try:
                        hub_id = state.location_ids[row["hub_slug"]]
                    except KeyError as exc:
                        raise IngestError("excursion references an unresolved hub") from exc
                    values.append(
                        (
                            hub_id,
                            row["slug"],
                            row["name"],
                            row["description"],
                            row["themes"],
                            row["distance_km"],
                            row["travel_time_mins"],
                            row["ideal_duration_hours"],
                            row["best_season"],
                            row["source_url"],
                            row["last_verified_at"],
                            row["license_name"],
                            row["license_url"],
                        )
                    )
                results = _batch_upsert(
                    cursor,
                    table="nearby_excursions",
                    columns=columns,
                    rows=values,
                    conflict_columns=("hub_location_id", "slug"),
                    update_columns=columns[2:],
                    returning_sql="id, (xmax = 0) as inserted",
                )
            else:  # pragma: no cover - guarded by normalize/discover
                raise IngestError("unsupported import kind")

            for result in results:
                if result["inserted"]:
                    inserted += 1
                else:
                    updated += 1
            if kind == "locations":
                for result in results:
                    location_id = int(result["id"])
                    state.location_ids[str(result["slug"])] = location_id
                    state.location_slugs_by_id[location_id] = str(result["slug"])
    return inserted, updated


def apply_validated(
    connection,
    validation: ValidationResult,
    existing: ExistingState,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> dict[str, Any]:
    """Write validated files in chunked idempotent upserts."""
    if not validation.ok:
        raise IngestError("cannot apply an import with validation errors")
    if not 1 <= chunk_size <= MAX_CHUNK_SIZE:
        raise IngestError(f"chunk_size must be between 1 and {MAX_CHUNK_SIZE}")
    state = ApplyState(
        location_ids=dict(existing.location_ids),
        location_slugs_by_id={value: key for key, value in existing.location_ids.items()},
        route_ids=dict(existing.route_ids),
    )
    totals: Counter[str] = Counter()
    per_kind: dict[str, dict[str, int]] = {
        kind: {"rows": 0, "inserted": 0, "updated": 0} for kind in KINDS
    }
    chunks = 0
    for file in validation.files:
        chunk: list[dict[str, Any]] = []

        def flush() -> None:
            nonlocal chunk, chunks
            if not chunk:
                return
            inserted, updated = _apply_chunk(
                connection, kind=file.kind, rows=chunk, state=state
            )
            chunks += 1
            totals["rows"] += len(chunk)
            totals["inserted"] += inserted
            totals["updated"] += updated
            per_kind[file.kind]["rows"] += len(chunk)
            per_kind[file.kind]["inserted"] += inserted
            per_kind[file.kind]["updated"] += updated
            chunk = []

        for parsed in iter_raw_rows(file):
            if parsed.error is not None or parsed.data is None:
                raise IngestError("input changed between validation and apply")
            try:
                normalized = normalize_row(file.kind, parsed.data)
            except RowValidationError as exc:
                raise IngestError("input changed between validation and apply") from exc
            chunk.append(normalized)
            if len(chunk) >= chunk_size:
                flush()
        flush()

    nearest_linked = 0
    if state.nearest_updates:
        slugs = list(state.nearest_updates)
        hub_slugs = [state.nearest_updates[slug] for slug in slugs]
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    update public.locations as l
                    set nearest_hub_id = hub.id, updated_at = now()
                    from unnest(%s::text[], %s::text[]) as v(slug, hub_slug)
                    join public.locations as hub on hub.slug = v.hub_slug
                    where l.slug = v.slug
                      and l.nearest_hub_id is distinct from hub.id
                    """,
                    (slugs, hub_slugs),
                )
                nearest_linked = max(cursor.rowcount, 0)

    return {
        "chunks": chunks,
        "rows": totals["rows"],
        "inserted": totals["inserted"],
        "updated": totals["updated"],
        "nearest_hubs_linked": nearest_linked,
        "per_kind": per_kind,
    }


def run_ingestion(
    input_path: str | Path,
    *,
    kind: str | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    apply: bool = False,
    connection=None,
    database_url: str | None = None,
) -> dict[str, Any]:
    """Validate (and optionally apply) a catalogue import; returns a safe report."""
    started = time.perf_counter()
    if not 1 <= chunk_size <= MAX_CHUNK_SIZE:
        raise IngestInputError(
            f"chunk_size must be between 1 and {MAX_CHUNK_SIZE}"
        )
    files = discover_files(Path(input_path), kind)
    own_connection = False
    if connection is None and database_url:
        try:
            connection = psycopg.connect(
                database_url,
                connect_timeout=15,
                prepare_threshold=None,
                row_factory=dict_row,
                autocommit=True,
            )
        except psycopg.Error as exc:
            raise IngestError(_safe_database_error(exc)) from None
        own_connection = True
    if apply and connection is None:
        raise IngestError("--apply requires DATABASE_URL or --database-url")

    try:
        if connection is not None:
            try:
                existing = load_existing_state(connection)
            except psycopg.Error as exc:
                raise IngestError(_safe_database_error(exc)) from None
        else:
            existing = None
        validation = validate_files(
            files,
            existing,
            database_checked=existing is not None,
        )
        report: dict[str, Any] = {
            "ok": validation.ok,
            "dry_run": not apply,
            "database_checked": validation.database_checked,
            "chunk_size": chunk_size,
            "files": [
                {
                    "kind": ingest_file.kind,
                    "path": str(ingest_file.path),
                    "rows": validation.file_stats[str(ingest_file.path)]["rows"],
                    "valid_rows": validation.file_stats[str(ingest_file.path)][
                        "valid_rows"
                    ],
                    "invalid_rows": validation.file_stats[str(ingest_file.path)][
                        "invalid_rows"
                    ],
                }
                for ingest_file in files
            ],
            "total_bytes": validation.total_bytes,
            "counts": validation.counts,
            "totals": {
                "rows": sum(item["rows"] for item in validation.counts.values()),
                "valid_rows": sum(
                    item["valid_rows"] for item in validation.counts.values()
                ),
                "invalid_rows": sum(
                    item["invalid_rows"] for item in validation.counts.values()
                ),
                "insert_candidates": sum(
                    item["insert_candidates"] for item in validation.counts.values()
                ),
                "update_candidates": sum(
                    item["update_candidates"] for item in validation.counts.values()
                ),
            },
            "errors": validation.errors,
            "error_count": validation.error_count,
            "errors_truncated": validation.error_count > len(validation.errors),
            "applied": None,
        }
        if apply:
            if not validation.ok:
                report["applied"] = {
                    "chunks": 0,
                    "rows": 0,
                    "inserted": 0,
                    "updated": 0,
                    "nearest_hubs_linked": 0,
                }
            else:
                try:
                    report["applied"] = apply_validated(
                        connection,
                        validation,
                        existing or ExistingState(),
                        chunk_size=chunk_size,
                    )
                except psycopg.Error as exc:
                    report["ok"] = False
                    report["applied"] = None
                    report["errors"].append(
                        {
                            "file": "",
                            "kind": "",
                            "line": 0,
                            "field": "database",
                            "message": (
                                _safe_database_error(exc)
                                + " Apply stopped; previously applied chunks remain "
                                "and a rerun is idempotent."
                            ),
                        }
                    )
                    report["error_count"] += 1
        report["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return report
    finally:
        if own_connection and connection is not None:
            connection.close()


def _database_url(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    env_value = os.getenv("DATABASE_URL", "").strip()
    if env_value:
        return env_value
    try:
        return get_settings().database_url
    except ConfigError:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Validate a bounded JSONL/CSV catalogue import. Dry-run by default; "
            "pass --apply to idempotently upsert into hosted Supabase PostgreSQL."
        )
    )
    parser.add_argument("--input", required=True, type=Path, help="file or directory")
    parser.add_argument("--kind", choices=KINDS, help="required for a single file")
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"rows per database chunk (1-{MAX_CHUNK_SIZE}, default {DEFAULT_CHUNK_SIZE})",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write validated chunks (default is dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="explicitly request validation only (default)",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="dry-run without connecting to PostgreSQL (references must be in the import)",
    )
    parser.add_argument(
        "--database-url",
        help="override DATABASE_URL for this invocation (never printed)",
    )
    parser.add_argument("--report", type=Path, help="optional path for the JSON report")
    args = parser.parse_args(argv)

    if args.apply and args.dry_run:
        parser.error("--apply and --dry-run are mutually exclusive")
    if args.apply and args.offline:
        parser.error("--offline is only valid for dry-run validation")
    if not 1 <= args.chunk_size <= MAX_CHUNK_SIZE:
        parser.error(f"--chunk-size must be between 1 and {MAX_CHUNK_SIZE}")

    database_url = None if args.offline else _database_url(args.database_url)
    try:
        report = run_ingestion(
            args.input,
            kind=args.kind,
            chunk_size=args.chunk_size,
            apply=args.apply,
            database_url=database_url,
        )
    except IngestError as exc:
        report = {
            "ok": False,
            "dry_run": not args.apply,
            "errors": [
                {
                    "file": str(args.input),
                    "kind": args.kind or "",
                    "line": 0,
                    "field": "input",
                    "message": str(exc),
                }
            ],
            "error_count": 1,
        }
    except IngestInputError as exc:
        report = {
            "ok": False,
            "dry_run": not args.apply,
            "errors": [
                {
                    "file": str(args.input),
                    "kind": args.kind or "",
                    "line": 0,
                    "field": "input",
                    "message": str(exc),
                }
            ],
            "error_count": 1,
        }
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(report, ensure_ascii=False, default=str))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
