from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import scripts.ingest_catalogue as ingest
from scripts.ingest_catalogue import ExistingState, run_ingestion

ROOT = Path(__file__).resolve().parent.parent
PILOT_DIR = ROOT / "supabase" / "seed" / "catalogue_pilot"
REPORT_PATH = ROOT / "reports" / "catalogue_pilot_review.md"
EXPANSION_PATH = ROOT / "supabase" / "seed" / "catalogue_expansion" / "locations.jsonl"

PILOT_SLUGS = {"amritsar", "varanasi", "udaipur", "jodhpur", "rishikesh"}
HUB_SLUGS = {"delhi", "jaipur", "orchha"}
EXPECTED_HUBS = {
    "amritsar": "delhi",
    "varanasi": "orchha",
    "udaipur": "jaipur",
    "jodhpur": "jaipur",
    "rishikesh": "delhi",
}
EXPECTED_FILES = {
    "locations": 5,
    "hotels": 10,
    "activities": 20,
    "routes": 22,
    "nearby_excursions": 10,
}
EXPECTED_ROUTE_MODES = {
    ("amritsar", "delhi"): {"FLIGHT", "TRAIN", "ROAD"},
    ("varanasi", "orchha"): {"TRAIN", "ROAD"},
    ("udaipur", "jaipur"): {"ROAD", "TRAIN"},
    ("jodhpur", "jaipur"): {"ROAD", "TRAIN"},
    ("rishikesh", "delhi"): {"ROAD", "TRAIN"},
}


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_pilot_rows() -> dict[str, list[dict]]:
    return {
        kind: load_jsonl(PILOT_DIR / f"{kind}.jsonl") for kind in EXPECTED_FILES
    }


def test_pilot_bundle_has_expected_counts_and_provenance():
    rows = load_pilot_rows()
    assert {kind: len(items) for kind, items in rows.items()} == EXPECTED_FILES

    locations = {row["slug"]: row for row in rows["locations"]}
    assert set(locations) == PILOT_SLUGS
    for slug, row in locations.items():
        normalized = ingest.normalize_row("locations", row)
        assert normalized["coverage_level"] == "full"
        assert normalized["best_season"]
        assert normalized["ideal_days"] >= 1
        assert normalized["budget_tier"] in {"budget", "midrange", "premium"}
        assert normalized["avg_food_cost_per_day"] > 0
        assert normalized["nearest_hub_slug"] == EXPECTED_HUBS[slug]
        assert len(normalized["highlights"]) == 3

    for slug in PILOT_SLUGS:
        assert sum(row["location_slug"] == slug for row in rows["hotels"]) == 2
        assert sum(row["location_slug"] == slug for row in rows["activities"]) == 4
        assert sum(row["hub_slug"] == slug for row in rows["nearby_excursions"]) == 2

    for kind, items in rows.items():
        for raw in items:
            row = ingest.normalize_row(kind, raw)
            assert row["source_url"].startswith("https://en.wikipedia.org/wiki/")
            assert row["license_name"] == "CC BY-SA 4.0"
            assert row["license_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"
            assert row["last_verified_at"] == date(2026, 12, 27)
            assert len(json.dumps(raw, ensure_ascii=False).encode("utf-8")) <= 32 * 1024


def test_pilot_preserves_expansion_highlights_with_rishikesh_access_caveat():
    expansion = {row["slug"]: row for row in load_jsonl(EXPANSION_PATH)}
    pilot = {row["slug"]: row for row in load_jsonl(PILOT_DIR / "locations.jsonl")}

    for slug in PILOT_SLUGS:
        assert pilot[slug]["name"] == expansion[slug]["name"]
        assert pilot[slug]["description"] == expansion[slug]["description"]
        assert pilot[slug]["themes"] == expansion[slug]["themes"]
        assert [item["name"] for item in pilot[slug]["highlights"]] == [
            item["name"] for item in expansion[slug]["highlights"]
        ]
        assert [item["source_url"] for item in pilot[slug]["highlights"]] == [
            item["source_url"] for item in expansion[slug]["highlights"]
        ]
        if slug != "rishikesh":
            assert pilot[slug]["highlights"] == expansion[slug]["highlights"]

    rishikesh_highlights = {
        item["name"]: item["description"] for item in pilot["rishikesh"]["highlights"]
    }
    assert "check local access restrictions" in rishikesh_highlights["Lakshman Jhula"]
    assert "check local access" in rishikesh_highlights["Ram Jhula"]


def test_pilot_routes_link_each_city_to_an_existing_full_hub():
    routes = load_jsonl(PILOT_DIR / "routes.jsonl")
    actual = {(row["from_slug"], row["to_slug"], row["mode"]) for row in routes}
    assert len(routes) == len(actual) == 22

    for (city, hub), modes in EXPECTED_ROUTE_MODES.items():
        for mode in modes:
            assert (city, hub, mode) in actual
            assert (hub, city, mode) in actual

    for row in routes:
        endpoints = {row["from_slug"], row["to_slug"]}
        assert len(endpoints & PILOT_SLUGS) == 1
        assert len(endpoints & HUB_SLUGS) == 1
        assert "indicative" in row["service_notes"].casefold()


def test_pilot_validation_promotes_only_the_five_cities(monkeypatch):
    rows = load_pilot_rows()
    expansion = {row["slug"]: row for row in load_jsonl(EXPANSION_PATH)}
    hub_names = {"delhi": "Delhi", "jaipur": "Jaipur", "orchha": "Orchha"}

    state = ExistingState()
    for hub, name in hub_names.items():
        state.location_coverage[hub] = "full"
        state.location_names[hub] = name.casefold()
        state.slug_by_name[name.casefold()] = hub
    for row in rows["locations"]:
        slug = row["slug"]
        assert expansion[slug]["coverage_level"] == "standard"
        state.location_coverage[slug] = "standard"
        state.location_names[slug] = row["name"].casefold()
        state.slug_by_name[row["name"].casefold()] = slug
    state.existing_keys["locations"] = set(PILOT_SLUGS)

    monkeypatch.setattr(ingest, "load_existing_state", lambda connection: state)
    report = run_ingestion(PILOT_DIR, apply=False, connection=object())

    assert report["ok"] is True
    assert report["dry_run"] is True
    assert report["database_checked"] is True
    assert report["applied"] is None
    assert report["errors"] == []
    assert report["error_count"] == 0
    assert report["totals"] == {
        "rows": 67,
        "valid_rows": 67,
        "invalid_rows": 0,
        "insert_candidates": 62,
        "update_candidates": 5,
    }
    assert report["counts"]["locations"]["update_candidates"] == 5
    assert report["counts"]["hotels"]["insert_candidates"] == 10
    assert report["counts"]["activities"]["insert_candidates"] == 20
    assert report["counts"]["routes"]["insert_candidates"] == 22
    assert report["counts"]["nearby_excursions"]["insert_candidates"] == 10
    assert report["counts"]["service_patterns"]["rows"] == 0
    assert sum(item["rows"] for item in report["files"]) == 67


def test_pilot_review_report_is_explicitly_draft_only():
    report = REPORT_PATH.read_text(encoding="utf-8")
    assert "Draft only" in report
    assert "not applied" in report.casefold()
    assert "67" in report
    for slug in PILOT_SLUGS:
        assert f"`{slug}`" in report
