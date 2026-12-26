-- Smart Trip Planner Phase 7C/7D: public licence provenance and coverage-tier enforcement.
--
-- Apply after 0006_catalogue_scale.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0007_catalogue_ingestion_tiers.sql
--
-- Existing curated rows are sourced from English Wikipedia; backfill the public
-- CC BY-SA 4.0 attribution that applies to that adapted editorial content.
-- Deep detail tables (hotels, activities, nearby_excursions) may only hold rows
-- for destinations whose coverage_level is 'full'. Standard/basic destinations
-- keep their core profile fields and API responses show a limited-details notice.
-- Chunked JSONL/CSV ingestion remains non-destructive and idempotently upserts
-- bounded metadata rows; no image blobs or timetable dumps are stored here.

begin;

alter table public.locations
    add column if not exists license_name text,
    add column if not exists license_url text;

alter table public.hotels
    add column if not exists license_name text,
    add column if not exists license_url text;

alter table public.activities
    add column if not exists license_name text,
    add column if not exists license_url text;

alter table public.transport_routes
    add column if not exists license_name text,
    add column if not exists license_url text;

alter table public.service_patterns
    add column if not exists license_name text,
    add column if not exists license_url text;

alter table public.nearby_excursions
    add column if not exists license_name text,
    add column if not exists license_url text;

-- Backfill existing editorial provenance before making licence columns mandatory.
update public.locations
set license_name = 'CC BY-SA 4.0',
    license_url = 'https://creativecommons.org/licenses/by-sa/4.0/'
where source_url like 'https://en.wikipedia.org/%'
  and (license_name is null or license_url is null);

update public.hotels
set license_name = 'CC BY-SA 4.0',
    license_url = 'https://creativecommons.org/licenses/by-sa/4.0/'
where source_url like 'https://en.wikipedia.org/%'
  and (license_name is null or license_url is null);

update public.activities
set license_name = 'CC BY-SA 4.0',
    license_url = 'https://creativecommons.org/licenses/by-sa/4.0/'
where source_url like 'https://en.wikipedia.org/%'
  and (license_name is null or license_url is null);

update public.transport_routes
set license_name = 'CC BY-SA 4.0',
    license_url = 'https://creativecommons.org/licenses/by-sa/4.0/'
where source_url like 'https://en.wikipedia.org/%'
  and (license_name is null or license_url is null);

update public.service_patterns
set license_name = 'CC BY-SA 4.0',
    license_url = 'https://creativecommons.org/licenses/by-sa/4.0/'
where source_url like 'https://en.wikipedia.org/%'
  and (license_name is null or license_url is null);

update public.nearby_excursions
set license_name = 'CC BY-SA 4.0',
    license_url = 'https://creativecommons.org/licenses/by-sa/4.0/'
where source_url like 'https://en.wikipedia.org/%'
  and (license_name is null or license_url is null);

alter table public.locations
    alter column source_url set not null,
    alter column last_verified_at set not null,
    alter column license_name set not null,
    alter column license_url set not null;

alter table public.hotels
    alter column source_url set not null,
    alter column last_verified_at set not null,
    alter column license_name set not null,
    alter column license_url set not null;

alter table public.activities
    alter column source_url set not null,
    alter column last_verified_at set not null,
    alter column license_name set not null,
    alter column license_url set not null;

alter table public.transport_routes
    alter column last_verified_at set not null;

alter table public.service_patterns
    alter column license_name set not null,
    alter column license_url set not null;

alter table public.nearby_excursions
    alter column license_name set not null,
    alter column license_url set not null;

alter table public.locations
    drop constraint if exists locations_license_fields_valid;
alter table public.locations
    add constraint locations_license_fields_valid check (
        char_length(btrim(license_name)) between 1 and 120
        and license_url ~ '^https?://'
    );

alter table public.hotels
    drop constraint if exists hotels_license_fields_valid;
alter table public.hotels
    add constraint hotels_license_fields_valid check (
        char_length(btrim(license_name)) between 1 and 120
        and license_url ~ '^https?://'
    );

alter table public.activities
    drop constraint if exists activities_license_fields_valid;
alter table public.activities
    add constraint activities_license_fields_valid check (
        char_length(btrim(license_name)) between 1 and 120
        and license_url ~ '^https?://'
    );

alter table public.transport_routes
    drop constraint if exists transport_routes_license_pair;
alter table public.transport_routes
    add constraint transport_routes_license_pair check (
        (
            source_url is null
            and license_name is null
            and license_url is null
        )
        or (
            source_url is not null
            and source_url ~ '^https?://'
            and license_name is not null
            and char_length(btrim(license_name)) between 1 and 120
            and license_url is not null
            and license_url ~ '^https?://'
        )
    );

alter table public.service_patterns
    drop constraint if exists service_patterns_license_fields_valid;
alter table public.service_patterns
    add constraint service_patterns_license_fields_valid check (
        char_length(btrim(license_name)) between 1 and 120
        and license_url ~ '^https?://'
    );

alter table public.nearby_excursions
    drop constraint if exists nearby_excursions_license_fields_valid;
alter table public.nearby_excursions
    add constraint nearby_excursions_license_fields_valid check (
        char_length(btrim(license_name)) between 1 and 120
        and license_url ~ '^https?://'
    );

-- Deep details are only valid for full-coverage destinations.
create or replace function public.enforce_full_coverage_for_details()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_location_id bigint;
    v_coverage text;
begin
    v_location_id := nullif(pg_catalog.to_jsonb(new) ->> tg_argv[0], '')::bigint;
    select l.coverage_level
    into v_coverage
    from public.locations as l
    where l.id = v_location_id;
    if v_coverage is distinct from 'full' then
        raise exception 'Deep catalogue details require a full coverage destination'
            using
                errcode = '23514',
                constraint = 'catalogue_details_require_full_coverage';
    end if;
    return new;
end;
$$;

revoke execute on function public.enforce_full_coverage_for_details() from public, anon, authenticated;

drop trigger if exists hotels_require_full_coverage on public.hotels;
create trigger hotels_require_full_coverage
    before insert or update of location_id on public.hotels
    for each row
    execute function public.enforce_full_coverage_for_details('location_id');

drop trigger if exists activities_require_full_coverage on public.activities;
create trigger activities_require_full_coverage
    before insert or update of location_id on public.activities
    for each row
    execute function public.enforce_full_coverage_for_details('location_id');

drop trigger if exists nearby_excursions_require_full_coverage on public.nearby_excursions;
create trigger nearby_excursions_require_full_coverage
    before insert or update of hub_location_id on public.nearby_excursions
    for each row
    execute function public.enforce_full_coverage_for_details('hub_location_id');

-- Prevent silently hiding rows by downgrading a destination that still owns details.
create or replace function public.guard_coverage_downgrade()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    if old.coverage_level = 'full' and new.coverage_level <> 'full' then
        if exists (
            select 1 from public.hotels as h where h.location_id = new.id
        ) or exists (
            select 1 from public.activities as a where a.location_id = new.id
        ) or exists (
            select 1 from public.nearby_excursions as e where e.hub_location_id = new.id
        ) then
            raise exception 'Remove deep details before lowering a destination below full coverage'
                using
                    errcode = '23514',
                    constraint = 'locations_details_block_coverage_downgrade';
        end if;
    end if;
    return new;
end;
$$;

revoke execute on function public.guard_coverage_downgrade() from public, anon, authenticated;

drop trigger if exists locations_guard_coverage_downgrade on public.locations;
create trigger locations_guard_coverage_downgrade
    before update of coverage_level on public.locations
    for each row
    execute function public.guard_coverage_downgrade();

notify pgrst, 'reload schema';

commit;
