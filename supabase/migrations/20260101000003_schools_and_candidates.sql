-- ============================================================================
-- Recruit: schools, school admins, candidate profiles, skills, education
-- ============================================================================

-- Schools ---------------------------------------------------------------
create table public.schools (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  domain text unique,
  logo_url text,
  verified boolean not null default false,
  created_at timestamptz not null default now()
);

create index schools_name_trgm_idx on public.schools using gin (name gin_trgm_ops);

alter table public.schools enable row level security;

-- Schools power a pre-signup picker, so they're readable without auth.
create policy "schools_select_all" on public.schools for select using (true);

create policy "schools_write_admin" on public.schools for all
  to authenticated
  using (public.is_platform_admin())
  with check (public.is_platform_admin());

-- ----------------------------------------------------------------------------
-- Not in the original spec: school_admin is a profile role, but nothing tied
-- an admin to a *specific* school. Added this join table (mirrors
-- company_members) so RLS on school-hosted events and affiliation
-- verification has something concrete to check. School admin appointment is
-- kept platform_admin-only for now (schools onboarding is curated).
-- ----------------------------------------------------------------------------
create table public.school_admins (
  school_id uuid not null references public.schools(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  role text not null default 'admin' check (role in ('admin')),
  created_at timestamptz not null default now(),
  primary key (school_id, profile_id)
);

create index school_admins_profile_idx on public.school_admins(profile_id);

alter table public.school_admins enable row level security;

create or replace function public.is_school_admin(target_school_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.school_admins
    where school_id = target_school_id and profile_id = auth.uid()
  );
$$;

create policy "school_admins_select_authenticated" on public.school_admins
  for select to authenticated using (true);

create policy "school_admins_write_admin" on public.school_admins for all
  to authenticated
  using (public.is_platform_admin())
  with check (public.is_platform_admin());

-- Candidate profiles ------------------------------------------------------
create table public.candidate_profiles (
  id uuid primary key references public.profiles(id) on delete cascade,
  resume_url text,
  portfolio_urls text[] not null default '{}',
  open_to_work boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index candidate_profiles_open_to_work_idx on public.candidate_profiles(open_to_work) where open_to_work;

create trigger set_candidate_profiles_updated_at
  before update on public.candidate_profiles
  for each row execute function public.set_updated_at();

alter table public.candidate_profiles enable row level security;

-- Row-level visibility is intentionally open (candidates need to be
-- discoverable by employers). resume_url only *points* at a Storage object;
-- the actual file is gated by the private "resumes" bucket policy, which is
-- the real access boundary the product spec asks for.
create policy "candidate_profiles_select_authenticated" on public.candidate_profiles
  for select to authenticated using (true);

create policy "candidate_profiles_write_self" on public.candidate_profiles for all
  to authenticated
  using (id = auth.uid())
  with check (id = auth.uid());

-- Skills --------------------------------------------------------------------
-- Modeled as a normalized reference table + join table (spec allowed either
-- array or join table) so the recommendation service can match/aggregate on
-- skill_id instead of fuzzy-matching free-text arrays.
create table public.skills (
  id uuid primary key default gen_random_uuid(),
  name text not null unique,
  created_at timestamptz not null default now()
);

create index skills_name_trgm_idx on public.skills using gin (name gin_trgm_ops);

alter table public.skills enable row level security;

create policy "skills_select_all" on public.skills for select to authenticated using (true);
create policy "skills_insert_authenticated" on public.skills for insert to authenticated with check (true);
create policy "skills_update_admin" on public.skills for update to authenticated
  using (public.is_platform_admin()) with check (public.is_platform_admin());
create policy "skills_delete_admin" on public.skills for delete to authenticated
  using (public.is_platform_admin());

create table public.candidate_skills (
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  skill_id uuid not null references public.skills(id) on delete cascade,
  proficiency text check (proficiency in ('beginner','intermediate','advanced','expert')),
  created_at timestamptz not null default now(),
  primary key (candidate_id, skill_id)
);

create index candidate_skills_skill_idx on public.candidate_skills(skill_id);

alter table public.candidate_skills enable row level security;

create policy "candidate_skills_select_authenticated" on public.candidate_skills
  for select to authenticated using (true);

create policy "candidate_skills_write_self" on public.candidate_skills for all
  to authenticated
  using (candidate_id = auth.uid())
  with check (candidate_id = auth.uid());

-- Education history -----------------------------------------------------
-- A candidate can have multiple entries, so this is a join table rather than
-- flat columns on candidate_profiles. school_id links to a known school for
-- verification/search; school_name covers institutions not in our directory.
create table public.education_history (
  id uuid primary key default gen_random_uuid(),
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  school_id uuid references public.schools(id),
  school_name text,
  degree text,
  field_of_study text,
  start_date date,
  end_date date,
  is_current boolean not null default false,
  created_at timestamptz not null default now(),
  constraint education_history_school_reference check (school_id is not null or school_name is not null)
);

create index education_history_candidate_idx on public.education_history(candidate_id);
create index education_history_school_idx on public.education_history(school_id);

alter table public.education_history enable row level security;

create policy "education_history_select_authenticated" on public.education_history
  for select to authenticated using (true);

create policy "education_history_write_self" on public.education_history for all
  to authenticated
  using (candidate_id = auth.uid())
  with check (candidate_id = auth.uid());

-- Candidate <-> school affiliations (optional, not required for signup) ---
create table public.candidate_school_affiliations (
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  school_id uuid not null references public.schools(id) on delete cascade,
  verified boolean not null default false,
  created_at timestamptz not null default now(),
  primary key (candidate_id, school_id)
);

create index candidate_school_affiliations_school_idx on public.candidate_school_affiliations(school_id);

alter table public.candidate_school_affiliations enable row level security;

create policy "csa_select_authenticated" on public.candidate_school_affiliations
  for select to authenticated using (true);

-- Candidates can self-claim an affiliation, but only unverified; flipping
-- verified to true requires a school admin or platform admin.
create policy "csa_insert_self_unverified" on public.candidate_school_affiliations
  for insert to authenticated
  with check (candidate_id = auth.uid() and verified = false);

create policy "csa_update_admin" on public.candidate_school_affiliations
  for update to authenticated
  using (public.is_school_admin(school_id) or public.is_platform_admin())
  with check (public.is_school_admin(school_id) or public.is_platform_admin());

create policy "csa_delete_self_or_admin" on public.candidate_school_affiliations
  for delete to authenticated
  using (candidate_id = auth.uid() or public.is_school_admin(school_id) or public.is_platform_admin());
