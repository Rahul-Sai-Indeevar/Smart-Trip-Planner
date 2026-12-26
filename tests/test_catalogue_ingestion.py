"""Unit tests for the chunked validated catalogue ingestion tool (Phase 7C/7D)."""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from scripts.ingest_catalogue import (
    MAX_ROW_BYTES,
    ExistingState,
    IngestError,
    IngestInputError,
    RowValidationError,
    discover_files,
    normalize_row,
    run_ingestion,
    validate_files,
)

VERIFIED = date.today().isoformat()
LICENSE_NAME = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"


def _location(
    *,
    slug: str = "test-jaipur",
    name: str = "Test Jaipur",
    coverage: str = "full",
    **overrides,
):
    row = {
        "slug": slug,
        "name": name,
        "state": "Rajasthan",
        "lat": 26.9124,
        "lon": 75.7873,
        "avg_food_cost_per_day": 900,
        "description": (
            "A synthetic heritage destination used only to test the validated "
            "catalogue ingestion pipeline and coverage-tier contract."
        ),
        "region": "North India",
        "themes": ["heritage", "food"],
        "coverage_level": coverage,
        "best_season": "October–March",
        "ideal_days": 3,
        "budget_tier": "midrange",
        "source_url": "https://example.test/destinations/test-jaipur",
        "license_name": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "last_verified_at": VERIFIED,
    }
    if coverage != "full":
        row["best_season"] = None
        row["ideal_days"] = None
        row["budget_tier"] = None
    row.update(overrides)
    return row


def _route(**overrides):
    row = {
        "from_slug": "test-jaipur",
        "to_slug": "test-standard",
        "mode": "TRAIN",
        "cost": 600,
        "time_mins": 240,
        "service_notes": "Indicative planning estimate reviewed for this test route.",
        "source_url": "https://example.test/routes/test-jaipur-standard",
        "license_name": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "last_verified_at": VERIFIED,
    }
    row.update(overrides)
    return row


def _hotel(**overrides):
    row = {
        "location_slug": "test-jaipur",
        "name": "Test Heritage Stay",
        "type": "Heritage haveli",
        "cost_per_night": 2800,
        "area": "Old City",
        "amenities": ["Wi-Fi", "Breakfast"],
        "booking_note": "Indicative demo category; confirm current rates before booking.",
        "source_url": "https://example.test/hotels/test-heritage-stay",
        "license_name": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "last_verified_at": VERIFIED,
    }
    row.update(overrides)
    return row


def _activity(**overrides):
    row = {
        "location_slug": "test-jaipur",
        "name": "Test Fort Walk",
        "cost": 300,
        "tags": ["heritage", "walking"],
        "duration_hours": 2.5,
        "description": "A guided synthetic fort walk used for ingestion validation tests.",
        "category": "heritage",
        "opening_hours": "09:00–17:00 (indicative)",
        "closed_days": ["mon"],
        "booking_note": "Indicative demo activity; confirm locally.",
        "source_url": "https://example.test/activities/test-fort-walk",
        "license_name": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "last_verified_at": VERIFIED,
    }
    row.update(overrides)
    return row


def _pattern(**overrides):
    row = {
        "from_slug": "test-jaipur",
        "to_slug": "test-standard",
        "mode": "TRAIN",
        "pattern_key": "test-daily-express",
        "service_name": "Test Express",
        "frequency_minutes": 60,
        "operating_days": ["mon", "tue", "wed", "thu", "fri"],
        "first_departure": "07:30",
        "last_departure": "19:30",
        "notes": (
            "Indicative planning window only; not a live timetable or operator claim."
        ),
        "source_url": "https://example.test/patterns/test-daily-express",
        "license_name": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "last_verified_at": VERIFIED,
    }
    row.update(overrides)
    return row


def _excursion(**overrides):
    row = {
        "hub_slug": "test-jaipur",
        "slug": "test-amber-fort",
        "name": "Test Amber Fort",
        "description": "A synthetic nearby excursion used to test validated ingestion feeds.",
        "themes": ["heritage", "scenery"],
        "distance_km": 11.0,
        "travel_time_mins": 30,
        "ideal_duration_hours": 3.0,
        "best_season": "October–March",
        "source_url": "https://example.test/excursions/test-amber-fort",
        "license_name": LICENSE_NAME,
        "license_url": LICENSE_URL,
        "last_verified_at": VERIFIED,
    }
    row.update(overrides)
    return row


def _highlight(**overrides):
    row = {
        "name": "Test Fort",
        "category": "heritage",
        "description": "A preserved synthetic fort used only for ingestion validation tests.",
        "source_url": "https://example.test/highlights/test-fort",
    }
    row.update(overrides)
    return row


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _fields(kind: str) -> list[str]:
    from scripts.ingest_catalogue import ALLOWED_FIELDS

    return sorted(ALLOWED_FIELDS[kind])


def _full_bundle(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    _write_jsonl(
        directory / "locations.jsonl",
        [
            _location(),
            _location(
                slug="test-standard",
                name="Test Standard City",
                coverage="standard",
                state="Rajasthan",
                lat=24.5854,
                lon=73.7125,
            ),
        ],
    )
    _write_jsonl(directory / "routes.jsonl", [_route()])
    _write_csv(
        directory / "hotels.csv",
        _fields("hotels"),
        [{**_hotel(), "amenities": "Wi-Fi|Breakfast"}],
    )
    _write_jsonl(directory / "activities.jsonl", [_activity()])
    _write_jsonl(directory / "service_patterns.jsonl", [_pattern()])
    _write_csv(
        directory / "nearby_excursions.csv",
        _fields("nearby_excursions"),
        [
            {
                **_excursion(),
                "themes": "heritage|scenery",
            }
        ],
    )


def test_full_bundle_dry_run_counts_rows_and_normalizes_csv_lists(tmp_path):
    _full_bundle(tmp_path)

    report = run_ingestion(tmp_path)

    assert report["ok"] is True
    assert report["dry_run"] is True
    assert report["database_checked"] is False
    assert report["applied"] is None
    assert report["error_count"] == 0
    assert report["errors_truncated"] is False
    assert report["totals"]["rows"] == 7
    assert report["totals"]["valid_rows"] == 7
    assert report["totals"]["insert_candidates"] == 7
    assert report["counts"]["locations"]["insert_candidates"] == 2
    assert report["counts"]["hotels"]["insert_candidates"] == 1
    assert report["counts"]["nearby_excursions"]["insert_candidates"] == 1
    assert report["total_bytes"] > 0
    assert [item["kind"] for item in report["files"]] == [
        "locations",
        "hotels",
        "activities",
        "routes",
        "service_patterns",
        "nearby_excursions",
    ]

    normalized_hotel = normalize_row(
        "hotels", {**_hotel(), "amenities": "Wi-Fi|Breakfast"}
    )
    assert normalized_hotel["amenities"] == ["Wi-Fi", "Breakfast"]
    normalized_excursion = normalize_row(
        "nearby_excursions", {**_excursion(), "themes": "heritage|scenery"}
    )
    assert normalized_excursion["themes"] == ["heritage", "scenery"]
    normalized_pattern = normalize_row(
        "service_patterns",
        {
            **_pattern(),
            "operating_days": "mon|tue|wed",
            "first_departure": "07:30",
            "last_departure": "19:00",
        },
    )
    assert normalized_pattern["operating_days"] == ["mon", "tue", "wed"]
    assert normalized_pattern["last_verified_at"] == date.today()


def test_discover_files_rules_and_chunk_size_bounds(tmp_path):
    single = tmp_path / "rows.jsonl"
    _write_jsonl(single, [_location()])
    with pytest.raises(IngestInputError):
        discover_files(single)
    with pytest.raises(IngestInputError):
        discover_files(tmp_path, "locations")
    assert discover_files(single, "locations")[0].kind == "locations"

    with pytest.raises(IngestInputError):
        discover_files(tmp_path / "missing.jsonl", "locations")
    bad_suffix = tmp_path / "locations.txt"
    bad_suffix.write_text("{}", encoding="utf-8")
    with pytest.raises(IngestInputError):
        discover_files(bad_suffix, "locations")

    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "unrelated.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(IngestInputError):
        discover_files(empty)

    for invalid in (0, 1001):
        with pytest.raises(IngestInputError):
            run_ingestion(tmp_path, chunk_size=invalid)
    with pytest.raises(IngestError):
        run_ingestion(single, kind="locations", apply=True)


@pytest.mark.parametrize(
    ("field_name", "change", "expected_message"),
    [
        ("source_url", {"source_url": None}, "source_url is required"),
        (
            "license_name",
            {"license_name": "All rights reserved"},
            "public licence",
        ),
        (
            "license_url",
            {"license_url": "http://127.0.0.1/license"},
            "private or reserved",
        ),
        (
            "last_verified_at",
            {"last_verified_at": (date.today() + timedelta(days=1)).isoformat()},
            "cannot be in the future",
        ),
        (
            "last_verified_at",
            {"last_verified_at": "2026-02-30"},
            "invalid calendar date",
        ),
        (
            "description",
            {"description": "too short"},
            "between 40 and 1200",
        ),
    ],
)
def test_location_provenance_and_field_validation(
    field_name, change, expected_message
):
    with pytest.raises(Exception) as exc_info:
        normalize_row("locations", _location(**change))

    assert getattr(exc_info.value, "field", None) == field_name
    assert expected_message in str(exc_info.value)


def test_invalid_rows_are_reported_without_leaking_values(tmp_path):
    directory = tmp_path / "bad"
    directory.mkdir()
    missing_source = _location(slug="bad-one", name="Bad One")
    missing_source.pop("source_url")
    _write_jsonl(
        directory / "locations.jsonl",
        [
            missing_source,
            _location(
                slug="bad-two",
                name="Bad Two",
                license_name="All rights reserved",
            ),
            _location(
                slug="bad-three",
                name="Bad Three",
                license_url="http://127.0.0.1/private-license",
            ),
            _location(slug="good-four", name="Good Four"),
        ],
    )
    report = run_ingestion(directory, kind=None)

    assert report["ok"] is False
    assert report["error_count"] == 3
    assert report["totals"]["rows"] == 4
    assert report["totals"]["valid_rows"] == 1
    assert report["totals"]["invalid_rows"] == 3
    assert {error["field"] for error in report["errors"]} == {
        "source_url",
        "license_name",
        "license_url",
    }
    serialized = json.dumps(report)
    assert "127.0.0.1" not in serialized
    assert "All rights reserved" not in serialized


def test_rejects_blobs_unknown_fields_oversize_rows_and_bad_csv(tmp_path):
    blob_file = tmp_path / "activities.jsonl"
    _write_jsonl(blob_file, [{**_activity(), "image_blob": "AAAA"}])
    report = run_ingestion(blob_file, kind="activities")
    assert report["ok"] is False
    assert report["errors"][0]["field"] == "image_blob"
    assert "blobs, timetable dumps" in report["errors"][0]["message"]

    unknown_file = tmp_path / "locations-unknown.jsonl"
    _write_jsonl(unknown_file, [{**_location(), "scraped_payload": "x"}])
    report = run_ingestion(unknown_file, kind="locations")
    assert report["ok"] is False
    assert "blobs, timetable dumps" in report["errors"][0]["message"]

    huge_file = tmp_path / "locations-huge.jsonl"
    huge_file.write_text(
        json.dumps({"slug": "huge", "description": "A" * (MAX_ROW_BYTES + 100)}) + "\n",
        encoding="utf-8",
    )
    report = run_ingestion(huge_file, kind="locations")
    assert report["ok"] is False
    assert report["errors"][0]["field"] == "row"
    assert "row limit" in report["errors"][0]["message"]

    bad_header = tmp_path / "bad-header.csv"
    bad_header.write_text(
        "slug,name,unexpected\nx,Test,value\n", encoding="utf-8"
    )
    report = run_ingestion(bad_header, kind="locations")
    assert report["ok"] is False
    assert report["errors"][0]["field"] == "file"
    assert "unsupported column" in report["errors"][0]["message"]

    mismatched = tmp_path / "mismatched.csv"
    mismatched.write_text(
        "slug,name\nonly-one-column\n", encoding="utf-8"
    )
    report = run_ingestion(mismatched, kind="locations")
    assert report["ok"] is False
    assert "column count" in report["errors"][0]["message"]


def test_non_full_destinations_allow_profiles_but_reject_deep_details(tmp_path):
    directory = tmp_path / "sparse"
    directory.mkdir()
    _write_jsonl(
        directory / "locations.jsonl",
        [
            _location(
                slug="test-standard",
                name="Test Standard City",
                coverage="standard",
                best_season=None,
                ideal_days=None,
                budget_tier=None,
            ),
            _location(
                slug="test-basic",
                name="Test Basic City",
                coverage="basic",
                region=None,
                themes=[],
                best_season=None,
                ideal_days=None,
                budget_tier=None,
            ),
        ],
    )
    _write_csv(
        directory / "hotels.csv",
        _fields("hotels"),
        [
            {
                **_hotel(location_slug="test-standard"),
                "amenities": "Wi-Fi|Breakfast",
            }
        ],
    )
    _write_jsonl(
        directory / "activities.jsonl",
        [_activity(location_slug="test-standard")],
    )
    _write_csv(
        directory / "nearby_excursions.csv",
        _fields("nearby_excursions"),
        [
            {
                **_excursion(hub_slug="test-standard"),
                "themes": "heritage|scenery",
            }
        ],
    )

    report = run_ingestion(directory)

    assert report["ok"] is False
    assert report["counts"]["locations"]["valid_rows"] == 2
    assert report["counts"]["hotels"]["invalid_rows"] == 1
    assert report["counts"]["activities"]["invalid_rows"] == 1
    assert report["counts"]["nearby_excursions"]["invalid_rows"] == 1
    assert {error["field"] for error in report["errors"]} == {
        "location_slug",
        "hub_slug",
    }
    assert all("full coverage" in error["message"] for error in report["errors"])

    # A profiles-only directory with standard/basic rows is valid.
    profiles_only = tmp_path / "profiles"
    profiles_only.mkdir()
    _write_jsonl(
        profiles_only / "locations.jsonl",
        [
            _location(
                slug="test-standard",
                name="Test Standard City",
                coverage="standard",
                best_season=None,
                ideal_days=None,
                budget_tier=None,
            ),
            _location(
                slug="test-basic",
                name="Test Basic City",
                coverage="basic",
                region=None,
                themes=[],
                best_season=None,
                ideal_days=None,
                budget_tier=None,
            ),
        ],
    )
    clean = run_ingestion(profiles_only)
    assert clean["ok"] is True
    assert clean["totals"]["valid_rows"] == 2


def test_full_coverage_requires_deep_profile_fields():
    with pytest.raises(Exception) as missing_season:
        normalize_row("locations", _location(best_season=None))
    assert missing_season.value.field == "coverage_level"
    assert "full coverage needs" in str(missing_season.value)

    standard = normalize_row(
        "locations",
        _location(
            slug="test-standard",
            name="Test Standard City",
            coverage="standard",
            best_season=None,
            ideal_days=None,
            budget_tier=None,
        ),
    )
    assert standard["coverage_level"] == "standard"
    assert standard["region"] == "North India"


def test_location_highlights_accept_json_lists_and_reject_unsafe_or_oversized_items():
    highlight = _highlight()
    normalized = normalize_row("locations", _location(highlights=[highlight]))
    assert normalized["highlights"] == [
        {
            "name": "Test Fort",
            "category": "heritage",
            "description": "A preserved synthetic fort used only for ingestion validation tests.",
            "source_url": "https://example.test/highlights/test-fort",
        }
    ]
    csv_value = normalize_row(
        "locations",
        {**_location(), "highlights": json.dumps([highlight])},
    )
    assert csv_value["highlights"] == normalized["highlights"]
    assert normalize_row("locations", _location())["highlights"] == []

    cases = [
        (
            {"highlights": [_highlight(name=f"Place {index}") for index in range(7)]},
            "highlights",
            "at most 6 entries",
        ),
        (
            {"highlights": [_highlight(source_url=None)]},
            "source_url",
            "source_url is required",
        ),
        (
            {"highlights": [_highlight(source_url="http://127.0.0.1/private")]},
            "source_url",
            "private or reserved",
        ),
        (
            {"highlights": [_highlight(name="Same"), _highlight(name="same")]},
            "highlights",
            "duplicates a highlight name",
        ),
        (
            {"highlights": [{**_highlight(), "image_blob": "AAAA"}]},
            "image_blob",
            "blobs, timetable dumps",
        ),
        (
            {"highlights": [{**_highlight(), "image_url": "https://example.test/a.jpg"}]},
            "image_url",
            "unsupported field",
        ),
        (
            {"highlights": [_highlight(description="too short")]},
            "description",
            "between 20 and 500",
        ),
        (
            {"highlights": [_highlight(category="Heritage")]},
            "category",
            "lowercase hyphenated",
        ),
    ]
    for change, field_name, expected_message in cases:
        with pytest.raises(RowValidationError) as exc_info:
            normalize_row("locations", _location(**change))
        assert exc_info.value.field == field_name
        assert expected_message in str(exc_info.value)


def test_existing_reference_checks_name_collision_downgrade_and_update_counts():
    existing = ExistingState(
        location_coverage={"existing-full": "full", "existing-standard": "standard"},
        location_names={
            "existing-full": "existing full",
            "existing-standard": "existing standard",
        },
        slug_by_name={
            "existing full": "existing-full",
            "existing standard": "existing-standard",
        },
        detail_counts={"existing-full": 3},
    )
    existing.existing_keys["locations"].update({"existing-full", "existing-standard"})
    directory = _tmp_files(
        {
            "locations.jsonl": [
                _location(
                    slug="existing-full",
                    name="Existing Full",
                    coverage="standard",
                    best_season=None,
                    ideal_days=None,
                    budget_tier=None,
                ),
                _location(
                    slug="brand-new",
                    name="Existing Standard",
                    coverage="standard",
                    best_season=None,
                    ideal_days=None,
                    budget_tier=None,
                ),
            ],
            "hotels.csv": None,
        }
    )
    files = discover_files(directory)
    result = validate_files(files, existing, database_checked=True)

    assert result.ok is False
    messages = {(error["field"], error["message"]) for error in result.errors}
    assert any(
        field == "coverage_level" and "lower a destination" in message
        for field, message in messages
    )
    assert any(
        field == "name" and "already belongs to another" in message
        for field, message in messages
    )

    clean_dir = _tmp_files(
        {
            "locations.jsonl": [
                _location(
                    slug="existing-standard",
                    name="Existing Standard",
                    coverage="standard",
                    best_season=None,
                    ideal_days=None,
                    budget_tier=None,
                ),
                _location(slug="fresh-place", name="Fresh Place"),
            ],
            "hotels.csv": None,
        }
    )
    clean = validate_files(discover_files(clean_dir), existing, database_checked=True)
    assert clean.ok is True
    assert clean.counts["locations"]["update_candidates"] == 1
    assert clean.counts["locations"]["insert_candidates"] == 1


def _tmp_files(spec: dict[str, list[dict] | None], name: str = "fixtures") -> Path:
    import tempfile

    directory = Path(tempfile.mkdtemp(prefix=f"stp-ingest-{name}-"))
    for filename, rows in spec.items():
        if rows is None:
            continue
        path = directory / filename
        if path.suffix == ".csv":
            _write_csv(path, _fields(path.stem), rows)
        else:
            _write_jsonl(path, rows)
    return directory


def test_routes_patterns_and_excursion_reference_rules(tmp_path):
    directory = tmp_path / "refs"
    directory.mkdir()
    _write_jsonl(
        directory / "locations.jsonl",
        [
            _location(),
            _location(
                slug="test-standard",
                name="Test Standard City",
                coverage="standard",
                best_season=None,
                ideal_days=None,
                budget_tier=None,
            ),
        ],
    )
    _write_jsonl(
        directory / "routes.jsonl",
        [_route(to_slug="test-standard"), _route(to_slug="missing-place")],
    )
    _write_jsonl(
        directory / "service_patterns.jsonl",
        [
            _pattern(),
            _pattern(
                pattern_key="not-indicative",
                notes="Live train every hour on this route all year round.",
            ),
            _pattern(from_slug="test-jaipur", to_slug="missing-route"),
            _pattern(
                pattern_key="bad-window",
                first_departure="07:00",
                last_departure=None,
            ),
        ],
    )
    _write_csv(
        directory / "nearby_excursions.csv",
        _fields("nearby_excursions"),
        [
            {**_excursion(), "themes": "heritage|scenery"},
            {
                **_excursion(slug="test-jaipur", name="Colliding Slug"),
                "themes": "heritage|scenery",
            },
        ],
    )

    report = run_ingestion(directory)

    assert report["ok"] is False
    assert report["counts"]["routes"]["valid_rows"] == 1
    assert report["counts"]["routes"]["invalid_rows"] == 1
    assert report["counts"]["service_patterns"]["valid_rows"] == 1
    assert report["counts"]["service_patterns"]["invalid_rows"] == 3
    assert report["counts"]["nearby_excursions"]["valid_rows"] == 1
    assert report["counts"]["nearby_excursions"]["invalid_rows"] == 1
    messages = [(error["field"], error["message"]) for error in report["errors"]]
    assert ("to_slug", "route references an unknown location slug") in messages
    assert ("notes", "indicative service patterns must label") in messages or any(
        field == "notes" and "indicative" in message for field, message in messages
    )
    assert any(
        field == "from_slug" and "route that is not" in message
        for field, message in messages
    )
    assert any(
        field == "last_departure" and "both first_departure" in message
        for field, message in messages
    )
    assert any(
        field == "slug" and "must not duplicate a location slug" in message
        for field, message in messages
    )


def test_duplicate_keys_nearest_hub_cycles_and_foreign_excursion_slug():
    existing = ExistingState(
        excursion_slugs={"shared-beach": "other-hub"},
    )
    existing.existing_keys["nearby_excursions"].add(("other-hub", "shared-beach"))
    directory = _tmp_files(
        {
            "locations.jsonl": [
                _location(
                    slug="cycle-a",
                    name="Cycle A",
                    nearest_hub_slug="cycle-b",
                ),
                _location(
                    slug="cycle-b",
                    name="Cycle B",
                    nearest_hub_slug="cycle-a",
                ),
                _location(
                    slug="unknown-hub",
                    name="Unknown Hub",
                    nearest_hub_slug="missing-place",
                ),
            ],
            "hotels.csv": None,
        },
        "cycles",
    )
    files = discover_files(directory)
    cycle_result = validate_files(files, existing, database_checked=True)
    assert cycle_result.ok is False
    messages = [error["message"] for error in cycle_result.errors]
    assert any("unknown location slug" in message for message in messages)
    assert any("form a cycle" in message for message in messages)

    dup_dir = _tmp_files(
        {
            "locations.jsonl": [_location()],
            "hotels.jsonl": [_hotel(), _hotel()],
        },
        "duplicates",
    )
    dup_report = run_ingestion(dup_dir)
    assert dup_report["ok"] is False
    assert dup_report["counts"]["hotels"]["valid_rows"] == 1
    assert dup_report["counts"]["hotels"]["invalid_rows"] == 1
    assert any(
        error["field"] == "key" and "duplicate stable key" in error["message"]
        for error in dup_report["errors"]
    )

    excursion_dir = _tmp_files(
        {
            "locations.jsonl": [
                _location(slug="other-hub", name="Other Hub"),
                _location(),
            ],
            "nearby_excursions.jsonl": [
                _excursion(slug="shared-beach", name="Shared Beach"),
            ],
        },
        "excursion-slug",
    )
    excursion_files = discover_files(excursion_dir)
    excursion_result = validate_files(
        excursion_files, existing, database_checked=True
    )
    assert excursion_result.ok is False
    assert any(
        error["field"] == "slug"
        and "already used under another hub" in error["message"]
        for error in excursion_result.errors
    )


def test_service_pattern_indicator_and_day_rules():
    with pytest.raises(Exception) as no_indicator:
        normalize_row(
            "service_patterns",
            _pattern(
                frequency_minutes=None,
                departures_per_day=None,
                first_departure=None,
                last_departure=None,
            ),
        )
    assert no_indicator.value.field == "frequency_minutes"
    assert "at least one indicative schedule indicator" in str(no_indicator.value)

    with pytest.raises(Exception) as bad_clock:
        normalize_row("service_patterns", _pattern(first_departure="25:00"))
    assert bad_clock.value.field == "first_departure"
    assert "24-hour HH:MM" in str(bad_clock.value)

    with pytest.raises(Exception) as mixed_days:
        normalize_row("service_patterns", _pattern(operating_days=["daily", "mon"]))
    assert mixed_days.value.field == "operating_days"

    default_days = normalize_row(
        "service_patterns", {**_pattern(), "operating_days": None}
    )
    assert default_days["operating_days"] == ["daily"]


def test_apply_chunking_is_configurable_and_dry_run_reports_requested_size(tmp_path):
    _full_bundle(tmp_path)
    report = run_ingestion(tmp_path, chunk_size=2, apply=False)
    assert report["ok"] is True
    assert report["chunk_size"] == 2
    assert report["applied"] is None
