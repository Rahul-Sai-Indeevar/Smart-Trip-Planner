"""Rolled-back EXPLAIN/performance check for Phase 7C/7D catalogue scale.

Creates synthetic committed-nothing fixtures (default 1,500 destinations and
10,000 activities), runs representative catalogue queries with
``EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`` inside a force-rollback transaction,
and prints a JSON report. Nothing is persisted and no image blobs or timetable
dumps are created.

Run from the repository root (requires DATABASE_URL or .env):

    python scripts/catalogue_scale_check.py --report scale-report.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from psycopg.rows import dict_row

from config import ConfigError, get_settings

DEFAULT_LOCATIONS = 1500
DEFAULT_ACTIVITIES = 10000
MIN_LOCATIONS = 1000
MAX_LOCATIONS = 2000
MIN_ACTIVITIES = 10000
MAX_ACTIVITIES = 50000
DEFAULT_MAX_QUERY_MS = 1500.0

_SEARCH_VECTOR_SQL = """
    public.location_search_vector(
        name, slug, state, region, description, best_season, budget_tier, themes
    )
"""
_SUMMARY_COLUMNS = """
    name, slug, state, lat, lon, region, themes, coverage_level,
    best_season, ideal_days, budget_tier, source_url, last_verified_at
"""
_FACETS_SQL = """
select 'total' as kind, count(*)::text as value
from public.locations
union all
select distinct 'region' as kind, btrim(region) as value
from public.locations
where region is not null and btrim(region) <> ''
union all
select distinct 'theme' as kind, btrim(t.theme) as value
from public.locations as l
cross join lateral unnest(l.themes) as t(theme)
where btrim(t.theme) <> ''
union all
select distinct 'season' as kind, btrim(best_season) as value
from public.locations
where best_season is not null and btrim(best_season) <> ''
union all
select distinct 'budget' as kind, lower(btrim(budget_tier)) as value
from public.locations
where budget_tier is not null and btrim(budget_tier) <> ''
"""


def _safe_database_error(exc: BaseException) -> str:
    sqlstate = getattr(exc, "sqlstate", None)
    constraint = ""
    diag = getattr(exc, "diag", None)
    if diag is not None:
        sqlstate = sqlstate or getattr(diag, "sqlstate", None)
        constraint = getattr(diag, "constraint_name", None) or ""
    message = f"database error (SQLSTATE {sqlstate or 'unknown'}"
    if constraint:
        message += f", constraint {constraint}"
    return message + "); connection details and row values are not printed."


def _validate_database_url(url: str | None) -> str:
    if not url:
        raise ValueError("DATABASE_URL is not configured")
    parsed = urlsplit(url)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")
    return url


def _database_url(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    env_value = os.getenv("DATABASE_URL", "").strip()
    if env_value:
        return env_value
    try:
        return get_settings().database_url
    except ConfigError:
        return None


def _plan_stats(plan_document: Any) -> dict[str, Any]:
    if isinstance(plan_document, str):
        plan_document = json.loads(plan_document)
    plan = plan_document[0]
    root = plan["Plan"]
    node_types: Counter[str] = Counter()
    index_names: set[str] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        node_types[str(node.get("Node Type", "Unknown"))] += 1
        if node.get("Index Name"):
            index_names.add(str(node["Index Name"]))
        for child in node.get("Plans", []) or []:
            stack.append(child)
    shared_hit = int(root.get("Shared Hit Blocks", 0) or 0)
    shared_read = int(root.get("Shared Read Blocks", 0) or 0)
    return {
        "planning_ms": round(float(plan.get("Planning Time", 0.0) or 0.0), 3),
        "execution_ms": round(float(plan.get("Execution Time", 0.0) or 0.0), 3),
        "root_node": root.get("Node Type"),
        "root_actual_rows": root.get("Actual Rows"),
        "node_types": dict(node_types),
        "indexes_used": sorted(index_names),
        "shared_hit_blocks": shared_hit,
        "shared_read_blocks": shared_read,
        "seq_scans": int(node_types.get("Seq Scan", 0)),
    }


def _explain(
    cursor,
    *,
    label: str,
    sql: str,
    params: tuple[Any, ...] | list[Any] = (),
) -> dict[str, Any]:
    cursor.execute("explain (analyze, buffers, format json) " + sql, params)
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError(f"EXPLAIN returned no row for {label}")
    values = list(row.values()) if isinstance(row, dict) else list(row)
    return {"label": label, **_plan_stats(values[0])}


def _fixture_sql() -> tuple[str, str]:
    location_sql = """
        insert into public.locations (
            name, slug, state, country, lat, lon, avg_food_cost_per_day,
            description, currency, source_url, price_checked_at, region,
            themes, coverage_level, best_season, ideal_days, budget_tier,
            last_verified_at, license_name, license_url
        )
        select
            'Scale Check City ' || %s || ' ' || g,
            'scale-check-' || %s || '-' || g,
            'Scale State',
            'India',
            8.0 + mod(g * 7, 2900) * 0.01,
            68.0 + mod(g * 11, 2900) * 0.01,
            650 + mod(g, 800),
            'Synthetic scale benchmark destination profile for query planning only.',
            'INR',
            'https://example.test/scale-check/' || %s || '/' || g,
            current_date,
            (array['North India', 'West India', 'South India', 'East India',
                   'Central India', 'Northeast India', 'Islands'])[1 + mod(g - 1, 7)],
            array[
                'heritage',
                (array['food', 'scenery', 'adventure', 'relaxation'])[
                    1 + mod(g - 1, 4)
                ]
            ],
            'full',
            (array['October–March', 'November–February', 'July–September'])[
                1 + mod(g - 1, 3)
            ],
            2 + mod(g, 4),
            (array['budget', 'midrange', 'premium'])[1 + mod(g - 1, 3)],
            current_date,
            'CC BY-SA 4.0',
            'https://creativecommons.org/licenses/by-sa/4.0/'
        from generate_series(1, %s) as g
    """
    activity_sql = """
        with targets as (
            select id, row_number() over (order by id) as rn
            from public.locations
            where slug like %s
        )
        insert into public.activities (
            location_id, name, cost, tags, duration_hours, currency,
            price_checked_at, description, category, opening_hours,
            closed_days, booking_note, source_url, last_verified_at,
            license_name, license_url
        )
        select
            t.id,
            'Scale Check Activity ' || %s || ' ' || g,
            50 + mod(g, 2000),
            array['heritage', 'scenery'],
            1.0 + mod(g, 4) * 0.5,
            'INR',
            current_date,
            'Synthetic scale benchmark activity description for query planning only.',
            'heritage',
            '09:00-17:00 (indicative)',
            array[]::text[],
            'Synthetic benchmark only; not bookable.',
            'https://example.test/scale-check/' || %s || '/activity/' || g,
            current_date,
            'CC BY-SA 4.0',
            'https://creativecommons.org/licenses/by-sa/4.0/'
        from generate_series(1, %s) as g
        join targets as t on t.rn = 1 + mod(g - 1, %s)
    """
    return location_sql, activity_sql


def run_scale_check(
    database_url: str,
    *,
    locations: int = DEFAULT_LOCATIONS,
    activities: int = DEFAULT_ACTIVITIES,
    max_query_ms: float = DEFAULT_MAX_QUERY_MS,
) -> dict[str, Any]:
    if not MIN_LOCATIONS <= locations <= MAX_LOCATIONS:
        raise ValueError(f"locations must be between {MIN_LOCATIONS} and {MAX_LOCATIONS}")
    if not MIN_ACTIVITIES <= activities <= MAX_ACTIVITIES:
        raise ValueError(
            f"activities must be between {MIN_ACTIVITIES} and {MAX_ACTIVITIES}"
        )
    _validate_database_url(database_url)
    run_id = f"{int(time.time()) % 1000000:06d}-{os.getpid()}"
    fixture_prefix = f"scale-check-{run_id}-"
    fixture_pattern = f"{fixture_prefix}%"
    location_sql, activity_sql = _fixture_sql()
    report: dict[str, Any] = {
        "ok": False,
        "rolled_back": False,
        "fixture": {
            "run_id": run_id,
            "locations": locations,
            "activities": activities,
        },
        "limits": {"max_query_ms": max_query_ms},
        "fixture_insert_ms": {},
        "queries": [],
        "slowest_query_ms": None,
    }
    started = time.perf_counter()
    connection = psycopg.connect(
        database_url,
        connect_timeout=15,
        prepare_threshold=None,
        row_factory=dict_row,
    )
    target_slug = f"{fixture_prefix}1"
    try:
        with connection.transaction(force_rollback=True):
            with connection.cursor() as cursor:
                fixture_started = time.perf_counter()
                cursor.execute(
                    location_sql,
                    (run_id, run_id, run_id, locations),
                )
                report["fixture_insert_ms"]["locations"] = round(
                    (time.perf_counter() - fixture_started) * 1000, 1
                )
                fixture_started = time.perf_counter()
                cursor.execute(
                    activity_sql,
                    (fixture_pattern, run_id, run_id, activities, locations),
                )
                report["fixture_insert_ms"]["activities"] = round(
                    (time.perf_counter() - fixture_started) * 1000, 1
                )

                cursor.execute(
                    "select count(*) as count from public.locations where slug like %s",
                    (fixture_pattern,),
                )
                loaded_locations = int(cursor.fetchone()["count"])
                cursor.execute(
                    """
                    select count(*) as count
                    from public.activities as a
                    join public.locations as l on l.id = a.location_id
                    where l.slug like %s
                    """,
                    (fixture_pattern,),
                )
                loaded_activities = int(cursor.fetchone()["count"])
                if loaded_locations != locations or loaded_activities != activities:
                    raise RuntimeError("synthetic fixture row counts do not match")
                report["fixture"]["loaded_locations"] = loaded_locations
                report["fixture"]["loaded_activities"] = loaded_activities

                queries: list[tuple[str, str, list[Any]]] = [
                    (
                        "browse_search_count",
                        f"""
                        select count(*)::int as total
                        from public.locations
                        where {_SEARCH_VECTOR_SQL}
                              @@ to_tsquery('simple'::regconfig, %s)
                          and lower(region) = %s
                          and themes @> ARRAY[%s]::text[]
                        """,
                        ["scale:*", "south india", "heritage"],
                    ),
                    (
                        "browse_search_page",
                        f"""
                        select {_SUMMARY_COLUMNS}
                        from public.locations
                        where {_SEARCH_VECTOR_SQL}
                              @@ to_tsquery('simple'::regconfig, %s)
                          and lower(region) = %s
                          and themes @> ARRAY[%s]::text[]
                        order by lower(name), id
                        limit %s offset %s
                        """,
                        ["scale:*", "south india", "heritage", 12, 0],
                    ),
                    (
                        "catalogue_suggestions",
                        f"""
                        select {_SUMMARY_COLUMNS}
                        from public.locations
                        where {_SEARCH_VECTOR_SQL}
                              @@ to_tsquery('simple'::regconfig, %s)
                        order by
                            (lower(name) = %s) desc,
                            (left(lower(name), char_length(%s)) = %s) desc,
                            lower(name), id
                        limit %s
                        """,
                        ["scale:*", "scale", "scale", "scale", 12],
                    ),
                    (
                        "map_viewport_markers",
                        f"""
                        select {_SUMMARY_COLUMNS}
                        from public.locations
                        where lat is not null and lon is not null
                          and lat between %s and %s
                          and lon between %s and %s
                        order by
                            case coverage_level
                                when 'full' then 0
                                when 'standard' then 1
                                else 2
                            end,
                            lower(name),
                            id
                        limit %s
                        """,
                        [8.0, 18.0, 74.0, 86.0, 250],
                    ),
                    (
                        "nearest_catalogue_location",
                        f"""
                        select {_SUMMARY_COLUMNS}
                        from public.locations
                        where lat is not null and lon is not null
                        order by
                            power(lat - %s, 2)
                                + power((lon - %s) * cos(radians(%s)), 2),
                            lower(name),
                            id
                        limit 1
                        """,
                        [13.0827, 80.2707, 13.0827],
                    ),
                    (
                        "catalogue_facets",
                        _FACETS_SQL,
                        [],
                    ),
                    (
                        "location_info_lookup",
                        """
                        select id, name, slug, state, region, themes, coverage_level,
                               best_season, ideal_days, budget_tier, last_verified_at,
                               lat, lon, description, source_url, license_name,
                               license_url, currency, price_checked_at
                        from public.locations
                        where lower(name) = lower(%s)
                        limit 1
                        """,
                        [f"Scale Check City {run_id} 1"],
                    ),
                    (
                        "location_detail_activities",
                        """
                        select name, cost, tags, duration_hours, description,
                               category, opening_hours, closed_days, booking_note,
                               source_url, last_verified_at, license_name,
                               license_url
                        from public.activities
                        where location_id = (
                            select id from public.locations where slug = %s limit 1
                        )
                        order by id
                        """,
                        [target_slug],
                    ),
                ]
                for label, sql, params in queries:
                    report["queries"].append(
                        _explain(cursor, label=label, sql=sql, params=params)
                    )

        report["rolled_back"] = True
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select
                    (select count(*) from public.locations where slug like %s) as locations,
                    (
                        select count(*)
                        from public.activities as a
                        join public.locations as l on l.id = a.location_id
                        where l.slug like %s
                    ) as activities
                """,
                (fixture_pattern, fixture_pattern),
            )
            residual = cursor.fetchone()
            report["residual_fixture_rows"] = {
                "locations": int(residual["locations"]),
                "activities": int(residual["activities"]),
            }
        if report["residual_fixture_rows"] != {"locations": 0, "activities": 0}:
            raise RuntimeError("synthetic fixture rows remain after rollback")

        slowest = max(
            (query["execution_ms"] for query in report["queries"]),
            default=0.0,
        )
        report["slowest_query_ms"] = round(slowest, 3)
        report["ok"] = slowest <= max_query_ms
        report["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return report
    finally:
        connection.rollback()
        connection.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run rolled-back EXPLAIN checks with synthetic destinations and "
            "activities. Nothing is committed."
        )
    )
    parser.add_argument(
        "--locations",
        type=int,
        default=DEFAULT_LOCATIONS,
        help=f"synthetic destinations ({MIN_LOCATIONS}-{MAX_LOCATIONS})",
    )
    parser.add_argument(
        "--activities",
        type=int,
        default=DEFAULT_ACTIVITIES,
        help=f"synthetic activities ({MIN_ACTIVITIES}-{MAX_ACTIVITIES})",
    )
    parser.add_argument(
        "--max-query-ms",
        type=float,
        default=DEFAULT_MAX_QUERY_MS,
        help="fail if any EXPLAIN ANALYZE execution exceeds this threshold",
    )
    parser.add_argument(
        "--database-url",
        help="override DATABASE_URL for this invocation (never printed)",
    )
    parser.add_argument("--report", type=Path, help="optional path for JSON report")
    args = parser.parse_args(argv)

    if not MIN_LOCATIONS <= args.locations <= MAX_LOCATIONS:
        parser.error(
            f"--locations must be between {MIN_LOCATIONS} and {MAX_LOCATIONS}"
        )
    if not MIN_ACTIVITIES <= args.activities <= MAX_ACTIVITIES:
        parser.error(
            f"--activities must be between {MIN_ACTIVITIES} and {MAX_ACTIVITIES}"
        )
    database_url = _database_url(args.database_url)
    if not database_url:
        parser.error("DATABASE_URL (or --database-url) is required")
    try:
        report = run_scale_check(
            database_url,
            locations=args.locations,
            activities=args.activities,
            max_query_ms=args.max_query_ms,
        )
    except (psycopg.Error, ValueError, RuntimeError) as exc:
        message = (
            _safe_database_error(exc)
            if isinstance(exc, psycopg.Error)
            else str(exc)
        )
        report = {
            "ok": False,
            "rolled_back": False,
            "errors": [{"message": message}],
        }
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(report, ensure_ascii=False, default=str))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
