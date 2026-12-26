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
    ENRICHMENT_PATH,
    HOTELS,
    LOCATIONS,
    PRICE_ESTIMATE_DATE,
    PUBLIC_TRIPS,
    ROUTES,
    SEED_IMAGES_PATH,
    load_catalogue_enrichment,
    load_seed_images,
    parse_clock_time,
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
    enrichment_path: Path = ENRICHMENT_PATH,
) -> dict[str, int]:
    """Upsert the validated catalogue and enrichment without deleting unrelated data."""
    images = load_seed_images(images_path)
    enrichment = load_catalogue_enrichment(enrichment_path)
    validate_catalogue_data(images=images, enrichment=enrichment)
    price_date = date.fromisoformat(PRICE_ESTIMATE_DATE)

    location_profiles = {entry["slug"]: entry for entry in enrichment["locations"]}
    hotel_details = {
        (entry["location_slug"], entry["hotel_name"]): entry
        for entry in enrichment.get("hotels", [])
    }
    activity_details = {
        (entry["location_slug"], entry["activity_name"]): entry
        for entry in enrichment.get("activities", [])
    }
    route_details = {
        (entry["from"], entry["to"], entry["mode"]): entry
        for entry in enrichment.get("routes", [])
    }
    service_patterns = enrichment.get("service_patterns", [])
    nearby_excursions = enrichment.get("nearby_excursions", [])
    location_slug_by_name = {location["name"]: location["slug"] for location in LOCATIONS}

    counts = {
        "locations": 0,
        "routes": 0,
        "hotels": 0,
        "activities": 0,
        "images": 0,
        "public_trips": 0,
        "public_trip_stops": 0,
        "service_patterns": 0,
        "nearby_excursions": 0,
    }

    with psycopg.connect(
        database_url,
        prepare_threshold=None,
        row_factory=dict_row,
    ) as connection:
        location_ids: dict[str, int] = {}
        location_ids_by_slug: dict[str, int] = {}
        route_ids: dict[tuple[str, str, str], int] = {}

        for location in LOCATIONS:
            profile = location_profiles[location["slug"]]
            verified_at = date.fromisoformat(profile["last_verified_at"])
            row = connection.execute(
                """
                insert into public.locations (
                    name, slug, state, region, lat, lon,
                    avg_food_cost_per_day, description, currency,
                    source_url, price_checked_at,
                    themes, coverage_level, best_season, ideal_days,
                    budget_tier, last_verified_at, license_name, license_url
                )
                values (
                    %s, %s, %s, %s, %s, %s, %s, %s, 'INR', %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s
                )
                on conflict (slug) do update set
                    name = excluded.name,
                    state = excluded.state,
                    region = excluded.region,
                    lat = excluded.lat,
                    lon = excluded.lon,
                    avg_food_cost_per_day = excluded.avg_food_cost_per_day,
                    description = excluded.description,
                    currency = excluded.currency,
                    source_url = excluded.source_url,
                    price_checked_at = excluded.price_checked_at,
                    themes = excluded.themes,
                    coverage_level = excluded.coverage_level,
                    best_season = excluded.best_season,
                    ideal_days = excluded.ideal_days,
                    budget_tier = excluded.budget_tier,
                    last_verified_at = excluded.last_verified_at,
                    license_name = excluded.license_name,
                    license_url = excluded.license_url,
                    updated_at = now()
                returning id
                """,
                (
                    location["name"],
                    location["slug"],
                    location["state"],
                    profile["region"],
                    location["lat"],
                    location["lon"],
                    location["food_cost"],
                    location["description"],
                    location["source_url"],
                    price_date,
                    list(profile["themes"]),
                    profile.get("coverage_level", "full"),
                    profile.get("best_season"),
                    profile.get("ideal_days"),
                    profile.get("budget_tier"),
                    verified_at,
                    location["license_name"],
                    location["license_url"],
                ),
            ).fetchone()
            location_id = int(row["id"])
            location_ids[location["name"]] = location_id
            location_ids_by_slug[location["slug"]] = location_id
            counts["locations"] += 1

        for location in LOCATIONS:
            profile = location_profiles[location["slug"]]
            hub_slug = profile.get("nearest_hub_slug")
            hub_id = location_ids_by_slug[hub_slug] if hub_slug else None
            connection.execute(
                """
                update public.locations
                set nearest_hub_id = %s, updated_at = now()
                where id = %s and nearest_hub_id is distinct from %s
                """,
                (hub_id, location_ids[location["name"]], hub_id),
            )

        for from_city, to_city, mode, cost, time_mins in ROUTES:
            for origin, destination in ((from_city, to_city), (to_city, from_city)):
                detail = route_details.get((origin, destination, mode))
                row = connection.execute(
                    """
                    insert into public.transport_routes (
                        from_location_id, to_location_id, mode, provider,
                        cost, currency, time_mins, price_checked_at,
                        service_notes, source_url, last_verified_at,
                        license_name, license_url
                    )
                    values (%s, %s, %s, '', %s, 'INR', %s, %s, %s, %s, %s, %s, %s)
                    on conflict (from_location_id, to_location_id, mode, provider)
                    do update set
                        cost = excluded.cost,
                        currency = excluded.currency,
                        time_mins = excluded.time_mins,
                        price_checked_at = excluded.price_checked_at,
                        service_notes = excluded.service_notes,
                        source_url = excluded.source_url,
                        last_verified_at = excluded.last_verified_at,
                        license_name = excluded.license_name,
                        license_url = excluded.license_url,
                        updated_at = now()
                    returning id
                    """,
                    (
                        location_ids[origin],
                        location_ids[destination],
                        mode,
                        cost,
                        time_mins,
                        price_date,
                        detail["service_notes"] if detail else None,
                        detail["source_url"] if detail else None,
                        (
                            date.fromisoformat(detail["last_verified_at"])
                            if detail
                            else price_date
                        ),
                        detail["license_name"] if detail else None,
                        detail["license_url"] if detail else None,
                    ),
                ).fetchone()
                route_ids[(origin, destination, mode)] = int(row["id"])
                counts["routes"] += 1

        for pattern in service_patterns:
            route_id = route_ids[(pattern["from"], pattern["to"], pattern["mode"])]
            first_departure = (
                parse_clock_time(pattern["first_departure"], "first_departure")
                if pattern.get("first_departure") is not None
                else None
            )
            last_departure = (
                parse_clock_time(pattern["last_departure"], "last_departure")
                if pattern.get("last_departure") is not None
                else None
            )
            connection.execute(
                """
                insert into public.service_patterns (
                    route_id, pattern_key, service_name, frequency_minutes,
                    departures_per_day, first_departure, last_departure,
                    operating_days, notes, source_url, last_verified_at,
                    license_name, license_url
                )
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (route_id, pattern_key) do update set
                    service_name = excluded.service_name,
                    frequency_minutes = excluded.frequency_minutes,
                    departures_per_day = excluded.departures_per_day,
                    first_departure = excluded.first_departure,
                    last_departure = excluded.last_departure,
                    operating_days = excluded.operating_days,
                    notes = excluded.notes,
                    source_url = excluded.source_url,
                    last_verified_at = excluded.last_verified_at,
                    license_name = excluded.license_name,
                    license_url = excluded.license_url,
                    updated_at = now()
                """,
                (
                    route_id,
                    pattern["pattern_key"],
                    pattern["service_name"],
                    pattern.get("frequency_minutes"),
                    pattern.get("departures_per_day"),
                    first_departure,
                    last_departure,
                    list(pattern.get("operating_days") or ["daily"]),
                    pattern.get("notes"),
                    pattern["source_url"],
                    date.fromisoformat(pattern["last_verified_at"]),
                    pattern["license_name"],
                    pattern["license_url"],
                ),
            )
            counts["service_patterns"] += 1

        for excursion in nearby_excursions:
            connection.execute(
                """
                insert into public.nearby_excursions (
                    hub_location_id, slug, name, description, themes,
                    distance_km, travel_time_mins, ideal_duration_hours,
                    best_season, source_url, last_verified_at,
                    license_name, license_url
                )
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (hub_location_id, slug) do update set
                    name = excluded.name,
                    description = excluded.description,
                    themes = excluded.themes,
                    distance_km = excluded.distance_km,
                    travel_time_mins = excluded.travel_time_mins,
                    ideal_duration_hours = excluded.ideal_duration_hours,
                    best_season = excluded.best_season,
                    source_url = excluded.source_url,
                    last_verified_at = excluded.last_verified_at,
                    license_name = excluded.license_name,
                    license_url = excluded.license_url,
                    updated_at = now()
                """,
                (
                    location_ids_by_slug[excursion["hub_slug"]],
                    excursion["slug"],
                    excursion["name"],
                    excursion.get("description"),
                    list(excursion.get("themes") or []),
                    excursion.get("distance_km"),
                    excursion.get("travel_time_mins"),
                    excursion.get("ideal_duration_hours"),
                    excursion.get("best_season"),
                    excursion["source_url"],
                    date.fromisoformat(excursion["last_verified_at"]),
                    excursion["license_name"],
                    excursion["license_url"],
                ),
            )
            counts["nearby_excursions"] += 1

        for city, name, hotel_type, cost_per_night in HOTELS:
            detail = hotel_details.get((location_slug_by_name[city], name))
            if detail is None:
                raise ValueError(f"Hotel {name} in {city} needs verified provenance details")
            connection.execute(
                """
                insert into public.hotels (
                    location_id, name, type, cost_per_night, currency,
                    price_checked_at, area, amenities, booking_note,
                    source_url, last_verified_at, license_name, license_url
                )
                values (%s, %s, %s, %s, 'INR', %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (location_id, name) do update set
                    type = excluded.type,
                    cost_per_night = excluded.cost_per_night,
                    currency = excluded.currency,
                    price_checked_at = excluded.price_checked_at,
                    area = excluded.area,
                    amenities = excluded.amenities,
                    booking_note = excluded.booking_note,
                    source_url = excluded.source_url,
                    last_verified_at = excluded.last_verified_at,
                    license_name = excluded.license_name,
                    license_url = excluded.license_url,
                    updated_at = now()
                """,
                (
                    location_ids[city],
                    name,
                    hotel_type,
                    cost_per_night,
                    price_date,
                    detail.get("area"),
                    list(detail.get("amenities") or []),
                    detail.get("booking_note"),
                    detail["source_url"],
                    date.fromisoformat(detail["last_verified_at"]),
                    detail["license_name"],
                    detail["license_url"],
                ),
            )
            counts["hotels"] += 1

        for city, name, cost, tags, duration_hours in ACTIVITIES:
            detail = activity_details.get((location_slug_by_name[city], name))
            if detail is None:
                raise ValueError(f"Activity {name} in {city} needs verified provenance details")
            connection.execute(
                """
                insert into public.activities (
                    location_id, name, cost, tags, duration_hours,
                    currency, price_checked_at, description, category,
                    opening_hours, closed_days, booking_note, source_url,
                    last_verified_at, license_name, license_url
                )
                values (%s, %s, %s, %s, %s, 'INR', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (location_id, name) do update set
                    cost = excluded.cost,
                    tags = excluded.tags,
                    duration_hours = excluded.duration_hours,
                    currency = excluded.currency,
                    price_checked_at = excluded.price_checked_at,
                    description = excluded.description,
                    category = excluded.category,
                    opening_hours = excluded.opening_hours,
                    closed_days = excluded.closed_days,
                    booking_note = excluded.booking_note,
                    source_url = excluded.source_url,
                    last_verified_at = excluded.last_verified_at,
                    license_name = excluded.license_name,
                    license_url = excluded.license_url,
                    updated_at = now()
                """,
                (
                    location_ids[city],
                    name,
                    cost,
                    list(tags),
                    duration_hours,
                    price_date,
                    detail.get("description"),
                    detail.get("category"),
                    detail.get("opening_hours"),
                    list(detail.get("closed_days") or []),
                    detail.get("booking_note"),
                    detail["source_url"],
                    date.fromisoformat(detail["last_verified_at"]),
                    detail["license_name"],
                    detail["license_url"],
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
        f"{result['images']} images, {result['service_patterns']} service patterns, "
        f"{result['nearby_excursions']} nearby excursions, "
        f"{result['public_trips']} demo trips "
        f"({result['public_trip_stops']} stops)."
    )
