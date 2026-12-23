-- Smart Trip Planner Phase 3: saved trips and sharing.
-- Apply after 0002_content_and_public_trips.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0003_saved_trips.sql
--
-- Rows belong to an authenticated Supabase Auth user. Guests can plan without an
-- account; saving requires sign-in. A trip is exposed publicly only when its owner
-- explicitly sets is_public = true, through the safe shared_trips view.

create table if not exists public.saved_trips (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null
        references auth.users (id) on delete cascade,
    title text not null
        check (char_length(btrim(title)) between 1 and 120),
    request jsonb not null
        check (jsonb_typeof(request) = 'object'),
    plan jsonb not null
        check (jsonb_typeof(plan) = 'object'),
    selected_option_id text,
    start_date date,
    is_public boolean not null default false,
    share_token uuid not null unique default gen_random_uuid(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists saved_trips_user_created_idx
    on public.saved_trips (user_id, created_at desc);
create index if not exists saved_trips_public_idx
    on public.saved_trips (is_public);

create or replace function public.saved_trips_set_updated_at()
returns trigger
language plpgsql
set search_path = public
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists saved_trips_set_updated_at on public.saved_trips;
create trigger saved_trips_set_updated_at
    before update on public.saved_trips
    for each row
    execute function public.saved_trips_set_updated_at();

alter table public.saved_trips enable row level security;

-- Owners can always read their own trips; other signed-in users cannot.
drop policy if exists "Owners can read saved trips" on public.saved_trips;
create policy "Owners can read saved trips"
    on public.saved_trips for select
    to authenticated
    using ((select auth.uid()) = user_id);

drop policy if exists "Owners can insert saved trips" on public.saved_trips;
create policy "Owners can insert saved trips"
    on public.saved_trips for insert
    to authenticated
    with check ((select auth.uid()) = user_id);

drop policy if exists "Owners can update saved trips" on public.saved_trips;
create policy "Owners can update saved trips"
    on public.saved_trips for update
    to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);

drop policy if exists "Owners can delete saved trips" on public.saved_trips;
create policy "Owners can delete saved trips"
    on public.saved_trips for delete
    to authenticated
    using ((select auth.uid()) = user_id);

-- Only signed-in users can use the table directly; anon has no table access.
revoke all on table public.saved_trips from public, anon, authenticated;
grant select, insert, update, delete on table public.saved_trips to authenticated;

-- Public sharing view: deliberately owned (definer) so anonymous visitors can
-- read only explicitly shared rows, and never the owner's user_id.
create or replace view public.shared_trips
with (security_barrier = true) as
select
    id,
    title,
    request,
    plan,
    selected_option_id,
    start_date,
    share_token,
    created_at,
    updated_at
from public.saved_trips
where is_public;

revoke all on table public.shared_trips from public, anon, authenticated;
grant select on table public.shared_trips to anon, authenticated;
