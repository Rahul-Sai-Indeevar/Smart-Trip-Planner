"""Fetch attributed destination photos from Wikimedia Commons.

Usage:
    python image_pipeline.py --refresh-cache
    python image_pipeline.py --sync-db
    python image_pipeline.py --refresh-cache --sync-db
    python image_pipeline.py --refresh-cache --scope all
    python image_pipeline.py --sync-db --scope all

The script uses the public MediaWiki API, checks that every selected file has a
free licence, caches the resulting metadata in
``supabase/seed/location_images.json`` (base 25 cities) and
``supabase/seed/catalogue_expansion/location_images.json`` (58 standard cities)
and can optionally upsert it into PostgreSQL. It does not download or rehost
image binaries.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests
from psycopg.rows import dict_row
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import psycopg
from seed_data import SEED_IMAGES_PATH

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "smart-trip-planner/0.2 (educational project; Wikimedia API catalogue build)"
EXPANSION_DIR = (
    Path(__file__).resolve().parent
    / "supabase"
    / "seed"
    / "catalogue_expansion"
)
EXPANSION_SELECTION_PATH = EXPANSION_DIR / "image_selection.json"
EXPANSION_IMAGES_PATH = EXPANSION_DIR / "location_images.json"

# Files were selected from the English Wikipedia articles for each destination.
# The script still fetches fresh URLs, dimensions, authors and licences from Commons.
IMAGE_SELECTION: dict[str, list[dict[str, str]]] = {
    "Hyderabad": [
        {
            "file_title": "File:Aerial view of Durgam cheruvu and Hitech CIty.jpg",
            "alt_text": "Aerial view of Durgam Cheruvu lake and Hyderabad's technology district",
            "caption": "Durgam Cheruvu and the HITEC City skyline",
        },
        {
            "file_title": "File:Charminar Hyderabad 1.jpg",
            "alt_text": "The Charminar monument in Hyderabad",
            "caption": "Charminar",
        },
    ],
    "Chennai": [
        {
            "file_title": "File:Kapaleeswarar Temple, Mylapore, Chennai.jpg",
            "alt_text": "Colourful gopuram of Kapaleeshwarar Temple in Mylapore",
            "caption": "Kapaleeshwarar Temple, Mylapore",
        },
        {
            "file_title": "File:Fort St. George, Chennai.jpg",
            "alt_text": "Historic painting of Fort St. George beside the sea",
            "caption": "18th-century view of Fort St. George",
        },
    ],
    "Rameshwaram": [
        {
            "file_title": "File:Rameswaram Morning.jpg",
            "alt_text": "Morning view in Rameshwaram",
            "caption": "Morning in Rameshwaram",
        },
        {
            "file_title": "File:Rameswaram Temple Inside.jpg",
            "alt_text": "Pillared corridor inside the Ramanathaswamy Temple",
            "caption": "Inside the Ramanathaswamy Temple",
        },
    ],
    "Madurai": [
        {
            "file_title": "File:Meenakshi Amman West Tower.jpg",
            "alt_text": "Ornate west tower of Meenakshi Amman Temple in Madurai",
            "caption": "Meenakshi Amman Temple",
        },
        {
            "file_title": "File:Thirumalai nayakar mahal (11875879403).jpg",
            "alt_text": "Stucco arches of Thirumalai Nayakkar Mahal in Madurai",
            "caption": "Thirumalai Nayakkar Mahal",
        },
    ],
    "Thanjavur": [
        {
            "file_title": "File:Brihadisvara Temple, Thanjavur, Tamil Nadu, India.jpg",
            "alt_text": "The tall vimana of Brihadisvara Temple in Thanjavur",
            "caption": "Brihadisvara Temple",
        },
        {
            "file_title": "File:Rajaraja Statue.jpg",
            "alt_text": "Statue of Chola king Rajaraja I in Thanjavur",
            "caption": "Statue of Rajaraja I",
        },
    ],
    "Kanyakumari": [
        {
            "file_title": "File:Vivekananda Rock Memorial, Kanyakumari.jpg",
            "alt_text": "Vivekananda Rock Memorial on an island off Kanyakumari",
            "caption": "Vivekananda Rock Memorial",
        },
        {
            "file_title": "File:Kanyakumari as seen from Tiruvalluvar Statue.JPG",
            "alt_text": "Kanyakumari coastline seen from the Thiruvalluvar Statue",
            "caption": "Kanyakumari coast from the Thiruvalluvar Statue",
        },
    ],
    "Ooty": [
        {
            "file_title": "File:Ooty lake.jpg",
            "alt_text": "Boats on Ooty Lake surrounded by trees",
            "caption": "Ooty Lake",
        },
        {
            "file_title": "File:Tea Rows Monarch Ooty Nilgiris Mar21 A7C 00291.jpg",
            "alt_text": "Rows of tea bushes on the slopes of the Nilgiri Hills",
            "caption": "Tea gardens in the Nilgiri Hills",
        },
    ],
    "Coimbatore": [
        {
            "file_title": "File:Maruthamalai Rajagopuram.jpg",
            "alt_text": "Colourful gateway tower of the Marudhamalai Murugan Temple",
            "caption": "Marudhamalai Murugan Temple",
        },
        {
            "file_title": "File:Town Hall, Coimbatore.jpg",
            "alt_text": "Historic Town Hall building in Coimbatore",
            "caption": "Coimbatore Town Hall",
        },
    ],
    "Puducherry": [
        {
            "file_title": "File:Pondicherry-Rock beach aerial view.jpg",
            "alt_text": "Aerial view of the Rock Beach promenade in Puducherry",
            "caption": "Rock Beach, Puducherry",
        },
        {
            "file_title": "File:The Matrimandir in Auroville, Tamil Nadu, India.jpg",
            "alt_text": "The golden Matrimandir at Auroville near Puducherry",
            "caption": "Matrimandir at Auroville",
        },
    ],
    "Bengaluru": [
        {
            "file_title": "File:UB City towers, Bangalore (2025).jpg",
            "alt_text": "Modern towers of UB City in Bengaluru",
            "caption": "UB City towers, Bengaluru",
        },
        {
            "file_title": "File:BENGALURU PALACE FRONT.jpg",
            "alt_text": "Front façade of Bangalore Palace",
            "caption": "Bangalore Palace",
        },
    ],
    "Mysuru": [
        {
            "file_title": "File:Mysore Palace, India (photo - Jim Ankan Deka).jpg",
            "alt_text": "Mysore Palace illuminated in warm light",
            "caption": "Mysore Palace",
        },
        {
            "file_title": "File:Chamundeshwari Temple Mysore.jpg",
            "alt_text": "Chamundeshwari Temple on Chamundi Hill in Mysuru",
            "caption": "Chamundeshwari Temple",
        },
    ],
    "Kochi": [
        {
            "file_title": "File:Kochi Skyline.jpg",
            "alt_text": "Skyline of Kochi across the water",
            "caption": "Kochi skyline",
        },
        {
            "file_title": "File:Kathedralbasilika Santa Cruz 2018-04-04a.jpg",
            "alt_text": "White façade of Santa Cruz Basilica in Kochi",
            "caption": "Santa Cruz Basilica",
        },
    ],
    "Munnar": [
        {
            "file_title": "File:Munnar Overview.jpg",
            "alt_text": "Green hills and tea estates around Munnar",
            "caption": "Munnar overview",
        },
        {
            "file_title": "File:Tea plantations in Munnar - panoramio.jpg",
            "alt_text": "Terraced tea plantations in Munnar",
            "caption": "Tea plantations in Munnar",
        },
    ],
    "Goa": [
        {
            "file_title": "File:BeachFun.jpg",
            "alt_text": "People enjoying a sandy beach in Goa",
            "caption": "A Goa beach",
        },
        {
            "file_title": "File:Closeup shot of Immaculate Conception Church, Panaji.jpg",
            "alt_text": "White Church of Our Lady of the Immaculate Conception in Panaji",
            "caption": "Church of Our Lady of the Immaculate Conception, Panaji",
        },
    ],
    "Port Blair": [
        {
            "file_title": "File:View from South Point, (Port Blair, India).jpg",
            "alt_text": "Coastal view from South Point in Port Blair",
            "caption": "View from South Point",
        },
        {
            "file_title": "File:Front View of Cellular Jail, Port Blair.JPG",
            "alt_text": "Red-brick façade of the Cellular Jail in Port Blair",
            "caption": "Cellular Jail",
        },
    ],
    "Havelock Island": [
        {
            "file_title": "File:Radha Nagar Beach, Havelock Island.jpg",
            "alt_text": "Pale sand and turquoise water at Radhanagar Beach",
            "caption": "Radhanagar Beach",
        },
        {
            "file_title": "File:Havelock Island, Sunset at the beach, Andamans.jpg",
            "alt_text": "Sunset over the sea from a Havelock Island beach",
            "caption": "Sunset on Havelock Island",
        },
    ],
    "Delhi": [
        {
            "file_title": "File:Delhi, India, India Gate.jpg",
            "alt_text": "India Gate war memorial in New Delhi",
            "caption": "India Gate",
        },
        {
            "file_title": "File:Forecourt, Rashtrapati Bhavan - 1.jpg",
            "alt_text": "Forecourt of Rashtrapati Bhavan in New Delhi",
            "caption": "Rashtrapati Bhavan",
        },
    ],
    "Agra": [
        {
            "file_title": "File:Taj Mahal, Agra, India.jpg",
            "alt_text": "The white marble Taj Mahal in Agra",
            "caption": "Taj Mahal",
        },
        {
            "file_title": "File:Agra 03-2016 10 Agra Fort.jpg",
            "alt_text": "Red sandstone walls and gateways of Agra Fort",
            "caption": "Agra Fort",
        },
    ],
    "Jaipur": [
        {
            "file_title": "File:East facade Hawa Mahal Jaipur from ground level (July 2022) - img 01.jpg",
            "alt_text": "Honeycomb façade of Hawa Mahal in Jaipur",
            "caption": "Hawa Mahal",
        },
        {
            "file_title": "File:Amber palace, Jaipur.jpg",
            "alt_text": "Amer Fort above the hills outside Jaipur",
            "caption": "Amer Fort",
        },
    ],
    "Mumbai": [
        {
            "file_title": "File:Mumbai 03-2016 30 Gateway of India.jpg",
            "alt_text": "Gateway of India on the Mumbai waterfront",
            "caption": "Gateway of India",
        },
        {
            "file_title": "File:Hotel The Taj Mahal Palace (cropped).jpg",
            "alt_text": "The Taj Mahal Palace hotel beside the Gateway of India",
            "caption": "The Taj Mahal Palace",
        },
    ],
    "Hampi": [
        {
            "file_title": "File:Stone Chariot at Hampi, Karnataka.jpg",
            "alt_text": "Stone chariot shrine at the Vittala Temple complex in Hampi",
            "caption": "Stone chariot, Vittala Temple",
        },
        {
            "file_title": "File:Wide angle of Galigopuram of Virupaksha Temple, Hampi (04) (cropped).jpg",
            "alt_text": "Wide view of the towering gopuram of Virupaksha Temple in Hampi",
            "caption": "Virupaksha Temple gopuram",
        },
    ],
    "Karaikudi": [
        {
            "file_title": "File:Chettinad palace.jpg",
            "alt_text": "Ornate façade and courtyard of a Chettinad mansion in Karaikudi",
            "caption": "Chettinad mansion",
        },
        {
            "file_title": "File:Commercial Street of Karaikudi at Night.jpg",
            "alt_text": "Commercial street in Karaikudi lit up in the evening",
            "caption": "Karaikudi street at night",
        },
    ],
    "Orchha": [
        {
            "file_title": "File:Chaturbhuj Temple, Orchha.jpg",
            "alt_text": "Tall Chaturbhuj Temple rising above Orchha",
            "caption": "Chaturbhuj Temple",
        },
        {
            "file_title": "File:Orchha Fort and Bridge.jpg",
            "alt_text": "Orchha Fort complex and bridge beside the Betwa River",
            "caption": "Orchha Fort and bridge",
        },
    ],
    "Bhubaneswar": [
        {
            "file_title": "File:Lingaraj Temple, Bhubaneswar, Odisha.jpg",
            "alt_text": "Lingaraj Temple complex in Bhubaneswar",
            "caption": "Lingaraj Temple",
        },
        {
            "file_title": "File:Mukteshwar Temple, Bhubaneswar, Odisha 04.jpg",
            "alt_text": "Carved stone gateway of Mukteshwar Temple in Bhubaneswar",
            "caption": "Mukteshwar Temple",
        },
    ],
    "Guwahati": [
        {
            "file_title": "File:Kamakhya Temple - DEV 8829.jpg",
            "alt_text": "Kamakhya Temple on Nilachal Hill in Guwahati",
            "caption": "Kamakhya Temple",
        },
        {
            "file_title": "File:A view from Nilachal Hill in Guwahati, Assam, India.jpg",
            "alt_text": "View over Guwahati and the Brahmaputra valley from Nilachal Hill",
            "caption": "Guwahati from Nilachal Hill",
        },
    ],
}


def load_expansion_image_selection(
    path: Path = EXPANSION_SELECTION_PATH,
) -> dict[str, list[dict[str, str]]]:
    """Load and validate the 58-city expansion image selection file."""
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict) or not payload:
        raise ValueError("image_selection.json must contain a city selection object")
    selection: dict[str, list[dict[str, str]]] = {}
    for location, items in payload.items():
        if not isinstance(location, str) or not location.strip():
            raise ValueError("image_selection.json contains an invalid city name")
        if not isinstance(items, list) or not items:
            raise ValueError(f"{location} needs at least one selected image")
        normalized: list[dict[str, str]] = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError(f"{location} image selection entries must be objects")
            entry: dict[str, str] = {}
            for field in ("file_title", "alt_text", "caption"):
                value = item.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{location} image selection is missing {field}")
                entry[field] = value.strip()
            if not entry["file_title"].startswith("File:"):
                raise ValueError(f"{location} image title must start with File:")
            normalized.append(entry)
        selection[location.strip()] = normalized
    return selection


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    retries = Retry(
        total=4,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    session.mount("https://", HTTPAdapter(max_retries=retries))
    return session


def _clean_html(value: Any) -> str:
    if not value:
        return ""
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value)))
    return re.sub(r"\s+", " ", text).strip()


def _strip_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def is_allowed_license(license_name: str, license_url: str = "") -> bool:
    name = license_name.casefold()
    url = license_url.casefold()
    return (
        "cc0" in name
        or "public domain" in name
        or "cc by" in name
        or "creativecommons.org/licenses/" in url
        or "creativecommons.org/publicdomain/" in url
        or "artlibre.org" in url
    )


def _metadata_from_page(page: dict[str, Any]) -> dict[str, Any]:
    image_info = page["imageinfo"][0]
    metadata = image_info.get("extmetadata", {})
    license_name = _clean_html(metadata.get("LicenseShortName", {}).get("value"))
    license_url = _clean_html(metadata.get("LicenseUrl", {}).get("value")) or None
    if not is_allowed_license(license_name, license_url or ""):
        raise ValueError(
            f"{page.get('title')} has unsupported licence {license_name!r}"
        )
    author = (
        _clean_html(metadata.get("Artist", {}).get("value"))
        or _clean_html(metadata.get("Credit", {}).get("value"))
        or "Wikimedia Commons contributor"
    )
    source_page_url = image_info.get("descriptionurl")
    if not source_page_url:
        raise ValueError(f"{page.get('title')} has no Commons description URL")
    original_url = _strip_query(image_info["url"])
    thumb_url = _strip_query(image_info.get("thumburl") or original_url)
    return {
        "file_title": page["title"],
        "url": original_url,
        "thumb_url": thumb_url,
        "width": int(image_info.get("width") or 0),
        "height": int(image_info.get("height") or 0),
        "author": author,
        "license_name": license_name,
        "license_url": license_url,
        "source_page_url": source_page_url,
    }


def _file_title_key(title: str) -> str:
    return " ".join(str(title).replace("_", " ").split()).casefold()


def fetch_image_metadata(selection: dict[str, list[dict[str, str]]] | None = None) -> list[dict[str, Any]]:
    """Fetch current Wikimedia Commons metadata for the curated image selection."""
    selection = IMAGE_SELECTION if selection is None else selection
    session = _session()
    wanted = [
        item["file_title"]
        for items in selection.values()
        for item in items
    ]
    pages: dict[str, dict[str, Any]] = {}
    for start in range(0, len(wanted), 20):
        batch = wanted[start : start + 20]
        response = session.get(
            COMMONS_API,
            params={
                "action": "query",
                "titles": "|".join(batch),
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
                "iiurlwidth": 1200,
                "redirects": 1,
                "format": "json",
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        for page in payload.get("query", {}).get("pages", {}).values():
            if "imageinfo" in page:
                pages[_file_title_key(page["title"])] = page
        time.sleep(0.3)

    resolved: dict[str, dict[str, Any]] = {}
    for location, items in selection.items():
        for sort_order, item in enumerate(items, start=1):
            file_title = item["file_title"]
            page = pages.get(_file_title_key(file_title))
            if page is None:
                raise ValueError(f"Commons file not found: {file_title}")
            metadata = _metadata_from_page(page)
            resolved[f"{location}:{sort_order}"] = {
                "location": location,
                **metadata,
                "alt_text": item["alt_text"],
                "caption": item["caption"],
                "is_primary": sort_order == 1,
                "sort_order": sort_order,
            }
    return [resolved[key] for key in resolved]


def build_cache(images: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "source": "Wikimedia Commons API (https://commons.wikimedia.org/w/api.php)",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "license_policy": (
            "Only free licences (CC0, public domain, CC BY/BY-SA or Free Art Licence); "
            "attribution and source URLs are stored with every image."
        ),
        "images": images,
    }


def refresh_cache(
    path: Path = SEED_IMAGES_PATH,
    selection: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    images = fetch_image_metadata(selection)
    cache = build_cache(images)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return cache


def sync_database(images: list[dict[str, Any]]) -> int:
    from config import ConfigError, get_settings
    from seed_db import seed_images

    try:
        settings = get_settings()
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc
    with psycopg.connect(
        settings.database_url,
        prepare_threshold=None,
        row_factory=dict_row,
    ) as connection:
        return seed_images(connection, images)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="Fetch current Commons metadata and rewrite the checked-in image cache.",
    )
    parser.add_argument(
        "--sync-db",
        action="store_true",
        help="Upsert cached image metadata into the DATABASE_URL database.",
    )
    parser.add_argument(
        "--scope",
        choices=("base", "expansion", "all"),
        default="base",
        help=(
            "Image bundle to refresh/sync: base 25-city cache, 58-city expansion "
            "cache, or both (default: base)."
        ),
    )
    args = parser.parse_args(argv)
    if not (args.refresh_cache or args.sync_db):
        args.refresh_cache = True

    project_root = Path(__file__).resolve().parent
    if args.refresh_cache:
        refresh_targets: list[tuple[Path, dict[str, list[dict[str, str]]] | None]] = []
        if args.scope in {"base", "all"}:
            refresh_targets.append((SEED_IMAGES_PATH, None))
        if args.scope in {"expansion", "all"}:
            refresh_targets.append(
                (EXPANSION_IMAGES_PATH, load_expansion_image_selection())
            )
        for path, selection in refresh_targets:
            cache = refresh_cache(path, selection)
            print(
                f"Wrote {len(cache['images'])} attributed images to "
                f"{path.relative_to(project_root)}"
            )
    if args.sync_db:
        from seed_data import load_seed_images

        images: list[dict[str, Any]] = []
        if args.scope in {"base", "all"}:
            images.extend(load_seed_images(SEED_IMAGES_PATH))
        if args.scope in {"expansion", "all"}:
            images.extend(load_seed_images(EXPANSION_IMAGES_PATH))
        count = sync_database(images)
        print(f"Upserted {count} images into PostgreSQL.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (requests.RequestException, ValueError, KeyError) as exc:
        print(f"Image pipeline failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
