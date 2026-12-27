"""Pure filtering, facets and pagination for catalogue discovery."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable

from planner.domain import LocationCard

DEFAULT_CATALOGUE_PAGE_SIZE = 12
MAX_CATALOGUE_PAGE_SIZE = 50
DEFAULT_SUGGEST_LIMIT = 12
MAX_SUGGEST_LIMIT = 25
DEFAULT_MAP_MARKER_LIMIT = 250
MAX_MAP_MARKER_LIMIT = 500
DEFAULT_RECOMMENDATION_LIMIT = 4
MAX_RECOMMENDATION_LIMIT = 8
BUDGET_TIER_ORDER = ("budget", "midrange", "premium")


def _normalized(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def _normalized_token(value: str | None) -> str:
    return _normalized(value).replace(" ", "-")


def build_prefix_tsquery(query: str | None) -> str | None:
    """Build a safe prefix-matching tsquery from user search text.

    Every whitespace-separated term is reduced to alphanumeric/Unicode word
    tokens; punctuation cannot inject tsquery operators. All words must match
    as prefixes so ``temple`` finds ``temples`` while keeping the GIN index
    usable. Returns ``None`` when the query has no searchable words.
    """
    words: list[str] = []
    for term in _normalized(query).split():
        for word in re.findall(r"[^\W_]+", term, flags=re.UNICODE):
            token = word.casefold()
            if token and token not in words:
                words.append(token)
    if not words:
        return None
    return " & ".join(f"{word}:*" for word in words)


def parse_bbox(raw: str | None) -> tuple[float, float, float, float]:
    """Parse ``min_lon,min_lat,max_lon,max_lat`` and validate WGS84 bounds."""
    if raw is None or not raw.strip():
        raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat")
    parts = [part.strip() for part in raw.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat")
    try:
        min_lon, min_lat, max_lon, max_lat = (float(part) for part in parts)
    except ValueError as exc:
        raise ValueError("bbox coordinates must be numbers") from exc
    if not all(math.isfinite(value) for value in (min_lon, min_lat, max_lon, max_lat)):
        raise ValueError("bbox coordinates must be finite")
    if not (-180.0 <= min_lon < max_lon <= 180.0):
        raise ValueError("bbox longitude must satisfy -180 <= min_lon < max_lon <= 180")
    if not (-90.0 <= min_lat < max_lat <= 90.0):
        raise ValueError("bbox latitude must satisfy -90 <= min_lat < max_lat <= 90")
    return min_lon, min_lat, max_lon, max_lat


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


COVERAGE_LEVELS = ("full", "standard", "basic")
COVERAGE_NOTICES = {
    "standard": (
        "Details limited: standard coverage includes the curated destination "
        "profile, but verified stay, activity and nearby-excursion details are "
        "not claimed. Confirm schedules, prices and availability with official "
        "sources before travelling."
    ),
    "basic": (
        "Details limited: basic coverage includes only the core curated "
        "destination profile. Verified stays, activities, nearby excursions and "
        "detailed schedules are not yet available; confirm locally or with "
        "official sources before travelling."
    ),
}


def normalize_coverage_level(value: str | None) -> str:
    """Return a supported coverage tier; unknown non-empty values fail safe."""
    if value is None or not str(value).strip():
        return "full"
    cleaned = str(value).strip().lower()
    return cleaned if cleaned in COVERAGE_LEVELS else "basic"


def coverage_details_limited(value: str | None) -> bool:
    return normalize_coverage_level(value) != "full"


def coverage_notice(value: str | None) -> str | None:
    """Return the public limited-details notice for non-full tiers."""
    return COVERAGE_NOTICES.get(normalize_coverage_level(value))
