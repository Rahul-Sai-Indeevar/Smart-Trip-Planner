from dataclasses import replace

from planner.catalogue import (
    catalogue_facets,
    filter_location_cards,
    paginate_location_cards,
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
