-- Smart Trip Planner Phase 6A: deeper curated catalogue fields, provenance,
-- transport service patterns and nearby niche excursions.
--
-- Apply after 0004_security_advisor_hardening.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0005_catalogue_depth.sql
--
-- New columns are nullable or carry defaults so this migration can be applied
-- before re-seeding and before deploying code that reads the new fields.
-- Curated rows remain compact (metadata/patterns, not timetable dumps or image
-- blobs). The neighbour tables require a public source URL and verification date.

begin;

alter table public.locations
    add column if not exists region text,
    add column if not exists themes text[] not null default '{}',
    add column if not exists coverage_level text not null default 'full'
        check (coverage_level in ('full', 'standard', 'basic')),
    add column if not exists best_season text,
    add column if not exists ideal_days integer
        check (ideal_days is null or (ideal_days >= 1 and ideal_days <= 60)),
    add column if not exists budget_tier text
        check (budget_tier is null or budget_tier in ('budget', 'midrange', 'premium')),
    add column if not exists nearest_hub_id bigint
        references public.locations (id) on delete set null,
    add column if not exists last_verified_at date;

alter table public.locations
    drop constraint if exists locations_nearest_hub_not_self;
alter table public.locations
    add constraint locations_nearest_hub_not_self
    check (nearest_hub_id is null or nearest_hub_id <> id);

create index if not exists locations_nearest_hub_idx
    on public.locations (nearest_hub_id)
    where nearest_hub_id is not null;

alter table public.hotels
    add column if not exists area text,
    add column if not exists amenities text[] not null default '{}',
    add column if not exists booking_note text,
    add column if not exists last_verified_at date;

alter table public.activities
    add column if not exists description text,
    add column if not exists category text,
    add column if not exists opening_hours text,
    add column if not exists closed_days text[] not null default '{}'
        check (
            closed_days <@ array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']::text[]
        ),
    add column if not exists booking_note text,
    add column if not exists last_verified_at date;

alter table public.transport_routes
    add column if not exists service_notes text,
    add column if not exists last_verified_at date;

create table if not exists public.service_patterns (
    id bigint generated always as identity primary key,
    route_id bigint not null
        references public.transport_routes (id) on delete cascade,
    pattern_key text not null,
    service_name text not null,
    frequency_minutes integer
        check (frequency_minutes is null or frequency_minutes > 0),
    departures_per_day integer
        check (departures_per_day is null or departures_per_day between 1 and 200),
    first_departure time,
    last_departure time,
    operating_days text[] not null default array['daily']
        check (
            cardinality(operating_days) > 0
            and operating_days <@ array[
                'daily', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'
            ]::text[]
            and not ('daily' = any(operating_days) and cardinality(operating_days) > 1)
        ),
    notes text,
    source_url text not null check (source_url ~ '^https?://'),
    last_verified_at date not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint service_patterns_pattern_key_format
        check (
            char_length(pattern_key) <= 60
            and pattern_key ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
        ),
    constraint service_patterns_service_name_length
        check (char_length(btrim(service_name)) between 1 and 120),
    constraint service_patterns_has_schedule
        check (
            frequency_minutes is not null
            or departures_per_day is not null
            or first_departure is not null
            or last_departure is not null
        ),
    constraint service_patterns_route_pattern_unique unique (route_id, pattern_key)
);

create table if not exists public.nearby_excursions (
    id bigint generated always as identity primary key,
    hub_location_id bigint not null
        references public.locations (id) on delete cascade,
    slug text not null,
    name text not null,
    description text,
    themes text[] not null default '{}',
    distance_km numeric(6, 1)
        check (distance_km is null or distance_km >= 0),
    travel_time_mins integer
        check (travel_time_mins is null or travel_time_mins > 0),
    ideal_duration_hours numeric(5, 2)
        check (ideal_duration_hours is null or ideal_duration_hours > 0),
    best_season text,
    source_url text not null check (source_url ~ '^https?://'),
    last_verified_at date not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint nearby_excursions_slug_format
        check (
            char_length(slug) <= 80
            and slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
        ),
    constraint nearby_excursions_name_length
        check (char_length(btrim(name)) between 1 and 120),
    constraint nearby_excursions_hub_slug_unique unique (hub_location_id, slug)
);

create or replace function public.set_catalogue_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

-- Trigger execution does not require direct execute access for API roles;
-- keep the helper non-callable from the browser-facing roles.
revoke execute on function public.set_catalogue_updated_at() from public, anon, authenticated;

drop trigger if exists service_patterns_set_updated_at on public.service_patterns;
create trigger service_patterns_set_updated_at
    before update on public.service_patterns
    for each row
    execute function public.set_catalogue_updated_at();

drop trigger if exists nearby_excursions_set_updated_at on public.nearby_excursions;
create trigger nearby_excursions_set_updated_at
    before update on public.nearby_excursions
    for each row
    execute function public.set_catalogue_updated_at();

alter table public.service_patterns enable row level security;
alter table public.nearby_excursions enable row level security;

drop policy if exists "Public can read service patterns" on public.service_patterns;
create policy "Public can read service patterns"
    on public.service_patterns for select
    to anon, authenticated
    using (true);

drop policy if exists "Public can read nearby excursions" on public.nearby_excursions;
create policy "Public can read nearby excursions"
    on public.nearby_excursions for select
    to anon, authenticated
    using (true);

-- Read-only public metadata; writes remain owner-only (backend/seed).
revoke all on table public.service_patterns from public, anon, authenticated;
grant select on table public.service_patterns to anon, authenticated;
revoke all on table public.nearby_excursions from public, anon, authenticated;
grant select on table public.nearby_excursions to anon, authenticated;

notify pgrst, 'reload schema';

commit;
