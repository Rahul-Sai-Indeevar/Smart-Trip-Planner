from dataclasses import replace

import pytest

from planner.catalogue import (
    build_prefix_tsquery,
    catalogue_facets,
    filter_location_cards,
    paginate_location_cards,
    parse_bbox,
)
from tests.planning_fixtures import demo_location_card


def _cards():
    base = demo_location_card()
    return [
        replace(base),
        replace(
            base,
            name="Hampi",
            slug="hampi",
            state="Karnataka",
            description="Boulder-strewn ruins, temple complexes and riverside trails.",
            themes=("heritage", "nature", "adventure", "photography"),
            best_season="October–February",
            ideal_days=3,
            budget_tier="budget",
        ),
        replace(
            base,
            name="Goa",
            slug="goa",
            state="Goa",
            region="West India",
            description="A coastal state of beaches, forts and night markets.",
            themes=("beach", "nightlife", "heritage", "food"),
            best_season="November–February",
            ideal_days=4,
            budget_tier="premium",
        ),
        replace(
            base,
            name="Guwahati",
            slug="guwahati",
            state="Assam",
            region="Northeast India",
            description="A riverine gateway to temples, tea gardens and hill escapes.",
            themes=("culture", "pilgrimage", "food", "river"),
            best_season="November–March",
            ideal_days=3,
            budget_tier="midrange",
        ),
    ]


def test_catalogue_facets_are_stable_and_cover_all_cards():
    facets = catalogue_facets(_cards())

    assert facets["total"] == 4
    assert facets["regions"] == ["Northeast India", "South India", "West India"]
    assert facets["themes"] == sorted(
        {
            "adventure",
            "beach",
            "city",
            "coastal",
            "culture",
            "food",
            "heritage",
            "nature",
            "nightlife",
            "photography",
            "pilgrimage",
            "river",
        }
    )
    assert facets["seasons"] == [
        "November–February",
        "November–March",
        "October–February",
    ]
    assert facets["budget_tiers"] == ["budget", "midrange", "premium"]


def test_filter_location_cards_supports_search_and_all_filters():
    cards = _cards()

    assert [card.name for card in filter_location_cards(cards, q="coastal goa")] == ["Goa"]
    assert [card.name for card in filter_location_cards(cards, q="KARNATAKA")] == ["Hampi"]
    assert [card.name for card in filter_location_cards(cards, q="riverine temple")] == [
        "Guwahati"
    ]
    assert [card.name for card in filter_location_cards(cards, region=" south india ")] == [
        "Chennai",
        "Hampi",
    ]
    assert [card.name for card in filter_location_cards(cards, theme="beach")] == ["Goa"]
    assert [card.name for card in filter_location_cards(cards, theme="hill station")] == []
    assert [
        card.name
        for card in filter_location_cards(cards, season="November–February")
    ] == ["Chennai", "Goa"]
    assert [card.name for card in filter_location_cards(cards, budget_tier="budget")] == [
        "Hampi"
    ]
    assert [card.name for card in filter_location_cards(cards, max_days=3)] == [
        "Chennai",
        "Hampi",
        "Guwahati",
    ]
    assert [
        card.name
        for card in filter_location_cards(
            cards,
            q="heritage",
            region="South India",
            theme="nature",
            budget_tier="budget",
            max_days=3,
        )
    ] == ["Hampi"]
    assert filter_location_cards(cards, q="no-such-place") == []


def test_paginate_location_cards_reports_totals_and_bounds():
    cards = _cards()

    page_one, total, pages = paginate_location_cards(cards, page=1, page_size=2)
    page_two, _, _ = paginate_location_cards(cards, page=2, page_size=2)
    beyond, _, _ = paginate_location_cards(cards, page=9, page_size=2)
    empty_items, empty_total, empty_pages = paginate_location_cards(
        [], page=1, page_size=12
    )

    assert [card.name for card in page_one] == ["Chennai", "Hampi"]
    assert [card.name for card in page_two] == ["Goa", "Guwahati"]
    assert total == 4 and pages == 2
    assert beyond == []
    assert (empty_items, empty_total, empty_pages) == ([], 0, 0)


def test_prefix_tsquery_sanitizes_terms_for_safe_prefix_search():
    assert build_prefix_tsquery("  Coastal   Goa ") == "coastal:* & goa:*"
    assert (
        build_prefix_tsquery("hill-station & temple!")
        == "hill:* & station:* & temple:*"
    )
    assert build_prefix_tsquery("goa GOA") == "goa:*"
    assert build_prefix_tsquery("   ") is None
    assert build_prefix_tsquery("!!! & | :*") is None
    assert build_prefix_tsquery(None) is None


def test_parse_bbox_validates_wgs84_order_and_finite_numbers():
    assert parse_bbox(" 73, 14, 77.5, 17.5 ") == (73.0, 14.0, 77.5, 17.5)

    for raw in (
        None,
        "",
        "73,14,77",
        "73,14,77,17,99",
        "a,14,77,17",
        "73,14,77,17,extra",
        "77,14,73,17",
        "73,17,77,14",
        "-181,14,77,17",
        "73,-91,77,17",
        "73,14,181,17",
        "73,14,77,91",
        "nan,14,77,17",
        "73,inf,77,17",
    ):
        with pytest.raises(ValueError):
            parse_bbox(raw)
