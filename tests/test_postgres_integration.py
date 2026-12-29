"""Opt-in integration tests against the hosted Supabase PostgreSQL project.

Enable with:

    RUN_DATABASE_INTEGRATION_TESTS=1 python -m pytest tests/test_postgres_integration.py

All transactional writes are explicitly rolled back except the ingestion CLI
commit check, which deletes its temporary row in a finally block. The
catalogue checks are read-only. Normal unit-test runs skip this module so CI
without database secrets still passes.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import date

import psycopg
import pytest
from psycopg.rows import dict_row

from config import get_settings
from planner.repository import PostgresPlanningRepository
from scripts.ingest_catalogue import run_ingestion

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DATABASE_INTEGRATION_TESTS") != "1",
    reason="set RUN_DATABASE_INTEGRATION_TESTS=1 to run hosted PostgreSQL integration tests",
)


def _database_url() -> str:
    return os.getenv("DATABASE_URL") or get_settings().database_url


def _insert_temp_users(cursor, owner_id: uuid.UUID, other_id: uuid.UUID) -> None:
    for user_id in (owner_id, other_id):
        email = f"stp.integration.{user_id.hex[:12]}@example.test"
        cursor.execute(
            """
            insert into auth.users (
              instance_id, id, aud, role, email, encrypted_password,
              email_confirmed_at, raw_app_meta_data, raw_user_meta_data,
              created_at, updated_at, confirmation_token, email_change,
              email_change_token_new, recovery_token
            )
            values (
              '00000000-0000-0000-0000-000000000000', %s, 'authenticated',
              'authenticated', %s, extensions.crypt('integration-only', extensions.gen_salt('bf')),
              now(), '{"provider":"email","providers":["email"]}'::jsonb,
              '{}'::jsonb, now(), now(), '', '', '', ''
            )
            """,
            (user_id, email),
        )
        cursor.execute(
            """
            insert into auth.identities (
              id, user_id, identity_data, provider, provider_id,
              last_sign_in_at, created_at, updated_at
            )
            values (
              %s, %s,
              jsonb_build_object(
                'sub', %s::text, 'email', %s::text,
                'email_verified', true, 'phone_verified', false
              ),
              'email', %s::text, now(), now(), now()
            )
            """,
            (uuid.uuid4(), user_id, user_id, email, user_id),
        )


def _set_claims(cursor, claims: dict[str, str], *, role: str) -> None:
    cursor.execute(
        """
        select
          set_config('request.jwt.claims', %s, true),
          set_config('request.jwt.claim.sub', %s, true),
          set_config('request.jwt.claim.role', %s, true)
        """,
        (json.dumps(claims), claims.get("sub", ""), role),
    )


def test_live_catalogue_snapshot_schema_indexes_and_policies():
    database_url = _database_url()
    repo = PostgresPlanningRepository(database_url)

    data = repo.load_snapshot()
    assert len(data.locations) >= 83
    assert sum(len(location.hotels) for location in data.locations.values()) >= 60
    assert sum(len(location.activities) for location in data.locations.values()) >= 120
    assert sum(len(edges) for edges in data.adjacency.values()) >= 298

    cards = repo.list_location_cards()
    assert any(
        card.name == "Chennai"
        and card.primary_image
        and card.region == "South India"
        and "heritage" in card.themes
        and card.coverage_level == "full"
        and card.ideal_days == 3
        and card.last_verified_at is not None
        for card in cards
    )
    page_items, page_total = repo.browse_catalogue_locations(
        q="Chennai", page=1, page_size=5
    )
    assert page_total >= 1 and 0 < len(page_items) <= 5
    chennai_summary = next((item for item in page_items if item.name == "Chennai"), None)
    assert chennai_summary is not None
    assert chennai_summary.source_url and chennai_summary.source_url.startswith("https://")
    assert chennai_summary.last_verified_at is not None
    assert chennai_summary.themes and chennai_summary.region == "South India"
    search_items, _ = repo.browse_catalogue_locations(
        q="temple", page=1, page_size=50
    )
    assert 0 < len(search_items) <= 50

    suggestions = repo.list_catalogue_suggestions(q="ch", limit=5)
    assert 0 < len(suggestions) <= 5
    assert suggestions[0].name == "Chandigarh"
    assert {"Chandigarh", "Chennai"} <= {item.name for item in suggestions}
    assert all(item.source_url for item in suggestions)
    blank_suggestions = repo.list_catalogue_suggestions(q=None, limit=3)
    assert [item.name.casefold() for item in blank_suggestions] == sorted(
        item.name.casefold() for item in blank_suggestions
    )

    facets = repo.get_catalogue_facets()
    assert facets["total"] >= 25
    assert "South India" in facets["regions"]
    assert "heritage" in facets["themes"]
    assert facets["seasons"]
    assert {"budget", "midrange", "premium"} <= set(facets["budget_tiers"])

    map_items, map_total = repo.list_catalogue_map_markers(
        min_lat=8.0, max_lat=14.5, min_lon=76.0, max_lon=81.0, limit=2
    )
    assert map_total >= len(map_items) == 2
    assert all(
        item.lat is not None
        and item.lon is not None
        and 8.0 <= item.lat <= 14.5
        and 76.0 <= item.lon <= 81.0
        for item in map_items
    )
    nearest = repo.nearest_catalogue_location(lat=13.0827, lon=80.2707)
    assert nearest is not None and nearest.name == "Chennai"

    details = repo.get_location_details("Chennai")
    assert details is not None and details.description and details.images
    assert details.region == "South India" and "heritage" in details.themes
    assert details.best_season and details.ideal_days == 3 and details.budget_tier == "midrange"
    assert len(details.hotels) >= 2 and all(
        hotel.area and hotel.license_name and hotel.license_url
        for hotel in details.hotels
    )
    assert len(details.activities) >= 4 and all(
        activity.description and activity.license_name and activity.license_url
        for activity in details.activities
    )
    assert len(details.nearby_excursions) >= 2
    assert all(
        excursion.source_url
        and excursion.license_name
        and excursion.license_url
        for excursion in details.nearby_excursions
    )
    assert details.license_name and details.license_url

    amritsar = repo.get_location_details("Amritsar")
    assert amritsar is not None
    assert amritsar.coverage_level == "full"
    assert amritsar.details_limited is False
    assert amritsar.description and amritsar.source_url and amritsar.last_verified_at
    assert amritsar.license_name == "CC BY-SA 4.0"
    assert amritsar.license_url == "https://creativecommons.org/licenses/by-sa/4.0/"
    assert amritsar.best_season == "October–March"
    assert amritsar.ideal_days == 2
    assert amritsar.budget_tier == "midrange"
    assert amritsar.avg_food_cost_per_day == 850
    assert len(amritsar.images) >= 2
    assert len(amritsar.highlights) == 3
    assert all(
        highlight.name
        and highlight.description
        and highlight.category
        and highlight.source_url.startswith("https://en.wikipedia.org/wiki/")
        for highlight in amritsar.highlights
    )
    assert len(amritsar.hotels) == 2
    assert len(amritsar.activities) == 4
    assert len(amritsar.nearby_excursions) == 2
    rishikesh = repo.get_location_details("Rishikesh")
    assert rishikesh is not None and rishikesh.coverage_level == "full"
    assert any(
        highlight.name == "Lakshman Jhula"
        and "check local access restrictions" in highlight.description
        for highlight in rishikesh.highlights
    )
    amritsar_items, amritsar_total = repo.browse_catalogue_locations(
        q="Amritsar", page=1, page_size=5
    )
    assert amritsar_total >= 1
    assert any(
        item.name == "Amritsar" and item.avg_food_cost_per_day == 850
        for item in amritsar_items
    )

    recommendations = repo.get_catalogue_recommendations(slug="delhi", limit=4)
    assert recommendations is not None
    assert recommendations.location.name == "Delhi"
    assert recommendations.location.avg_food_cost_per_day == 1100
    assert any(item.location.name == "Agra" for item in recommendations.nearby)
    assert all(
        item.distance_km is not None and item.distance_km > 0
        for item in recommendations.nearby
    )
    assert recommendations.similar
    assert all(
        item.shared_themes or item.shared_activity_tags
        for item in recommendations.similar
    )
    assert repo.get_catalogue_recommendations(slug="atlantis", limit=4) is None

    chandigarh = repo.get_location_details("Chandigarh")
    assert chandigarh is not None
    assert chandigarh.coverage_level == "standard"
    assert chandigarh.details_limited is True
    assert chandigarh.best_season == "October–March"
    assert chandigarh.ideal_days == 2
    assert chandigarh.budget_tier == "midrange"
    assert chandigarh.avg_food_cost_per_day == 950
    assert chandigarh.last_verified_at == date(2026, 12, 29)
    assert not chandigarh.hotels
    assert not chandigarh.activities
    assert not chandigarh.nearby_excursions

    patterns = repo.list_service_patterns()
    assert len(patterns) >= 100
    assert all(
        pattern.source_url.startswith("https://")
        and pattern.last_verified_at is not None
        and pattern.notes
        and "Indicative planning window only" in pattern.notes
        and pattern.license_name
        and pattern.license_url
        for pattern in patterns
    )
    assert any(
        pattern.from_city == "Bengaluru"
        and pattern.to_city == "Hampi"
        and pattern.mode.value == "TRAIN"
        and pattern.frequency_minutes
        and pattern.first_departure
        and pattern.last_departure
        for pattern in patterns
    )
    hampi_patterns = repo.list_service_patterns(
        from_city="Bengaluru", to_city="Hampi", mode="TRAIN"
    )
    assert len(hampi_patterns) >= 1
    assert all(
        pattern.from_city == "Bengaluru"
        and pattern.to_city == "Hampi"
        and pattern.mode.value == "TRAIN"
        for pattern in hampi_patterns
    )

    hampi_details = repo.get_location_details("Hampi")
    assert hampi_details is not None
    assert hampi_details.region == "South India"
    assert hampi_details.ideal_days == 3
    assert len(hampi_details.images) >= 2
    assert len(hampi_details.hotels) >= 2
    assert len(hampi_details.activities) >= 4
    assert len(hampi_details.nearby_excursions) >= 2
    trips = repo.list_public_trips()
    assert len(trips) >= 6 and all(trip.stops for trip in trips)

    with psycopg.connect(
        database_url, connect_timeout=15, row_factory=dict_row, prepare_threshold=None
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select c.relname, c.relrowsecurity
                from pg_class as c
                join pg_namespace as n on n.oid = c.relnamespace
                where n.nspname = 'public' and c.relname = any(%s)
                """,
                (
                    [
                        "locations",
                        "transport_routes",
                        "hotels",
                        "activities",
                        "location_images",
                        "public_trips",
                        "public_trip_stops",
                        "saved_trips",
                        "service_patterns",
                        "nearby_excursions",
                    ],
                ),
            )
            rls = {row["relname"]: row["relrowsecurity"] for row in cursor.fetchall()}
            assert len(rls) == 10
            assert all(rls.values())

            cursor.execute(
                """
                select tablename, policyname
                from pg_policies
                where schemaname = 'public'
                """
            )
            policies = {(row["tablename"], row["policyname"]) for row in cursor.fetchall()}
            assert ("saved_trips", "Owners can read saved trips") in policies
            assert ("saved_trips", "Owners can insert saved trips") in policies
            assert ("saved_trips", "Owners can update saved trips") in policies
            assert ("saved_trips", "Owners can delete saved trips") in policies
            assert ("saved_trips", "Public can read shared trips") in policies
            assert ("locations", "Public can read locations") in policies
            assert ("service_patterns", "Public can read service patterns") in policies
            assert ("nearby_excursions", "Public can read nearby excursions") in policies

            cursor.execute(
                """
                select indexname
                from pg_indexes
                where schemaname = 'public'
                """
            )
            indexes = {row["indexname"] for row in cursor.fetchall()}
            assert {
                "locations_name_ci_unique",
                "locations_nearest_hub_idx",
                "transport_routes_to_idx",
                "location_images_one_primary_idx",
                "saved_trips_user_created_idx",
                "service_patterns_route_pattern_unique",
                "nearby_excursions_hub_slug_unique",
                "locations_search_vector_idx",
                "locations_region_lower_idx",
                "locations_budget_tier_lower_idx",
                "locations_best_season_lower_idx",
                "locations_ideal_days_idx",
                "locations_themes_gin_idx",
                "locations_coordinates_idx",
            } <= indexes
            assert not {
                "transport_routes_from_idx",
                "hotels_location_idx",
                "activities_location_idx",
                "activities_tags_idx",
                "location_images_location_idx",
                "public_trips_published_idx",
                "public_trip_stops_trip_idx",
                "saved_trips_public_idx",
            } & indexes

            cursor.execute(
                """
                select c.reloptions,
                       pg_get_viewdef(c.oid, true) as view_definition
                from pg_class as c
                join pg_namespace as n on n.oid = c.relnamespace
                where n.nspname = 'public'
                  and c.relname = 'shared_trips'
                  and c.relkind = 'v'
                """
            )
            view = cursor.fetchone()
            assert view is not None
            assert "security_invoker=true" in (view["reloptions"] or [])
            definition = view["view_definition"].lower()
            assert "where is_public" in definition
            assert "user_id" not in definition.split("from", 1)[0]

            cursor.execute(
                """
                select
                  count(*) as standard_count,
                  count(*) filter (
                    where jsonb_array_length(l.highlights) = 3
                      and jsonb_array_length(l.highlights) > 0
                  ) as with_highlights,
                  count(*) filter (
                    where exists (
                      select 1 from public.location_images as li
                      where li.location_id = l.id
                    )
                  ) as with_images,
                  count(*) filter (
                    where l.best_season is not null
                      and l.ideal_days is not null
                      and l.budget_tier is not null
                      and l.avg_food_cost_per_day is not null
                  ) as with_metadata
                from public.locations as l
                where l.coverage_level = 'standard'
                """
            )
            standard_content = cursor.fetchone()
            assert standard_content["standard_count"] >= 53
            assert standard_content["with_highlights"] >= 53
            assert standard_content["with_images"] >= 53
            assert standard_content["with_metadata"] >= 53
            cursor.execute(
                """
                select count(*) as full_count
                from public.locations
                where coverage_level = 'full'
                  and avg_food_cost_per_day is not null
                """
            )
            assert cursor.fetchone()["full_count"] >= 30
            cursor.execute(
                "select count(*) as count from public.location_images"
            )
            assert cursor.fetchone()["count"] >= 166
            cursor.execute(
                """
                select pg_get_constraintdef(oid) as definition
                from pg_constraint
                where conname = 'locations_highlights_valid'
                """
            )
            highlights_constraint = cursor.fetchone()
            assert highlights_constraint is not None
            assert "jsonb_array_length" in highlights_constraint["definition"]
            assert "<= 6" in highlights_constraint["definition"]

            cursor.execute(
                """
                select
                  has_column_privilege('anon', 'public.saved_trips', 'id', 'SELECT') as anon_id,
                  has_column_privilege('anon', 'public.saved_trips', 'user_id', 'SELECT') as anon_user_id,
                  has_column_privilege('authenticated', 'public.saved_trips', 'title', 'SELECT') as auth_title,
                  has_column_privilege('authenticated', 'public.saved_trips', 'user_id', 'SELECT') as auth_user_id
                """
            )
            grants = cursor.fetchone()
            assert grants["anon_id"] and grants["auth_title"]
            assert not grants["anon_user_id"] and not grants["auth_user_id"]

            cursor.execute(
                """
                select
                  has_table_privilege('anon', 'public.service_patterns', 'SELECT') as anon_sp_select,
                  has_table_privilege('anon', 'public.service_patterns', 'INSERT') as anon_sp_insert,
                  has_table_privilege('authenticated', 'public.service_patterns', 'SELECT') as auth_sp_select,
                  has_table_privilege('authenticated', 'public.service_patterns', 'UPDATE') as auth_sp_update,
                  has_table_privilege('anon', 'public.nearby_excursions', 'SELECT') as anon_ne_select,
                  has_table_privilege('anon', 'public.nearby_excursions', 'DELETE') as anon_ne_delete,
                  has_table_privilege('authenticated', 'public.nearby_excursions', 'SELECT') as auth_ne_select,
                  has_table_privilege('authenticated', 'public.nearby_excursions', 'INSERT') as auth_ne_insert
                """
            )
            depth_grants = cursor.fetchone()
            assert depth_grants["anon_sp_select"] and depth_grants["auth_sp_select"]
            assert depth_grants["anon_ne_select"] and depth_grants["auth_ne_select"]
            assert not depth_grants["anon_sp_insert"]
            assert not depth_grants["auth_sp_update"]
            assert not depth_grants["anon_ne_delete"]
            assert not depth_grants["auth_ne_insert"]

            cursor.execute(
                "select to_regprocedure('public.rls_auto_enable()') is not null as present"
            )
            if cursor.fetchone()["present"]:
                cursor.execute(
                    """
                    select
                      has_function_privilege('anon', 'public.rls_auto_enable()', 'EXECUTE') as anon_exec,
                      has_function_privilege('authenticated', 'public.rls_auto_enable()', 'EXECUTE') as auth_exec
                    """
                )
                function_grants = cursor.fetchone()
                assert not function_grants["anon_exec"]
                assert not function_grants["auth_exec"]

            search_signature = (
                "public.location_search_vector("
                "text,text,text,text,text,text,text,text[])"
            )
            cursor.execute(
                """
                select
                  has_function_privilege('anon', %s, 'EXECUTE') as anon_exec,
                  has_function_privilege('authenticated', %s, 'EXECUTE') as auth_exec,
                  has_function_privilege('service_role', %s, 'EXECUTE') as service_exec
                """,
                (search_signature, search_signature, search_signature),
            )
            search_grants = cursor.fetchone()
            assert not search_grants["anon_exec"]
            assert not search_grants["auth_exec"]
            assert search_grants["service_exec"]
            cursor.execute(
                """
                select p.proconfig
                from pg_proc as p
                join pg_namespace as n on n.oid = p.pronamespace
                where n.nspname = 'public'
                  and p.proname = 'location_search_vector'
                """
            )
            search_function = cursor.fetchone()
            assert search_function is not None
            assert "search_path=" in " ".join(search_function["proconfig"] or [])

            guard_signatures = (
                "public.enforce_full_coverage_for_details()",
                "public.guard_coverage_downgrade()",
            )
            for signature in guard_signatures:
                cursor.execute(
                    """
                    select
                      has_function_privilege('anon', %s, 'EXECUTE') as anon_exec,
                      has_function_privilege('authenticated', %s, 'EXECUTE') as auth_exec
                    """,
                    (signature, signature),
                )
                guard_grants = cursor.fetchone()
                assert not guard_grants["anon_exec"]
                assert not guard_grants["auth_exec"]

            cursor.execute(
                """
                select p.proname, p.proconfig
                from pg_proc as p
                join pg_namespace as n on n.oid = p.pronamespace
                where n.nspname = 'public'
                  and p.proname in (
                    'enforce_full_coverage_for_details',
                    'guard_coverage_downgrade'
                  )
                """
            )
            guard_functions = {row["proname"]: row for row in cursor.fetchall()}
            assert set(guard_functions) == {
                "enforce_full_coverage_for_details",
                "guard_coverage_downgrade",
            }
            assert all(
                "search_path=" in " ".join(row["proconfig"] or [])
                for row in guard_functions.values()
            )


def test_live_saved_trips_owner_rls_and_shared_view_rollback():
    database_url = _database_url()
    owner_id = uuid.uuid4()
    other_id = uuid.uuid4()
    connection = psycopg.connect(
        database_url,
        connect_timeout=15,
        row_factory=dict_row,
        prepare_threshold=None,
    )
    try:
        with connection.cursor() as cursor:
            _insert_temp_users(cursor, owner_id, other_id)
            cursor.execute(
                """
                insert into public.saved_trips (
                  user_id, title, request, plan, selected_option_id
                )
                values (%s, %s, %s::jsonb, %s::jsonb, %s)
                returning id, share_token
                """,
                (
                    owner_id,
                    "Integration owner trip",
                    json.dumps({"source": "Hyderabad", "destinations": ["Chennai"]}),
                    json.dumps({"options": [{"id": "cheapest"}]}),
                    "cheapest",
                ),
            )
            row = cursor.fetchone()
            assert row is not None
            trip_id = row["id"]
            share_token = row["share_token"]

            cursor.execute("set local role authenticated")
            _set_claims(
                cursor,
                {"sub": str(owner_id), "role": "authenticated"},
                role="authenticated",
            )
            cursor.execute("select count(*) as count from public.saved_trips")
            assert cursor.fetchone()["count"] == 1
            with pytest.raises(psycopg.Error):
                with connection.transaction():
                    cursor.execute("select user_id from public.saved_trips limit 1")
            cursor.execute(
                "update public.saved_trips set title = %s where id = %s returning title",
                ("Owner renamed trip", trip_id),
            )
            assert cursor.fetchone()["title"] == "Owner renamed trip"

            with pytest.raises(psycopg.Error):
                with connection.transaction():
                    cursor.execute(
                        """
                        insert into public.saved_trips (
                          user_id, title, request, plan
                        )
                        values (%s, 'Spoofed trip', '{}'::jsonb, '{}'::jsonb)
                        """,
                        (other_id,),
                    )

            _set_claims(
                cursor,
                {"sub": str(other_id), "role": "authenticated"},
                role="authenticated",
            )
            cursor.execute("select count(*) as count from public.saved_trips")
            assert cursor.fetchone()["count"] == 0
            cursor.execute(
                "update public.saved_trips set title = 'Hijacked' where id = %s",
                (trip_id,),
            )
            assert cursor.rowcount == 0
            cursor.execute("delete from public.saved_trips where id = %s", (trip_id,))
            assert cursor.rowcount == 0

            cursor.execute("reset role")
            cursor.execute(
                "update public.saved_trips set is_public = true where id = %s",
                (trip_id,),
            )
            cursor.execute("set local role anon")
            _set_claims(cursor, {"role": "anon"}, role="anon")
            cursor.execute(
                "select * from public.shared_trips where share_token = %s",
                (share_token,),
            )
            shared = cursor.fetchone()
            assert shared is not None and shared["id"] == trip_id
            assert "user_id" not in shared
            cursor.execute(
                "select id from public.saved_trips where id = %s", (trip_id,)
            )
            assert cursor.fetchone()["id"] == trip_id
            with pytest.raises(psycopg.Error):
                with connection.transaction():
                    cursor.execute("select user_id from public.saved_trips limit 1")

            cursor.execute("reset role")
            cursor.execute("set local role authenticated")
            _set_claims(
                cursor,
                {"sub": str(other_id), "role": "authenticated"},
                role="authenticated",
            )
            cursor.execute(
                "select * from public.shared_trips where share_token = %s",
                (share_token,),
            )
            shared_other = cursor.fetchone()
            assert shared_other is not None and shared_other["id"] == trip_id
            assert "user_id" not in shared_other
            cursor.execute(
                "update public.saved_trips set title = 'Hijacked' where id = %s",
                (trip_id,),
            )
            assert cursor.rowcount == 0
    finally:
        connection.rollback()
        connection.close()


def test_live_catalogue_depth_rows_triggers_and_read_only_grants_rollback():
    database_url = _database_url()
    connection = psycopg.connect(
        database_url,
        connect_timeout=15,
        row_factory=dict_row,
        prepare_threshold=None,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("select id from public.locations where slug = 'chennai'")
            hub_row = cursor.fetchone()
            assert hub_row is not None
            hub_id = hub_row["id"]
            cursor.execute("select id from public.transport_routes order by id limit 1")
            route_row = cursor.fetchone()
            assert route_row is not None
            route_id = route_row["id"]

            cursor.execute(
                """
                insert into public.service_patterns (
                    route_id, pattern_key, service_name, departures_per_day,
                    first_departure, last_departure, operating_days, notes,
                    source_url, last_verified_at, license_name, license_url,
                    updated_at
                )
                values (
                    %s, 'integration-daily', 'Integration Express', 2,
                    '07:00', '19:00', array['daily'],
                    'Indicative planning window only (integration fixture).',
                    'https://example.test/service-pattern', '2026-12-23',
                    'CC BY-SA 4.0',
                    'https://creativecommons.org/licenses/by-sa/4.0/',
                    '2000-01-01T00:00:00Z'
                )
                returning id, updated_at
                """,
                (route_id,),
            )
            pattern = cursor.fetchone()
            assert pattern is not None and pattern["updated_at"].year == 2000
            cursor.execute(
                """
                update public.service_patterns
                set service_name = 'Integration Express Updated'
                where id = %s
                returning updated_at
                """,
                (pattern["id"],),
            )
            updated_pattern = cursor.fetchone()
            assert updated_pattern is not None and updated_pattern["updated_at"].year > 2000

            cursor.execute(
                """
                insert into public.nearby_excursions (
                    hub_location_id, slug, name, description, themes,
                    distance_km, travel_time_mins, ideal_duration_hours,
                    best_season, source_url, last_verified_at,
                    license_name, license_url, updated_at
                )
                values (
                    %s, 'integration-excursion', 'Integration Excursion',
                    'Rolled back integration fixture description.',
                    array['heritage'], 12.5, 45, 3.5, 'October–March',
                    'https://example.test/nearby-excursion', '2026-12-23',
                    'CC BY-SA 4.0',
                    'https://creativecommons.org/licenses/by-sa/4.0/',
                    '2000-01-01T00:00:00Z'
                )
                returning id, updated_at
                """,
                (hub_id,),
            )
            excursion = cursor.fetchone()
            assert excursion is not None and excursion["updated_at"].year == 2000
            cursor.execute(
                """
                update public.nearby_excursions
                set name = 'Integration Excursion Updated'
                where id = %s
                returning updated_at
                """,
                (excursion["id"],),
            )
            updated_excursion = cursor.fetchone()
            assert updated_excursion is not None and updated_excursion["updated_at"].year > 2000

            cursor.execute("set local role anon")
            _set_claims(cursor, {"role": "anon"}, role="anon")
            cursor.execute(
                "select count(*) as count from public.service_patterns where id = %s",
                (pattern["id"],),
            )
            assert cursor.fetchone()["count"] == 1
            cursor.execute(
                "select count(*) as count from public.nearby_excursions where id = %s",
                (excursion["id"],),
            )
            assert cursor.fetchone()["count"] == 1
            with pytest.raises(psycopg.Error):
                with connection.transaction():
                    cursor.execute(
                        """
                        insert into public.nearby_excursions (
                            hub_location_id, slug, name, source_url,
                            last_verified_at, license_name, license_url
                        )
                        values (
                            %s, 'anon-write', 'Anon Write',
                            'https://example.test/anon-write', '2026-12-23',
                            'CC BY-SA 4.0',
                            'https://creativecommons.org/licenses/by-sa/4.0/'
                        )
                        """,
                        (hub_id,),
                    )
    finally:
        connection.rollback()
        connection.close()


def test_live_coverage_tier_guards_and_full_only_details_rollback():
    database_url = _database_url()
    connection = psycopg.connect(
        database_url,
        connect_timeout=15,
        row_factory=dict_row,
        prepare_threshold=None,
    )
    suffix = uuid.uuid4().hex[:10]
    full_slug = f"it-tier-full-{suffix}"
    basic_slug = f"it-tier-basic-{suffix}"
    verified = date.today().isoformat()
    try:
        with connection.transaction(force_rollback=True):
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    insert into public.locations (
                        name, slug, state, lat, lon, description, region, themes,
                        coverage_level, best_season, ideal_days, budget_tier,
                        source_url, license_name, license_url, last_verified_at
                    )
                    values (
                        %s, %s, 'Rajasthan', 26.9, 75.8, %s, 'North India',
                        array['heritage'], 'full', 'October–March', 2, 'midrange',
                        %s, 'CC BY-SA 4.0',
                        'https://creativecommons.org/licenses/by-sa/4.0/', %s
                    )
                    returning id
                    """,
                    (
                        f"Integration Full {suffix}",
                        full_slug,
                        "Rolled back full coverage destination for trigger checks.",
                        f"https://example.test/tier/{full_slug}",
                        verified,
                    ),
                )
                full_id = cursor.fetchone()["id"]

                cursor.execute(
                    """
                    insert into public.locations (
                        name, slug, state, lat, lon, description, region, themes,
                        coverage_level, source_url, license_name, license_url,
                        last_verified_at
                    )
                    values (
                        %s, %s, 'Rajasthan', 27.1, 75.9, %s, null, '{}',
                        'basic', %s, 'CC BY-SA 4.0',
                        'https://creativecommons.org/licenses/by-sa/4.0/', %s
                    )
                    returning id
                    """,
                    (
                        f"Integration Basic {suffix}",
                        basic_slug,
                        "Rolled back basic coverage destination for trigger checks.",
                        f"https://example.test/tier/{basic_slug}",
                        verified,
                    ),
                )
                basic_id = cursor.fetchone()["id"]

                cursor.execute(
                    """
                    insert into public.hotels (
                        location_id, name, type, cost_per_night, area, amenities,
                        booking_note, source_url, license_name, license_url,
                        last_verified_at
                    )
                    values (
                        %s, 'Integration Tier Stay', 'Test stay', 2500, 'Old City',
                        array['Wi-Fi'], 'Rolled back integration hotel.',
                        'https://example.test/tier/hotel', 'CC BY-SA 4.0',
                        'https://creativecommons.org/licenses/by-sa/4.0/', %s
                    )
                    returning id
                    """,
                    (full_id, verified),
                )
                assert cursor.fetchone() is not None

                with pytest.raises(psycopg.Error) as downgrade_error:
                    with connection.transaction():
                        cursor.execute(
                            """
                            update public.locations
                            set coverage_level = 'standard'
                            where id = %s
                            """,
                            (full_id,),
                        )
                assert downgrade_error.value.sqlstate == "23514"

                deep_inserts = (
                    (
                        """
                        insert into public.hotels (
                            location_id, name, type, source_url, license_name,
                            license_url, last_verified_at
                        )
                        values (
                            %s, 'Blocked Basic Stay', 'Test stay', %s, 'CC BY-SA 4.0',
                            'https://creativecommons.org/licenses/by-sa/4.0/', %s
                        )
                        """,
                        (basic_id, "https://example.test/tier/blocked-hotel", verified),
                    ),
                    (
                        """
                        insert into public.activities (
                            location_id, name, cost, tags, duration_hours,
                            source_url, license_name, license_url, last_verified_at
                        )
                        values (
                            %s, 'Blocked Basic Activity', 100, array['heritage'], 2,
                            %s, 'CC BY-SA 4.0',
                            'https://creativecommons.org/licenses/by-sa/4.0/', %s
                        )
                        """,
                        (
                            basic_id,
                            "https://example.test/tier/blocked-activity",
                            verified,
                        ),
                    ),
                    (
                        """
                        insert into public.nearby_excursions (
                            hub_location_id, slug, name, source_url, license_name,
                            license_url, last_verified_at
                        )
                        values (
                            %s, %s, 'Blocked Basic Excursion', %s, 'CC BY-SA 4.0',
                            'https://creativecommons.org/licenses/by-sa/4.0/', %s
                        )
                        """,
                        (
                            basic_id,
                            f"it-blocked-excursion-{suffix}",
                            "https://example.test/tier/blocked-excursion",
                            verified,
                        ),
                    ),
                )
                for sql, params in deep_inserts:
                    with pytest.raises(psycopg.Error) as blocked:
                        with connection.transaction():
                            cursor.execute(sql, params)
                    assert blocked.value.sqlstate == "23514"

                oversized_highlights = json.dumps(
                    [
                        {
                            "name": f"Highlight {index}",
                            "category": "heritage",
                            "description": "Rolled back highlight used for constraint validation.",
                            "source_url": f"https://example.test/tier/highlight-{index}",
                        }
                        for index in range(7)
                    ]
                )
                with pytest.raises(psycopg.Error) as highlights_error:
                    with connection.transaction():
                        cursor.execute(
                            "update public.locations set highlights = %s::jsonb where id = %s",
                            (oversized_highlights, basic_id),
                        )
                assert highlights_error.value.sqlstate == "23514"

        with connection.cursor() as cursor:
            cursor.execute(
                """
                select count(*) as count
                from public.locations
                where slug = any(%s)
                """,
                ([full_slug, basic_slug],),
            )
            assert cursor.fetchone()["count"] == 0
    finally:
        connection.rollback()
        connection.close()


def test_live_chunked_ingestion_apply_is_idempotent_and_rolls_back(tmp_path):
    database_url = _database_url()
    verified = date.today().isoformat()
    suffix = uuid.uuid4().hex[:8]
    full_slug = f"it-ingest-full-{suffix}"
    standard_slug = f"it-ingest-standard-{suffix}"
    license_name = "CC BY-SA 4.0"
    license_url = "https://creativecommons.org/licenses/by-sa/4.0/"

    def write_jsonl(filename: str, rows: list[dict]) -> None:
        (tmp_path / filename).write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
            encoding="utf-8",
        )

    write_jsonl(
        "locations.jsonl",
        [
            {
                "slug": full_slug,
                "name": f"Integration Ingest Full {suffix}",
                "state": "Rajasthan",
                "lat": 26.92,
                "lon": 75.82,
                "avg_food_cost_per_day": 900,
                "description": (
                    "Rolled back synthetic full coverage destination used to verify "
                    "chunked ingestion transactions."
                ),
                "region": "North India",
                "themes": ["heritage", "food"],
                "coverage_level": "full",
                "best_season": "October–March",
                "ideal_days": 2,
                "budget_tier": "midrange",
                "nearest_hub_slug": "chennai",
                "source_url": f"https://example.test/ingest/{full_slug}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            },
            {
                "slug": standard_slug,
                "name": f"Integration Ingest Standard {suffix}",
                "state": "Rajasthan",
                "lat": 24.58,
                "lon": 73.68,
                "description": (
                    "Rolled back synthetic standard coverage destination used to verify "
                    "tier-safe ingestion."
                ),
                "region": "North India",
                "themes": ["heritage"],
                "coverage_level": "standard",
                "highlights": [
                    {
                        "name": "Integration Ingest Highlight",
                        "category": "heritage",
                        "description": "A rolled back synthetic highlight used to verify jsonb upserts.",
                        "source_url": f"https://example.test/ingest/highlight-{suffix}",
                    }
                ],
                "source_url": f"https://example.test/ingest/{standard_slug}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            },
        ],
    )
    write_jsonl(
        "routes.jsonl",
        [
            {
                "from_slug": full_slug,
                "to_slug": standard_slug,
                "mode": "BUS",
                "cost": 450,
                "time_mins": 300,
                "service_notes": "Indicative rolled back integration route estimate.",
                "source_url": f"https://example.test/ingest/route-{suffix}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            }
        ],
    )
    write_jsonl(
        "hotels.jsonl",
        [
            {
                "location_slug": full_slug,
                "name": f"Integration Ingest Stay {suffix}",
                "type": "Test stay",
                "cost_per_night": 2400,
                "area": "Old City",
                "amenities": ["Wi-Fi"],
                "booking_note": "Rolled back integration stay.",
                "source_url": f"https://example.test/ingest/hotel-{suffix}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            }
        ],
    )
    write_jsonl(
        "activities.jsonl",
        [
            {
                "location_slug": full_slug,
                "name": f"Integration Ingest Activity {suffix}",
                "cost": 150,
                "tags": ["heritage"],
                "duration_hours": 1.5,
                "description": "Rolled back integration activity description.",
                "source_url": f"https://example.test/ingest/activity-{suffix}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            }
        ],
    )
    write_jsonl(
        "service_patterns.jsonl",
        [
            {
                "from_slug": full_slug,
                "to_slug": standard_slug,
                "mode": "BUS",
                "pattern_key": f"it-pattern-{suffix}",
                "service_name": "Integration Ingest Indicative Bus",
                "frequency_minutes": 60,
                "first_departure": "06:30",
                "last_departure": "21:00",
                "notes": (
                    "Indicative planning window only; rolled back integration fixture, "
                    "not a live timetable."
                ),
                "source_url": f"https://example.test/ingest/pattern-{suffix}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            }
        ],
    )
    write_jsonl(
        "nearby_excursions.jsonl",
        [
            {
                "hub_slug": full_slug,
                "slug": f"it-excursion-{suffix}",
                "name": f"Integration Ingest Excursion {suffix}",
                "description": "Rolled back integration nearby excursion description.",
                "themes": ["heritage"],
                "distance_km": 15.0,
                "travel_time_mins": 35,
                "ideal_duration_hours": 3.0,
                "source_url": f"https://example.test/ingest/excursion-{suffix}",
                "license_name": license_name,
                "license_url": license_url,
                "last_verified_at": verified,
            }
        ],
    )

    connection = psycopg.connect(
        database_url,
        connect_timeout=15,
        row_factory=dict_row,
        prepare_threshold=None,
    )
    try:
        with connection.transaction(force_rollback=True):
            first = run_ingestion(
                tmp_path,
                chunk_size=1,
                apply=True,
                connection=connection,
            )
            assert first["ok"] is True
            assert first["database_checked"] is True
            assert first["dry_run"] is False
            assert first["applied"]["chunks"] == 7
            assert first["applied"]["rows"] == 7
            assert first["applied"]["inserted"] == 7
            assert first["applied"]["updated"] == 0
            assert first["applied"]["nearest_hubs_linked"] == 1

            second = run_ingestion(
                tmp_path,
                chunk_size=1,
                apply=True,
                connection=connection,
            )
            assert second["ok"] is True
            assert second["applied"]["chunks"] == 7
            assert second["applied"]["rows"] == 7
            assert second["applied"]["inserted"] == 0
            assert second["applied"]["updated"] == 7
            assert second["applied"]["nearest_hubs_linked"] == 0

            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    select slug, coverage_level, license_name, license_url,
                           highlights, nearest_hub_id is not null as has_nearest
                    from public.locations
                    where slug = any(%s)
                    order by slug
                    """,
                    ([full_slug, standard_slug],),
                )
                locations = cursor.fetchall()
                assert len(locations) == 2
                assert all(
                    row["license_name"] == license_name
                    and row["license_url"] == license_url
                    for row in locations
                )
                by_slug = {row["slug"]: row for row in locations}
                assert by_slug[standard_slug]["coverage_level"] == "standard"
                assert by_slug[standard_slug]["highlights"] == [
                    {
                        "name": "Integration Ingest Highlight",
                        "category": "heritage",
                        "description": "A rolled back synthetic highlight used to verify jsonb upserts.",
                        "source_url": f"https://example.test/ingest/highlight-{suffix}",
                    }
                ]
                assert by_slug[full_slug]["has_nearest"] is True
                assert by_slug[full_slug]["highlights"] == []

                cursor.execute(
                    """
                    select count(*) as count
                    from public.hotels as h
                    join public.locations as l on l.id = h.location_id
                    where l.slug = %s
                    """,
                    (full_slug,),
                )
                assert cursor.fetchone()["count"] == 1
                cursor.execute(
                    """
                    select count(*) as count
                    from public.service_patterns as sp
                    join public.transport_routes as r on r.id = sp.route_id
                    join public.locations as origin on origin.id = r.from_location_id
                    where origin.slug = %s and sp.pattern_key = %s
                    """,
                    (full_slug, f"it-pattern-{suffix}"),
                )
                assert cursor.fetchone()["count"] == 1

        with connection.cursor() as cursor:
            cursor.execute(
                "select count(*) as count from public.locations where slug = any(%s)",
                ([full_slug, standard_slug],),
            )
            assert cursor.fetchone()["count"] == 0
            cursor.execute(
                """
                select count(*) as count
                from public.service_patterns
                where pattern_key = %s
                """,
                (f"it-pattern-{suffix}",),
            )
            assert cursor.fetchone()["count"] == 0
    finally:
        connection.rollback()
        connection.close()


def test_live_ingestion_cli_connection_commits_and_cleans_up(tmp_path):
    database_url = _database_url()
    verified = date.today().isoformat()
    suffix = uuid.uuid4().hex[:8]
    slug = f"it-cli-commit-{suffix}"
    row = {
        "slug": slug,
        "name": f"Integration CLI Commit {suffix}",
        "state": "Rajasthan",
        "lat": 26.92,
        "lon": 75.82,
        "description": (
            "Temporary standard coverage destination verifying that the ingestion "
            "CLI commits validated chunks on its own connection."
        ),
        "region": "North India",
        "themes": ["heritage"],
        "coverage_level": "standard",
        "highlights": [
            {
                "name": "CLI Commit Highlight",
                "category": "heritage",
                "description": "A temporary curated highlight verifying committed jsonb rows.",
                "source_url": f"https://example.test/ingest/highlight-{slug}",
            }
        ],
        "source_url": f"https://example.test/ingest/{slug}",
        "license_name": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "last_verified_at": verified,
    }
    (tmp_path / "locations.jsonl").write_text(
        json.dumps(row, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    try:
        report = run_ingestion(
            tmp_path / "locations.jsonl",
            kind="locations",
            chunk_size=10,
            apply=True,
            database_url=database_url,
        )
        assert report["ok"] is True
        assert report["dry_run"] is False
        assert report["applied"]["inserted"] == 1
        assert report["applied"]["chunks"] == 1

        with psycopg.connect(
            database_url,
            connect_timeout=15,
            row_factory=dict_row,
            prepare_threshold=None,
        ) as observer:
            with observer.cursor() as cursor:
                cursor.execute(
                    """
                    select coverage_level, license_name, license_url, highlights
                    from public.locations
                    where slug = %s
                    """,
                    (slug,),
                )
                persisted = cursor.fetchone()
                assert persisted == {
                    "coverage_level": "standard",
                    "license_name": "CC BY-SA 4.0",
                    "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                    "highlights": row["highlights"],
                }
    finally:
        with psycopg.connect(
            database_url,
            connect_timeout=15,
            prepare_threshold=None,
            autocommit=True,
        ) as cleanup:
            cleanup.execute("delete from public.locations where slug = %s", (slug,))
        with psycopg.connect(
            database_url,
            connect_timeout=15,
            row_factory=dict_row,
            prepare_threshold=None,
        ) as check:
            with check.cursor() as cursor:
                cursor.execute(
                    "select count(*) as count from public.locations where slug = %s",
                    (slug,),
                )
                assert cursor.fetchone()["count"] == 0
