"""Opt-in integration tests against the hosted Supabase PostgreSQL project.

Enable with:

    RUN_DATABASE_INTEGRATION_TESTS=1 python -m pytest tests/test_postgres_integration.py

All writes happen inside a transaction that is explicitly rolled back; the
catalogue checks are read-only. Normal unit-test runs skip this module so CI
without database secrets still passes.
"""

from __future__ import annotations

import json
import os
import uuid

import psycopg
import pytest
from psycopg.rows import dict_row

from config import get_settings
from planner.repository import PostgresPlanningRepository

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
    assert len(data.locations) >= 20
    assert sum(len(location.hotels) for location in data.locations.values()) >= 40
    assert sum(len(location.activities) for location in data.locations.values()) >= 80
    assert sum(len(edges) for edges in data.adjacency.values()) >= 200

    cards = repo.list_location_cards()
    assert any(card.name == "Chennai" and card.primary_image for card in cards)
    details = repo.get_location_details("Chennai")
    assert details is not None and details.description and details.images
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
                    ],
                ),
            )
            rls = {row["relname"]: row["relrowsecurity"] for row in cursor.fetchall()}
            assert len(rls) == 8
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
            assert ("locations", "Public can read locations") in policies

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
                "transport_routes_from_idx",
                "transport_routes_to_idx",
                "location_images_one_primary_idx",
                "saved_trips_user_created_idx",
                "saved_trips_public_idx",
            } <= indexes

            cursor.execute(
                """
                select table_name, view_definition
                from information_schema.views
                where table_schema = 'public' and table_name = 'shared_trips'
                """
            )
            view = cursor.fetchone()
            assert view is not None
            assert "where is_public" in view["view_definition"].lower()
            assert "user_id" not in view["view_definition"].split("from", 1)[0].lower()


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
            with pytest.raises(psycopg.Error):
                with connection.transaction():
                    cursor.execute("select count(*) from public.saved_trips")
    finally:
        connection.rollback()
        connection.close()
