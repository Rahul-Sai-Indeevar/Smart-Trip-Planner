from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import seed_data
import scripts.ingest_catalogue as ingest
from image_pipeline import is_allowed_license, load_expansion_image_selection
from scripts.ingest_catalogue import (
    ALLOWED_REGIONS,
    COVERAGE_LEVELS,
    ExistingState,
    normalize_row,
    run_ingestion,
)

EXPANSION_DIR = (
    Path(__file__).resolve().parent.parent
    / "supabase"
    / "seed"
    / "catalogue_expansion"
)
EXPANSION_PATH = EXPANSION_DIR / "locations.jsonl"
EXPANSION_IMAGES_PATH = EXPANSION_DIR / "location_images.json"
PILOT_FULL_SLUGS = {"amritsar", "varanasi", "udaipur", "jodhpur", "rishikesh"}
PILOT_HUBS = {
    "amritsar": "delhi",
    "varanasi": "orchha",
    "udaipur": "jaipur",
    "jodhpur": "jaipur",
    "rishikesh": "delhi",
}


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


def test_expansion_rows_are_honest_licensed_profiles():
    rows = load_expansion_rows()
    seen_urls = set()
    full_slugs = set()
    for raw in rows:
        normalized = normalize_row("locations", raw)
        slug = normalized["slug"]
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
        if slug in PILOT_FULL_SLUGS:
            full_slugs.add(slug)
            assert normalized["coverage_level"] == "full"
            assert normalized["last_verified_at"] == date(2026, 12, 27)
            assert normalized["best_season"]
            assert normalized["ideal_days"] >= 1
            assert normalized["budget_tier"] in {"budget", "midrange", "premium"}
            assert normalized["avg_food_cost_per_day"] > 0
            assert normalized["nearest_hub_slug"] == PILOT_HUBS[slug]
        else:
            assert normalized["coverage_level"] == "standard"
            assert normalized["last_verified_at"] == date(2026, 12, 29)
            assert normalized["best_season"]
            assert normalized["ideal_days"] >= 1
            assert normalized["budget_tier"] in {"budget", "midrange", "premium"}
            assert normalized["avg_food_cost_per_day"] > 0
            assert normalized["nearest_hub_slug"] is None
        highlights = normalized["highlights"]
        assert len(highlights) == 3
        assert len({item["name"].casefold() for item in highlights}) == 3
        for item in highlights:
            assert item["name"]
            assert re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", item["category"])
            assert 40 <= len(item["description"]) <= 500
            assert item["source_url"].startswith("https://en.wikipedia.org/wiki/")
    assert full_slugs == PILOT_FULL_SLUGS


def test_expansion_image_selection_and_cache_are_licensed_and_complete():
    rows = load_expansion_rows()
    names = {row["name"] for row in rows}
    selection = load_expansion_image_selection()
    assert set(selection) == names
    assert all(len(items) == 2 for items in selection.values())
    assert all(
        set(item) == {"file_title", "alt_text", "caption"}
        and item["file_title"].startswith("File:")
        and item["alt_text"]
        and item["caption"]
        for items in selection.values()
        for item in items
    )

    payload = json.loads(EXPANSION_IMAGES_PATH.read_text(encoding="utf-8"))
    assert payload["source"].startswith("Wikimedia Commons API")
    images = payload["images"]
    assert len(images) == 116
    assert len({image["file_title"] for image in images}) == 116
    assert {image["location"] for image in images} == names
    for location, selected in selection.items():
        cached = sorted(
            (image for image in images if image["location"] == location),
            key=lambda image: image["sort_order"],
        )
        assert len(cached) == 2
        assert sorted(
            image["file_title"].replace("_", " ").casefold() for image in cached
        ) == sorted(item["file_title"].replace("_", " ").casefold() for item in selected)
        assert [image["is_primary"] for image in cached] == [True, False]
        assert [image["sort_order"] for image in cached] == [1, 2]
        assert [image["alt_text"] for image in cached] == [
            item["alt_text"] for item in selected
        ]
        assert [image["caption"] for image in cached] == [
            item["caption"] for item in selected
        ]

    for image in images:
        assert is_allowed_license(image["license_name"])
        assert image["author"]
        if image["license_url"] is not None:
            assert image["license_url"].startswith(
                ("http://creativecommons.org/", "https://creativecommons.org/")
            )
        assert image["url"].startswith("https://upload.wikimedia.org/")
        assert image["thumb_url"].startswith(
            ("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")
        )
        assert image["source_page_url"].startswith(
            "https://commons.wikimedia.org/wiki/File:"
        )
        assert image["width"] > 0 and image["height"] > 0


def test_expansion_file_passes_chunked_ingestion_validation(monkeypatch):
    state = ExistingState()
    for hub, name in {
        "delhi": "Delhi",
        "jaipur": "Jaipur",
        "orchha": "Orchha",
    }.items():
        state.location_coverage[hub] = "full"
        state.location_names[hub] = name.casefold()
        state.slug_by_name[name.casefold()] = hub
    monkeypatch.setattr(ingest, "load_existing_state", lambda connection: state)

    report = run_ingestion(
        EXPANSION_PATH, kind="locations", apply=False, connection=object()
    )

    assert report["ok"] is True
    assert report["dry_run"] is True
    assert report["database_checked"] is True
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
