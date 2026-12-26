-- Smart Trip Planner Phase 7A/7B: server-side catalogue discovery indexes.
--
-- Apply after 0005_catalogue_depth.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0006_catalogue_scale.sql
--
-- Search uses PostgreSQL full-text prefix matching over curated metadata via an
-- immutable helper expression, backed by a GIN index. Filter/facet and map
-- viewport queries use targeted B-tree/GIN indexes. No extension, external
-- search service, PostGIS or Pro-tier feature is required. The helper only
-- reads its arguments, has a fixed search_path and returns no table data.

begin;

create or replace function public.location_search_vector(
    p_name text,
    p_slug text,
    p_state text,
    p_region text,
    p_description text,
    p_best_season text,
    p_budget_tier text,
    p_themes text[]
) returns tsvector
language sql
immutable
parallel safe
set search_path = ''
as $$
    select pg_catalog.to_tsvector(
        'pg_catalog.simple'::pg_catalog.regconfig,
        pg_catalog.lower(
            pg_catalog.concat_ws(
                ' ',
                p_name,
                p_slug,
                p_state,
                p_region,
                p_description,
                p_best_season,
                p_budget_tier,
                pg_catalog.array_to_string(p_themes, ' '),
                pg_catalog.replace(
                    pg_catalog.array_to_string(p_themes, ' '),
                    '-',
                    ' '
                )
            )
        )
    );
$$;

-- The function only transforms caller-provided text; it does not read tables.
revoke all on function public.location_search_vector(
    text, text, text, text, text, text, text, text[]
) from public, anon, authenticated;
grant execute on function public.location_search_vector(
    text, text, text, text, text, text, text, text[]
) to service_role;

create index if not exists locations_search_vector_idx
    on public.locations using gin (
        public.location_search_vector(
            name,
            slug,
            state,
            region,
            description,
            best_season,
            budget_tier,
            themes
        )
    );

create index if not exists locations_region_lower_idx
    on public.locations (lower(region))
    where region is not null;

create index if not exists locations_budget_tier_lower_idx
    on public.locations (lower(budget_tier))
    where budget_tier is not null;

create index if not exists locations_best_season_lower_idx
    on public.locations (lower(best_season))
    where best_season is not null;

create index if not exists locations_ideal_days_idx
    on public.locations (ideal_days)
    where ideal_days is not null;

create index if not exists locations_themes_gin_idx
    on public.locations using gin (themes);

create index if not exists locations_coordinates_idx
    on public.locations (lat, lon)
    where lat is not null and lon is not null;

notify pgrst, 'reload schema';

commit;
