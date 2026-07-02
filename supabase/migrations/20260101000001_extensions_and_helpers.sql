-- ============================================================================
-- Recruit: extensions + generic helpers used by every later migration
-- ============================================================================

create extension if not exists pgcrypto;   -- gen_random_uuid()
create extension if not exists pg_trgm;    -- fuzzy / trigram search
create extension if not exists unaccent;   -- accent-insensitive search

-- Supabase-managed projects already grant these to anon/authenticated by
-- default for tables created via the dashboard/CLI; declaring them here too
-- makes the migration set self-contained instead of relying on undocumented
-- project defaults. RLS policies (added per-table below) are what actually
-- restrict row visibility -- these grants only allow the *attempt*.
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public
  grant select, insert, update, delete on tables to anon, authenticated;
alter default privileges in schema public
  grant usage, select on sequences to anon, authenticated;
alter default privileges in schema public
  grant all on tables to service_role;
alter default privileges in schema public
  grant all on sequences to service_role;

-- Generic "touch updated_at" trigger, reused by most tables below.
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;
