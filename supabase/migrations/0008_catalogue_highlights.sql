-- Smart Trip Planner Phase 7 enrichment: curated "Places to explore" highlights.
--
-- Apply after 0007_catalogue_ingestion_tiers.sql in the Supabase SQL Editor or with:
--   psql "$DATABASE_URL" -f supabase/migrations/0008_catalogue_highlights.sql
--
-- Each location may carry up to six bounded editorial highlights. Highlights are
-- part of the standard/basic destination profile (not deep hotel/activity rows),
-- inherit the location's public licence/provenance fields, and each item must
-- carry its own public source_url through validated ingestion. No image blobs
-- or timetable dumps are stored here.

begin;

alter table public.locations
    add column if not exists highlights jsonb not null default '[]'::jsonb;

alter table public.locations
    drop constraint if exists locations_highlights_valid;
alter table public.locations
    add constraint locations_highlights_valid check (
        jsonb_typeof(highlights) = 'array'
        and jsonb_array_length(
            case
                when jsonb_typeof(highlights) = 'array' then highlights
                else '[]'::jsonb
            end
        ) <= 6
    );

notify pgrst, 'reload schema';

commit;
