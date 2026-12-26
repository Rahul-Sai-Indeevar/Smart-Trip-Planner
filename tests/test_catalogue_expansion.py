from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import seed_data
from scripts.ingest_catalogue import (
    ALLOWED_REGIONS,
    COVERAGE_LEVELS,
    normalize_row,
    run_ingestion,
)

EXPANSION_PATH = (
    Path(__file__).resolve().parent.parent
    / "supabase"
    / "seed"
    / "catalogue_expansion"
    / "locations.jsonl"
)


def load_expansion_rows() -> list[dict]:
    rows = []
    with EXPANSION_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def test_expansion_covers_major_cities_without_duplicating_base_seed():
    rows = load_expansion_rows()
    names = [row["name"] for row in rows]
    slugs = [row["slug"] for row in rows]

    assert len(rows) >= 50
    assert len(set(names)) == len(names)
    assert len(set(slugs)) == len(slugs)
    assert not (set(names) & {location["name"] for location in seed_data.LOCATIONS})
    assert not (set(slugs) & {location["slug"] for location in seed_data.LOCATIONS})
    assert {
        "Amritsar",
        "Kolkata",
        "Pune",
        "Ahmedabad",
        "Varanasi",
        "Lucknow",
        "Udaipur",
        "Jodhpur",
        "Shillong",
        "Gangtok",
        "Visakhapatnam",
        "Tirupati",
        "Puri",
        "Konark",
        "Udupi",
        "Madikeri",
    } <= set(names)
    assert {row["region"] for row in rows} == set(ALLOWED_REGIONS) - {"Islands"}


def test_expansion_rows_are_honest_licensed_standard_profiles():
    rows = load_expansion_rows()
    seen_urls = set()
    for raw in rows:
        normalized = normalize_row("locations", raw)
        assert normalized["coverage_level"] == "standard"
        assert normalized["coverage_level"] in COVERAGE_LEVELS
        assert normalized["country"] == "India"
        assert normalized["state"]
        assert normalized["region"] in ALLOWED_REGIONS
        assert normalized["themes"]
        assert len(normalized["description"]) >= 120
        assert normalized["currency"] == "INR"
        assert 6 <= normalized["lat"] <= 38
        assert 68 <= normalized["lon"] <= 98
        assert normalized["source_url"].startswith(
            "https://en.wikipedia.org/wiki/"
        )
        assert normalized["source_url"] not in seen_urls
        seen_urls.add(normalized["source_url"])
        assert normalized["license_name"] == "CC BY-SA 4.0"
        assert (
            normalized["license_url"]
            == "https://creativecommons.org/licenses/by-sa/4.0/"
        )
        assert normalized["last_verified_at"] == date(2026, 12, 26)
        assert normalized["best_season"] is None
        assert normalized["ideal_days"] is None
        assert normalized["budget_tier"] is None
        assert normalized["avg_food_cost_per_day"] is None
        assert normalized["nearest_hub_slug"] is None


def test_expansion_file_passes_chunked_ingestion_validation():
    report = run_ingestion(EXPANSION_PATH, kind="locations", apply=False)

    assert report["ok"] is True
    assert report["dry_run"] is True
    assert report["database_checked"] is False
    assert report["totals"] == {
        "rows": 58,
        "valid_rows": 58,
        "invalid_rows": 0,
        "insert_candidates": 58,
        "update_candidates": 0,
    }
    assert report["files"][0]["kind"] == "locations"
    assert report["files"][0]["rows"] == 58
    assert report["files"][0]["invalid_rows"] == 0
    assert report["errors"] == []
    assert report["applied"] is None
