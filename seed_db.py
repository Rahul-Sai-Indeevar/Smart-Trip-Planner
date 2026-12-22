"""Idempotently seed the PostgreSQL catalogue with demo data."""

from __future__ import annotations

import re
import unicodedata

import psycopg
from psycopg.rows import dict_row

from config import ConfigError, get_settings


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")


LOCATIONS = [
    {
        "name": "Hyderabad",
        "state": "Telangana",
        "lat": 17.385,
        "lon": 78.486,
        "food_cost": 800,
        "description": (
            "Hyderabad is the capital of Telangana, known as the City of Pearls. "
            "It is famous for its rich history, the iconic Charminar, and delicious Biryani. "
            "A perfect blend of traditional and modern IT culture."
        ),
    },
    {
        "name": "Chennai",
        "state": "Tamil Nadu",
        "lat": 13.082,
        "lon": 80.270,
        "food_cost": 700,
        "description": (
            "Chennai, on the Bay of Bengal, is the capital of Tamil Nadu. It is famous for "
            "Marina Beach, beautiful Hindu temples, and a vibrant surfing culture at Covelong."
        ),
    },
    {
        "name": "Ooty",
        "state": "Tamil Nadu",
        "lat": 11.410,
        "lon": 76.695,
        "food_cost": 600,
        "description": (
            "Ooty is a stunning hill station in the Nilgiri Hills. Known for its rolling tea "
            "gardens, colonial architecture, and the historic Nilgiri Mountain Railway."
        ),
    },
    {
        "name": "Port Blair",
        "state": "Andaman and Nicobar Islands",
        "lat": 11.623,
        "lon": 92.726,
        "food_cost": 1000,
        "description": (
            "Port Blair is the gateway to the Andaman and Nicobar Islands. It is a tropical "
            "paradise featuring the historic Cellular Jail, crystal clear waters, and "
            "world-class scuba diving at nearby islands."
        ),
    },
]

ROUTES = [
    ("Hyderabad", "Chennai", "FLIGHT", 4500, 90),
    ("Hyderabad", "Chennai", "TRAIN", 1200, 840),
    ("Chennai", "Ooty", "BUS", 800, 600),
    ("Chennai", "Port Blair", "FLIGHT", 7000, 150),
    ("Chennai", "Port Blair", "FERRY", 4000, 3600),
]

HOTELS = [
    ("Hyderabad", "Deccan Inn", "Budget", 900),
    ("Hyderabad", "Charminar Grand", "Luxury", 2800),
    ("Chennai", "Chennai Budget Stay", "Budget", 900),
    ("Chennai", "Marina Hotel", "Luxury", 2600),
    ("Ooty", "Backpacker Hostel Ooty", "Budget", 500),
    ("Ooty", "Tea Estate Resort", "Luxury", 5000),
    ("Port Blair", "SeaShell Resort", "Luxury", 8000),
    ("Port Blair", "Islander Guest House", "Budget", 1200),
]

ACTIVITIES = [
    (
        "Hyderabad",
        "Charminar Heritage Walk",
        ("historical", "culture"),
        200,
        2,
    ),
    (
        "Hyderabad",
        "Hussain Sagar Lake Walk",
        ("scenery", "relaxation"),
        0,
        2,
    ),
    (
        "Port Blair",
        "Havelock Scuba Diving",
        ("adventure", "water"),
        3500,
        3,
    ),
    (
        "Port Blair",
        "Cellular Jail Tour",
        ("historical", "culture"),
        50,
        2,
    ),
    (
        "Port Blair",
        "Radhanagar Beach Sunset",
        ("scenery", "relaxation"),
        0,
        2,
    ),
    (
        "Ooty",
        "Botanical Gardens",
        ("scenery", "nature"),
        40,
        2,
    ),
    (
        "Ooty",
        "Nilgiri Mountain Railway",
        ("scenery", "historical"),
        300,
        4,
    ),
    (
        "Chennai",
        "Surfing at Covelong",
        ("adventure", "water"),
        1500,
        2,
    ),
    (
        "Chennai",
        "Marina Beach Walk",
        ("relaxation",),
        0,
        2,
    ),
]


def seed_database(database_url: str) -> dict[str, int]:
    """Upsert demo rows without deleting existing data. Returns row counts."""
    counts = {"locations": 0, "routes": 0, "hotels": 0, "activities": 0}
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
                    avg_food_cost_per_day, description, currency
                )
                values (%s, %s, %s, %s, %s, %s, %s, 'INR')
                on conflict (slug) do update set
                    name = excluded.name,
                    state = excluded.state,
                    lat = excluded.lat,
                    lon = excluded.lon,
                    avg_food_cost_per_day = excluded.avg_food_cost_per_day,
                    description = excluded.description,
                    updated_at = now()
                returning id
                """,
                (
                    location["name"],
                    slugify(location["name"]),
                    location["state"],
                    location["lat"],
                    location["lon"],
                    location["food_cost"],
                    location["description"],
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
                        cost, time_mins, currency
                    )
                    values (%s, %s, %s, '', %s, %s, 'INR')
                    on conflict (from_location_id, to_location_id, mode, provider)
                    do update set
                        cost = excluded.cost,
                        time_mins = excluded.time_mins,
                        updated_at = now()
                    """,
                    (
                        location_ids[origin],
                        location_ids[destination],
                        mode,
                        cost,
                        time_mins,
                    ),
                )
                counts["routes"] += 1

        for city, name, hotel_type, cost_per_night in HOTELS:
            connection.execute(
                """
                insert into public.hotels (
                    location_id, name, type, cost_per_night, currency
                )
                values (%s, %s, %s, %s, 'INR')
                on conflict (location_id, name) do update set
                    type = excluded.type,
                    cost_per_night = excluded.cost_per_night,
                    updated_at = now()
                """,
                (location_ids[city], name, hotel_type, cost_per_night),
            )
            counts["hotels"] += 1

        for city, name, tags, cost, duration_hours in ACTIVITIES:
            connection.execute(
                """
                insert into public.activities (
                    location_id, name, cost, tags, duration_hours, currency
                )
                values (%s, %s, %s, %s, %s, 'INR')
                on conflict (location_id, name) do update set
                    cost = excluded.cost,
                    tags = excluded.tags,
                    duration_hours = excluded.duration_hours,
                    updated_at = now()
                """,
                (
                    location_ids[city],
                    name,
                    cost,
                    list(tags),
                    duration_hours,
                ),
            )
            counts["activities"] += 1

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
        f"{result['hotels']} hotels, {result['activities']} activities."
    )
