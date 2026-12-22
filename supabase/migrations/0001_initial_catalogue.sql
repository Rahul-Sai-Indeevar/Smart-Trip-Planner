-- Smart Trip Planner catalogue schema (Supabase PostgreSQL).
-- Apply this file in the Supabase SQL editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0001_initial_catalogue.sql

create table if not exists public.locations (
    id bigint generated always as identity primary key,
    name text not null,
    slug text not null unique,
    state text,
    country text not null default 'India',
    lat double precision check (lat is null or (lat >= -90 and lat <= 90)),
    lon double precision check (lon is null or (lon >= -180 and lon <= 180)),
    avg_food_cost_per_day integer
        check (avg_food_cost_per_day is null or avg_food_cost_per_day >= 0),
    description text,
    currency text not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    source_url text,
    price_checked_at date,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create unique index if not exists locations_name_ci_unique
    on public.locations (lower(name));

create table if not exists public.transport_routes (
    id bigint generated always as identity primary key,
    from_location_id bigint not null
        references public.locations (id) on delete cascade,
    to_location_id bigint not null
        references public.locations (id) on delete cascade,
    mode text not null
        check (mode in ('FLIGHT', 'TRAIN', 'FERRY', 'BUS', 'ROAD')),
    provider text not null default '',
    cost integer not null check (cost >= 0),
    currency text not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    time_mins integer not null check (time_mins > 0),
    source_url text,
    price_checked_at date,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint transport_routes_no_self_loop
        check (from_location_id <> to_location_id),
    constraint transport_routes_unique_option
        unique (from_location_id, to_location_id, mode, provider)
);

create index if not exists transport_routes_from_idx
    on public.transport_routes (from_location_id);
create index if not exists transport_routes_to_idx
    on public.transport_routes (to_location_id);

create table if not exists public.hotels (
    id bigint generated always as identity primary key,
    location_id bigint not null
        references public.locations (id) on delete cascade,
    name text not null,
    type text,
    cost_per_night integer
        check (cost_per_night is null or cost_per_night >= 0),
    currency text not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    source_url text,
    price_checked_at date,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint hotels_location_name_unique unique (location_id, name)
);

create index if not exists hotels_location_idx
    on public.hotels (location_id);

create table if not exists public.activities (
    id bigint generated always as identity primary key,
    location_id bigint not null
        references public.locations (id) on delete cascade,
    name text not null,
    cost integer check (cost is null or cost >= 0),
    tags text[] not null default '{}',
    duration_hours numeric(5, 2)
        check (duration_hours is null or duration_hours > 0),
    currency text not null default 'INR'
        check (currency ~ '^[A-Z]{3}$'),
    source_url text,
    price_checked_at date,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint activities_location_name_unique unique (location_id, name)
);

create index if not exists activities_location_idx
    on public.activities (location_id);
create index if not exists activities_tags_idx
    on public.activities using gin (tags);

-- Catalogue tables are publicly readable. Writes require the database owner
-- (used by the FastAPI backend and seed scripts), not anonymous clients.
alter table public.locations enable row level security;
alter table public.transport_routes enable row level security;
alter table public.hotels enable row level security;
alter table public.activities enable row level security;

drop policy if exists "Public can read locations" on public.locations;
create policy "Public can read locations"
    on public.locations for select
    using (true);

drop policy if exists "Public can read transport routes" on public.transport_routes;
create policy "Public can read transport routes"
    on public.transport_routes for select
    using (true);

drop policy if exists "Public can read hotels" on public.hotels;
create policy "Public can read hotels"
    on public.hotels for select
    using (true);

drop policy if exists "Public can read activities" on public.activities;
create policy "Public can read activities"
    on public.activities for select
    using (true);
