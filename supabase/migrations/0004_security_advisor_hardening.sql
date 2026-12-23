-- Smart Trip Planner security advisor hardening.
-- Apply after 0003_saved_trips.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0004_security_advisor_hardening.sql
--
-- 1. Make public.shared_trips a security_invoker view so callers never inherit
--    the view owner's privileges. Public rows are exposed through an explicit
--    RLS policy, and column-level grants on saved_trips keep user_id private
--    from both anonymous and signed-in API callers.
-- 2. Restrict execute privileges on Supabase's auto-RLS event trigger helper
--    (public.rls_auto_enable) when it exists in the project.
-- 3. Remove redundant indexes flagged by the performance advisor. Indexes that
--    back constraints, foreign-key lookups, share-token lookups and owner
--    listing remain in place.

begin;

alter view public.shared_trips
    set (security_invoker = true, security_barrier = true);

drop policy if exists "Public can read shared trips" on public.saved_trips;
create policy "Public can read shared trips"
    on public.saved_trips for select
    to anon, authenticated
    using (is_public);

revoke select on table public.saved_trips from anon, authenticated;
revoke insert, update, delete on table public.saved_trips from anon;
grant select (
    id,
    title,
    request,
    plan,
    selected_option_id,
    start_date,
    is_public,
    share_token,
    created_at,
    updated_at
) on public.saved_trips to anon, authenticated;

do $$
begin
    if to_regprocedure('public.rls_auto_enable()') is not null then
        revoke execute on function public.rls_auto_enable() from public, anon, authenticated;
    end if;
end
$$;

drop index if exists public.transport_routes_from_idx;
drop index if exists public.hotels_location_idx;
drop index if exists public.activities_location_idx;
drop index if exists public.activities_tags_idx;
drop index if exists public.location_images_location_idx;
drop index if exists public.public_trips_published_idx;
drop index if exists public.public_trip_stops_trip_idx;
drop index if exists public.saved_trips_public_idx;

notify pgrst, 'reload schema';

commit;
