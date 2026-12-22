"""Optional enrichment script: add cities from Wikipedia/geocoding into PostgreSQL.

Run this after applying the database migration and seeding the initial catalogue.
It is idempotent for the locations, hotels, activities and routes it manages.
"""

from __future__ import annotations

import time

import psycopg
import requests
from geopy.geocoders import Nominatim
from psycopg.rows import dict_row

from config import ConfigError, get_settings
from seed_db import slugify


USER_AGENT = "smart-trip-planner/0.1 (educational project)"
geolocator = Nominatim(user_agent=USER_AGENT)

CITIES = [
    # North
    {"city": "Delhi", "state": "Delhi", "food_cost": 1000},
    {"city": "Agra", "state": "Uttar Pradesh", "food_cost": 800},
    {"city": "Jaipur", "state": "Rajasthan", "food_cost": 900},
    {"city": "Shimla", "state": "Himachal Pradesh", "food_cost": 1200},
    # West
    {"city": "Goa", "state": "Goa", "food_cost": 1500},
    {"city": "Mumbai", "state": "Maharashtra", "food_cost": 1600},
    {"city": "Pune", "state": "Maharashtra", "food_cost": 1100},
    # South
    {"city": "Bangalore", "state": "Karnataka", "food_cost": 1200},
    {"city": "Mysore", "state": "Karnataka", "food_cost": 800},
    {"city": "Kochi", "state": "Kerala", "food_cost": 900},
    {"city": "Munnar", "state": "Kerala", "food_cost": 700},
]

NATIONAL_ROUTES = [
    # Golden Triangle
    ("Delhi", "Agra", "TRAIN", 500, 180),
    ("Agra", "Jaipur", "BUS", 600, 240),
    ("Jaipur", "Delhi", "ROAD", 800, 300),
    ("Delhi", "Shimla", "BUS", 1200, 600),
    # West Coast Connections
    ("Mumbai", "Pune", "ROAD", 400, 180),
    ("Mumbai", "Goa", "TRAIN", 1500, 600),
    ("Pune", "Goa", "BUS", 1200, 500),
    # South Connections
    ("Bangalore", "Mysore", "TRAIN", 300, 150),
    ("Mysore", "Kochi", "BUS", 1000, 480),
    ("Kochi", "Munnar", "ROAD", 400, 240),
    # Major Flight Hubs
    ("Delhi", "Mumbai", "FLIGHT", 4500, 130),
    ("Mumbai", "Bangalore", "FLIGHT", 3500, 110),
    ("Delhi", "Bangalore", "FLIGHT", 5500, 160),
    ("Hyderabad", "Bangalore", "FLIGHT", 3000, 90),
    ("Hyderabad", "Delhi", "FLIGHT", 4500, 140),
    ("Hyderabad", "Mumbai", "FLIGHT", 3800, 100),
    ("Chennai", "Bangalore", "TRAIN", 800, 360),
]


def scrape_wikipedia(city_name: str) -> str:
    """Fetch the first meaningful paragraph from a Wikipedia article."""
    print(f"Scraping Wikipedia for {city_name}...")
    try:
        response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "prop": "extracts",
                "exintro": 1,
                "explaintext": 1,
                "redirects": 1,
                "format": "json",
                "titles": city_name,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
        for page in pages.values():
            extract = (page.get("extract") or "").strip()
            if len(extract) > 100:
                return extract.split("\n")[0].strip()
    except (requests.RequestException, ValueError) as exc:
        print(f"Wikipedia lookup failed for {city_name}: {exc}")

    return f"{city_name} is a notable travel destination."


def get_coordinates(city_name: str) -> tuple[float, float]:
    """Get latitude/longitude for the map, caching through Nominatim's rate limit."""
    try:
        location = geolocator.geocode(city_name)
        if location:
            return float(location.latitude), float(location.longitude)
    except Exception as exc:  # geopy raises several service-specific errors
        print(f"Geocoding failed for {city_name}: {exc}")
    return 0.0, 0.0


def upsert_location(
    connection,
    city: str,
    state: str,
    food_cost: int,
    lat: float,
    lon: float,
    description: str,
) -> int:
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
        (city, slugify(city), state, lat, lon, food_cost, description),
    ).fetchone()
    return int(row["id"])


def upsert_hotels(connection, location_id: int, city: str) -> None:
    hotels = [
        (f"Budget Stay {city}", "Budget", 800),
        (f"Luxury Resort {city}", "Luxury", 4500),
    ]
    for name, hotel_type, cost in hotels:
        connection.execute(
            """
            insert into public.hotels (location_id, name, type, cost_per_night, currency)
            values (%s, %s, %s, %s, 'INR')
            on conflict (location_id, name) do update set
                type = excluded.type,
                cost_per_night = excluded.cost_per_night,
                updated_at = now()
            """,
            (location_id, name, hotel_type, cost),
        )


def upsert_activity(connection, location_id: int, city: str) -> None:
    connection.execute(
        """
        insert into public.activities (
            location_id, name, cost, tags, duration_hours, currency
        )
        values (%s, %s, 500, %s, 4, 'INR')
        on conflict (location_id, name) do update set
            cost = excluded.cost,
            tags = excluded.tags,
            duration_hours = excluded.duration_hours,
            updated_at = now()
        """,
        (location_id, f"City Sightseeing {city}", ["scenery", "historical"]),
    )


def upsert_route(
    connection,
    from_location_id: int,
    to_location_id: int,
    mode: str,
    cost: int,
    time_mins: int,
) -> None:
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
        (from_location_id, to_location_id, mode, cost, time_mins),
    )


def enrich_database(database_url: str) -> None:
    with psycopg.connect(
        database_url,
        prepare_threshold=None,
        row_factory=dict_row,
    ) as connection:
        for city in CITIES:
            name = city["city"]
            lat, lon = get_coordinates(name)
            description = scrape_wikipedia(name)
            time.sleep(1)  # Be polite to public APIs.

            location_id = upsert_location(
                connection,
                name,
                city["state"],
                city["food_cost"],
                lat,
                lon,
                description,
            )
            upsert_hotels(connection, location_id, name)
            upsert_activity(connection, location_id, name)

            hub_row = connection.execute(
                "select id from public.locations where slug = %s",
                (slugify("Hyderabad"),),
            ).fetchone()
            if hub_row:
                hub_id = int(hub_row["id"])
                upsert_route(connection, hub_id, location_id, "FLIGHT", 3500, 120)
                upsert_route(connection, location_id, hub_id, "FLIGHT", 3500, 120)
            else:
                print("Hyderabad is missing; run seed_db.py before adding flight links.")

            print(f"Added {name} to PostgreSQL.")

        existing = {
            row["name"]: int(row["id"])
            for row in connection.execute("select id, name from public.locations").fetchall()
        }
        for from_city, to_city, mode, cost, time_mins in NATIONAL_ROUTES:
            if from_city not in existing or to_city not in existing:
                print(f"Skipping route {from_city} -> {to_city}: city not seeded.")
                continue
            upsert_route(connection, existing[from_city], existing[to_city], mode, cost, time_mins)
            upsert_route(connection, existing[to_city], existing[from_city], mode, cost, time_mins)


if __name__ == "__main__":
    try:
        settings = get_settings()
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    enrich_database(settings.database_url)
    print("Pipeline execution complete.")
