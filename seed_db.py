"""Idempotently seed the PostgreSQL catalogue with the curated India-first demo data."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from config import ConfigError, get_settings
from seed_data import (
    ACTIVITIES,
    HOTELS,
    LOCATIONS,
    PRICE_ESTIMATE_DATE,
    PUBLIC_TRIPS,
    ROUTES,
    SEED_IMAGES_PATH,
    load_seed_images,
    validate_catalogue_data,
)


def slugify(value: str) -> str:
    """Return a bounded ASCII URL-safe slug for downloads and seed keys."""
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug[:80].rstrip("-") or "item"


def seed_images(
    connection,
    images: list[dict[str, Any]],
    location_ids: dict[str, int] | None = None,
) -> int:
    """Upsert attributed image rows and reconcile one primary image per location."""
    if location_ids is None:
        rows = connection.execute("select id, name from public.locations").fetchall()
        location_ids = {str(row["name"]): int(row["id"]) for row in rows}

    touched: set[int] = set()
    for image in images:
        city = image["location"]
        if city not in location_ids:
            raise ValueError(f"Cannot seed image for unknown city {city}")
        location_id = location_ids[city]
        connection.execute(
            """
            insert into public.location_images (
                location_id, file_title, url, thumb_url, width, height,
                alt_text, caption, author, license_name, license_url,
                source_page_url, is_primary, sort_order
            )
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, false, %s)
            on conflict (location_id, file_title) do update set
                url = excluded.url,
                thumb_url = excluded.thumb_url,
                width = excluded.width,
                height = excluded.height,
                alt_text = excluded.alt_text,
                caption = excluded.caption,
                author = excluded.author,
                license_name = excluded.license_name,
                license_url = excluded.license_url,
                source_page_url = excluded.source_page_url,
                sort_order = excluded.sort_order,
                updated_at = now()
            """,
            (
                location_id,
                image["file_title"],
                image["url"],
                image.get("thumb_url"),
                image.get("width"),
                image.get("height"),
                image["alt_text"],
                image.get("caption"),
                image["author"],
                image["license_name"],
                image.get("license_url"),
                image["source_page_url"],
                int(image.get("sort_order", 0)),
            ),
        )
        touched.add(location_id)

    for location_id in sorted(touched):
        connection.execute(
            """
            update public.location_images
            set is_primary = false, updated_at = now()
            where location_id = %s and is_primary
            """,
            (location_id,),
        )

    for image in images:
        if not image.get("is_primary"):
            continue
        connection.execute(
            """
            update public.location_images
            set is_primary = true, updated_at = now()
            where location_id = %s and file_title = %s
            """,
            (location_ids[image["location"]], image["file_title"]),
        )

    return len(images)


def seed_database(
    database_url: str,
    *,
    images_path: Path = SEED_IMAGES_PATH,
) -> dict[str, int]:
    """Upsert the validated catalogue without deleting unrelated data."""
    images = load_seed_images(images_path)
    validate_catalogue_data(images=images)
    price_date = date.fromisoformat(PRICE_ESTIMATE_DATE)

    counts = {
        "locations": 0,
        "routes": 0,
        "hotels": 0,
        "activities": 0,
        "images": 0,
        "public_trips": 0,
        "public_trip_stops": 0,
    }

    with psycopg.connect(
        database_url,
        prepare_threshold=None,
        row_factory=dict_row,
    ) as connection:
        location_ids: dict[str, int] = {}

        for location in LOCATIONS:
            row = connection.execute(
                """
                insert into public.locations (
                    name, slug, state, lat, lon,
                    avg_food_cost_per_day, description, currency,
                    source_url, price_checked_at
                )
                values (%s, %s, %s, %s, %s, %s, %s, 'INR', %s, %s)
                on conflict (slug) do update set
                    name = excluded.name,
                    state = excluded.state,
                    lat = excluded.lat,
                    lon = excluded.lon,
                    avg_food_cost_per_day = excluded.avg_food_cost_per_day,
                    description = excluded.description,
                    currency = excluded.currency,
                    source_url = excluded.source_url,
                    price_checked_at = excluded.price_checked_at,
                    updated_at = now()
                returning id
                """,
                (
                    location["name"],
                    location["slug"],
                    location["state"],
                    location["lat"],
                    location["lon"],
                    location["food_cost"],
                    location["description"],
                    location["source_url"],
                    price_date,
                ),
            ).fetchone()
            location_ids[location["name"]] = int(row["id"])
            counts["locations"] += 1

        for from_city, to_city, mode, cost, time_mins in ROUTES:
            for origin, destination in ((from_city, to_city), (to_city, from_city)):
                connection.execute(
                    """
                    insert into public.transport_routes (
                        from_location_id, to_location_id, mode, provider,
                        cost, currency, time_mins, price_checked_at
                    )
                    values (%s, %s, %s, '', %s, 'INR', %s, %s)
                    on conflict (from_location_id, to_location_id, mode, provider)
                    do update set
                        cost = excluded.cost,
                        currency = excluded.currency,
                        time_mins = excluded.time_mins,
                        price_checked_at = excluded.price_checked_at,
                        updated_at = now()
                    """,
                    (
                        location_ids[origin],
                        location_ids[destination],
                        mode,
                        cost,
                        time_mins,
                        price_date,
                    ),
                )
                counts["routes"] += 1

        for city, name, hotel_type, cost_per_night in HOTELS:
            connection.execute(
                """
                insert into public.hotels (
                    location_id, name, type, cost_per_night, currency,
                    price_checked_at
                )
                values (%s, %s, %s, %s, 'INR', %s)
                on conflict (location_id, name) do update set
                    type = excluded.type,
                    cost_per_night = excluded.cost_per_night,
                    currency = excluded.currency,
                    price_checked_at = excluded.price_checked_at,
                    updated_at = now()
                """,
                (
                    location_ids[city],
                    name,
                    hotel_type,
                    cost_per_night,
                    price_date,
                ),
            )
            counts["hotels"] += 1

        for city, name, cost, tags, duration_hours in ACTIVITIES:
            connection.execute(
                """
                insert into public.activities (
                    location_id, name, cost, tags, duration_hours,
                    currency, price_checked_at
                )
                values (%s, %s, %s, %s, %s, 'INR', %s)
                on conflict (location_id, name) do update set
                    cost = excluded.cost,
                    tags = excluded.tags,
                    duration_hours = excluded.duration_hours,
                    currency = excluded.currency,
                    price_checked_at = excluded.price_checked_at,
                    updated_at = now()
                """,
                (
                    location_ids[city],
                    name,
                    cost,
                    list(tags),
                    duration_hours,
                    price_date,
                ),
            )
            counts["activities"] += 1

        counts["images"] = seed_images(connection, images, location_ids)

        for trip in PUBLIC_TRIPS:
            row = connection.execute(
                """
                insert into public.public_trips (
                    slug, title, author_name, summary, days, budget_inr,
                    travel_modes, is_demo, is_published
                )
                values (%s, %s, %s, %s, %s, %s, %s, true, true)
                on conflict (slug) do update set
                    title = excluded.title,
                    author_name = excluded.author_name,
                    summary = excluded.summary,
                    days = excluded.days,
                    budget_inr = excluded.budget_inr,
                    travel_modes = excluded.travel_modes,
                    is_demo = true,
                    is_published = true,
                    updated_at = now()
                returning id
                """,
                (
                    trip["slug"],
                    trip["title"],
                    trip["author_name"],
                    trip["summary"],
                    trip["days"],
                    trip["budget_inr"],
                    list(trip["travel_modes"]),
                ),
            ).fetchone()
            trip_id = int(row["id"])

            # These are editorial demo trips owned by the seed. Refresh their
            # ordered stop list; unrelated tables and rows are never deleted.
            connection.execute(
                "delete from public.public_trip_stops where trip_id = %s",
                (trip_id,),
            )
            for position, (city, days, highlights) in enumerate(trip["stops"], start=1):
                connection.execute(
                    """
                    insert into public.public_trip_stops (
                        trip_id, position, location_id, days, highlights
                    )
                    values (%s, %s, %s, %s, %s)
                    """,
                    (
                        trip_id,
                        position,
                        location_ids[city],
                        days,
                        list(highlights),
                    ),
                )
                counts["public_trip_stops"] += 1
            counts["public_trips"] += 1

    return counts


if __name__ == "__main__":
    try:
        settings = get_settings()
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    result = seed_database(settings.database_url)
    print(
        "Seed complete: "
        f"{result['locations']} locations, {result['routes']} routes, "
        f"{result['hotels']} hotels, {result['activities']} activities, "
        f"{result['images']} images, {result['public_trips']} demo trips "
        f"({result['public_trip_stops']} stops)."
    )
