-- ============================================================================
-- Recruit: feature usage counters (free-tier limit enforcement)
-- ============================================================================

create table public.feature_usage (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid references public.profiles(id) on delete cascade,
  company_id uuid references public.companies(id) on delete cascade,
  feature_key text not null,
  count integer not null default 0,
  period_start date not null,
  check (
    (profile_id is not null and company_id is null) or
    (profile_id is null and company_id is not null)
  )
);

-- Postgres treats NULL <> NULL in a plain UNIQUE constraint, so a table-level
-- unique(profile_id, company_id, feature_key, period_start) would silently
-- allow duplicate rows whenever one of the two owner columns is NULL (which
-- is always, by the check constraint above). Two partial unique indexes
-- enforce the intended "one counter per owner per feature per period" rule.
create unique index feature_usage_profile_unique_idx
  on public.feature_usage(profile_id, feature_key, period_start)
  where profile_id is not null;

create unique index feature_usage_company_unique_idx
  on public.feature_usage(company_id, feature_key, period_start)
  where company_id is not null;

create index feature_usage_profile_idx on public.feature_usage(profile_id, feature_key, period_start);
create index feature_usage_company_idx on public.feature_usage(company_id, feature_key, period_start);

alter table public.feature_usage enable row level security;

create policy "feature_usage_select_own" on public.feature_usage for select to authenticated using (
  profile_id = auth.uid()
  or (company_id is not null and public.is_company_member(company_id))
  or public.is_platform_admin()
);

-- No INSERT/UPDATE/DELETE policy for clients: usage counters are only
-- incremented by the backend's direct Postgres connection (service role),
-- so a user cannot reset or inflate their own plan-limit counters.
