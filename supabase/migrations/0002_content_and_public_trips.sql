-- Smart Trip Planner Phase 2 content tables:
--   location_images  - attributed Wikimedia Commons photos for each destination
--   public_trips     - published demo/user trips; real trips default to unpublished
--   public_trip_stops - ordered stops and highlights for each public trip
--
-- Apply after 0001_initial_catalogue.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0002_content_and_public_trips.sql

create table if not exists public.location_images (
    id bigint generated always as identity primary key,
    location_id bigint not null
        references public.locations (id) on delete cascade,
    file_title text not null,
    url text not null,
    thumb_url text,
    width integer check (width is null or width > 0),
    height integer check (height is null or height > 0),
    alt_text text not null,
    caption text,
    author text not null,
    license_name text not null,
    license_url text,
    source_page_url text not null,
    is_primary boolean not null default false,
    sort_order integer not null default 0 check (sort_order >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint location_images_location_file_unique unique (location_id, file_title),
    constraint location_images_location_url_unique unique (location_id, url)
);

create index if not exists location_images_location_idx
    on public.location_images (location_id);
create unique index if not exists location_images_one_primary_idx
    on public.location_images (location_id)
    where is_primary;

create table if not exists public.public_trips (
    id bigint generated always as identity primary key,
    slug text not null unique,
    title text not null,
    author_name text not null,
    summary text not null,
    days integer not null check (days > 0),
    budget_inr integer not null check (budget_inr >= 0),
    travel_modes text[] not null default '{}'
        check (
            travel_modes <@ array['FLIGHT', 'TRAIN', 'FERRY', 'BUS', 'ROAD']::text[]
        ),
    is_demo boolean not null default true,
    -- Real user trips must stay private until their owner explicitly publishes them.
    is_published boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists public_trips_published_idx
    on public.public_trips (is_published);

create table if not exists public.public_trip_stops (
    trip_id bigint not null
        references public.public_trips (id) on delete cascade,
    position integer not null check (position > 0),
    location_id bigint not null
        references public.locations (id) on delete restrict,
    days integer not null check (days > 0),
    highlights text[] not null default '{}',
    primary key (trip_id, position),
    constraint public_trip_stops_unique_location unique (trip_id, location_id)
);

create index if not exists public_trip_stops_location_idx
    on public.public_trip_stops (location_id);
create index if not exists public_trip_stops_trip_idx
    on public.public_trip_stops (trip_id);

alter table public.location_images enable row level security;
alter table public.public_trips enable row level security;
alter table public.public_trip_stops enable row level security;

drop policy if exists "Public can read location images" on public.location_images;
create policy "Public can read location images"
    on public.location_images for select
    using (true);

drop policy if exists "Public can read published trips" on public.public_trips;
create policy "Public can read published trips"
    on public.public_trips for select
    using (is_published);

drop policy if exists "Public can read stops of published trips" on public.public_trip_stops;
create policy "Public can read stops of published trips"
    on public.public_trip_stops for select
    using (
        exists (
            select 1
            from public.public_trips as trip
            where trip.id = public_trip_stops.trip_id
              and trip.is_published
        )
    );
