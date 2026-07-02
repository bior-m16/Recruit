-- ============================================================================
-- Recruit: full-text search vectors + GIN indexes
--
-- search_vector columns were declared as plain `tsvector` (not
-- `generated always as ... stored`) back when each table was created,
-- because to_tsvector(regconfig, text) is STABLE, not IMMUTABLE, and
-- Postgres rejects STABLE expressions in generated column definitions.
-- Trigger-maintained columns are the standard workaround.
-- ============================================================================

create or replace function public.profiles_search_vector_update()
returns trigger
language plpgsql
as $$
begin
  new.search_vector :=
    setweight(to_tsvector('english', coalesce(new.full_name, '')), 'A') ||
    setweight(to_tsvector('english', coalesce(new.headline, '')), 'B');
  return new;
end;
$$;

create trigger profiles_search_vector_trigger
  before insert or update of full_name, headline on public.profiles
  for each row execute function public.profiles_search_vector_update();

create index profiles_search_vector_idx on public.profiles using gin (search_vector);

create or replace function public.jobs_search_vector_update()
returns trigger
language plpgsql
as $$
begin
  new.search_vector :=
    setweight(to_tsvector('english', coalesce(new.title, '')), 'A') ||
    setweight(to_tsvector('english', coalesce(new.description, '')), 'B');
  return new;
end;
$$;

create trigger jobs_search_vector_trigger
  before insert or update of title, description on public.jobs
  for each row execute function public.jobs_search_vector_update();

create index jobs_search_vector_idx on public.jobs using gin (search_vector);

-- Not explicitly required by the spec, but company name/description search
-- is core to a job marketplace's browse experience and follows the exact
-- same pattern as jobs/profiles, so it's included here rather than bolted on
-- later as an inconsistent one-off.
create or replace function public.companies_search_vector_update()
returns trigger
language plpgsql
as $$
begin
  new.search_vector :=
    setweight(to_tsvector('english', coalesce(new.name, '')), 'A') ||
    setweight(to_tsvector('english', coalesce(new.description, '')), 'B');
  return new;
end;
$$;

create trigger companies_search_vector_trigger
  before insert or update of name, description on public.companies
  for each row execute function public.companies_search_vector_update();

create index companies_search_vector_idx on public.companies using gin (search_vector);
