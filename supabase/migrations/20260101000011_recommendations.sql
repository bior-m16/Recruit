-- ============================================================================
-- Recruit: recommendation-supporting data (preferences + cached scores)
-- ============================================================================

create table public.candidate_preferences (
  candidate_id uuid primary key references public.candidate_profiles(id) on delete cascade,
  desired_roles text[] not null default '{}',
  desired_locations text[] not null default '{}',
  min_salary numeric(12,2),
  max_salary numeric(12,2),
  pay_currency text not null default 'USD',
  industries text[] not null default '{}',
  employment_types text[] not null default '{}',
  remote_ok boolean not null default false,
  updated_at timestamptz not null default now()
);

create trigger set_candidate_preferences_updated_at
  before update on public.candidate_preferences
  for each row execute function public.set_updated_at();

alter table public.candidate_preferences enable row level security;

create policy "candidate_preferences_owner_only" on public.candidate_preferences for all to authenticated
  using (candidate_id = auth.uid())
  with check (candidate_id = auth.uid());

-- Cache table so recommendations aren't recomputed on every page load; the
-- recommendation service (backend, direct Postgres connection) is the only
-- writer of score/generated_at/surfaced_at. Candidates may only dismiss.
create table public.job_recommendations (
  id uuid primary key default gen_random_uuid(),
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  score numeric(6,4) not null,
  generated_at timestamptz not null default now(),
  surfaced_at timestamptz,
  dismissed boolean not null default false,
  unique (candidate_id, job_id)
);

create index job_recommendations_candidate_idx on public.job_recommendations(candidate_id, score desc);

alter table public.job_recommendations enable row level security;

create policy "job_recommendations_select_own" on public.job_recommendations for select to authenticated
  using (candidate_id = auth.uid());

create policy "job_recommendations_update_own" on public.job_recommendations for update to authenticated
  using (candidate_id = auth.uid())
  with check (candidate_id = auth.uid());
