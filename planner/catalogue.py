"""Pure filtering, facets and pagination for catalogue discovery."""

from __future__ import annotations

import math
from collections.abc import Iterable

from planner.domain import LocationCard

DEFAULT_CATALOGUE_PAGE_SIZE = 12
MAX_CATALOGUE_PAGE_SIZE = 50
BUDGET_TIER_ORDER = ("budget", "midrange", "premium")


def _normalized(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def _normalized_token(value: str | None) -> str:
    return _normalized(value).replace(" ", "-")


def _search_haystack(card: LocationCard) -> str:
    themes = " ".join(theme.replace("-", " ") for theme in card.themes)
    tags = f"{' '.join(card.themes)} {themes}"
    return " ".join(
        part
        for part in (
            card.name,
            card.slug,
            card.state,
            card.region,
            card.description,
            card.best_season,
            card.budget_tier,
            tags,
        )
        if part
    ).casefold()


def catalogue_facets(cards: Iterable[LocationCard]) -> dict[str, object]:
    """Return stable filter options derived from the full catalogue."""
    items = list(cards)
    regions = sorted(
        {card.region for card in items if card.region},
        key=str.casefold,
    )
    themes = sorted(
        {theme for card in items for theme in card.themes if theme},
        key=str.casefold,
    )
    seasons = sorted(
        {card.best_season for card in items if card.best_season},
        key=lambda value: (value.casefold(), value),
    )
    budget_tiers = sorted(
        {card.budget_tier for card in items if card.budget_tier},
        key=lambda value: (
            BUDGET_TIER_ORDER.index(value)
            if value in BUDGET_TIER_ORDER
            else len(BUDGET_TIER_ORDER),
            value,
        ),
    )
    return {
        "total": len(items),
        "regions": regions,
        "themes": themes,
        "seasons": seasons,
        "budget_tiers": budget_tiers,
    }


def filter_location_cards(
    cards: Iterable[LocationCard],
    *,
    q: str | None = None,
    region: str | None = None,
    theme: str | None = None,
    season: str | None = None,
    budget_tier: str | None = None,
    max_days: int | None = None,
) -> list[LocationCard]:
    """Filter cards by discovery criteria; all supplied criteria must match."""
    terms = [term for term in _normalized(q).split() if term]
    region_key = _normalized(region)
    theme_key = _normalized_token(theme)
    season_key = _normalized(season)
    budget_key = _normalized(budget_tier)

    matches: list[LocationCard] = []
    for card in cards:
        if region_key and _normalized(card.region) != region_key:
            continue
        if theme_key and theme_key not in {
            _normalized_token(item) for item in card.themes
        }:
            continue
        if season_key and _normalized(card.best_season) != season_key:
            continue
        if budget_key and _normalized(card.budget_tier) != budget_key:
            continue
        if max_days is not None and (
            card.ideal_days is None or card.ideal_days > max_days
        ):
            continue
        if terms:
            haystack = _search_haystack(card)
            if not all(term in haystack for term in terms):
                continue
        matches.append(card)
    return matches


def paginate_location_cards(
    cards: Iterable[LocationCard],
    *,
    page: int,
    page_size: int,
) -> tuple[list[LocationCard], int, int]:
    """Return (page_items, total, total_pages) for one-based page numbers."""
    items = list(cards)
    total = len(items)
    total_pages = math.ceil(total / page_size) if total else 0
    start = (page - 1) * page_size
    return items[start : start + page_size], total, total_pages
