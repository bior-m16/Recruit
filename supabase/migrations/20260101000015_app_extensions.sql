-- ============================================================================
-- Recruit: app-layer extensions for the product build (Prompt #2)
--
-- Adds tables/columns required by app features that were out of scope for the
-- pure data-model pass: work experience, saved searches with alerts, user
-- blocking, profile-view tracking, skill endorsements, notification
-- preferences, richer job fields (work mode, qualifications), employer
-- verification submissions, configurable moderation settings, and the
-- auto-limit-reach trigger driven by report volume.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- The privileged-column guard triggers from the schema pass assumed every
-- writer is a JWT-bearing Supabase client. The FastAPI backend connects to
-- Postgres directly (service context, no JWT), where auth.uid() is NULL --
-- and it must be able to manage subscription/verification state (trial
-- expiry job, admin approval endpoints). Allow the NULL-uid trusted context
-- through; end-user requests always carry a uid and stay restricted.
-- ----------------------------------------------------------------------------
create or replace function public.protect_profile_privileged_columns()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is not null and not public.is_platform_admin() then
    if new.role is distinct from old.role
       or new.account_status is distinct from old.account_status
       or new.subscription_status is distinct from old.subscription_status
       or new.trial_ends_at is distinct from old.trial_ends_at then
      raise exception 'Only platform admins may change role, account_status, subscription_status or trial_ends_at';
    end if;
  end if;
  return new;
end;
$$;

create or replace function public.protect_company_privileged_columns()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is not null and not public.is_platform_admin() then
    if new.verification_status is distinct from old.verification_status
       or new.verified_at is distinct from old.verified_at
       or new.subscription_status is distinct from old.subscription_status
       or new.trial_ends_at is distinct from old.trial_ends_at then
      raise exception 'Only platform admins may change verification or subscription fields';
    end if;
  end if;
  return new;
end;
$$;

-- ----------------------------------------------------------------------------
-- Profiles: per-user notification preferences (email toggles etc.)
-- ----------------------------------------------------------------------------
alter table public.profiles
  add column notification_prefs jsonb not null default '{}'::jsonb;

-- ----------------------------------------------------------------------------
-- Jobs: work mode + qualifications (Prompt #2 posting fields)
-- ----------------------------------------------------------------------------
alter table public.jobs
  add column work_mode text not null default 'onsite'
    check (work_mode in ('onsite','remote','hybrid')),
  add column qualifications text;

create index jobs_work_mode_idx on public.jobs(work_mode);

-- ----------------------------------------------------------------------------
-- Companies: employer verification submission details (reviewed by admins)
-- ----------------------------------------------------------------------------
alter table public.companies
  add column verification_note text,
  add column verification_documents text[] not null default '{}',
  add column verification_submitted_at timestamptz;

-- ----------------------------------------------------------------------------
-- Work experience (profile builder)
-- ----------------------------------------------------------------------------
create table public.work_experiences (
  id uuid primary key default gen_random_uuid(),
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  company_name text not null,
  title text not null,
  location text,
  start_date date,
  end_date date,
  is_current boolean not null default false,
  description text,
  created_at timestamptz not null default now()
);

create index work_experiences_candidate_idx on public.work_experiences(candidate_id);

alter table public.work_experiences enable row level security;

create policy "work_experiences_select_authenticated" on public.work_experiences
  for select to authenticated using (true);

create policy "work_experiences_write_self" on public.work_experiences for all to authenticated
  using (candidate_id = auth.uid())
  with check (candidate_id = auth.uid());

-- ----------------------------------------------------------------------------
-- Saved searches with alerts (free tier: limited count, enforced in app)
-- ----------------------------------------------------------------------------
create table public.saved_searches (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid not null references public.profiles(id) on delete cascade,
  name text not null,
  query text not null default '',
  filters jsonb not null default '{}'::jsonb,
  alerts_enabled boolean not null default true,
  last_alerted_at timestamptz,
  created_at timestamptz not null default now()
);

create index saved_searches_profile_idx on public.saved_searches(profile_id);

alter table public.saved_searches enable row level security;

create policy "saved_searches_owner_only" on public.saved_searches for all to authenticated
  using (profile_id = auth.uid())
  with check (profile_id = auth.uid());

-- ----------------------------------------------------------------------------
-- User blocking
-- ----------------------------------------------------------------------------
create table public.blocks (
  blocker_id uuid not null references public.profiles(id) on delete cascade,
  blocked_id uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (blocker_id, blocked_id),
  check (blocker_id <> blocked_id)
);

create index blocks_blocked_idx on public.blocks(blocked_id);

alter table public.blocks enable row level security;

create policy "blocks_owner_only" on public.blocks for all to authenticated
  using (blocker_id = auth.uid())
  with check (blocker_id = auth.uid());

create or replace function public.is_blocked_between(a uuid, b uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.blocks
    where (blocker_id = a and blocked_id = b) or (blocker_id = b and blocked_id = a)
  );
$$;

-- ----------------------------------------------------------------------------
-- Profile views ("who viewed your profile" -- premium-gated read, app layer)
-- ----------------------------------------------------------------------------
create table public.profile_views (
  id uuid primary key default gen_random_uuid(),
  viewer_id uuid not null references public.profiles(id) on delete cascade,
  viewed_id uuid not null references public.profiles(id) on delete cascade,
  viewed_at timestamptz not null default now(),
  check (viewer_id <> viewed_id)
);

create index profile_views_viewed_idx on public.profile_views(viewed_id, viewed_at desc);

alter table public.profile_views enable row level security;

create policy "profile_views_insert_viewer" on public.profile_views for insert to authenticated
  with check (viewer_id = auth.uid());

create policy "profile_views_select_viewed" on public.profile_views for select to authenticated
  using (viewed_id = auth.uid());

-- ----------------------------------------------------------------------------
-- Skill endorsements (LinkedIn-style)
-- ----------------------------------------------------------------------------
create table public.skill_endorsements (
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  skill_id uuid not null references public.skills(id) on delete cascade,
  endorser_id uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (candidate_id, skill_id, endorser_id),
  check (endorser_id <> candidate_id)
);

create index skill_endorsements_endorser_idx on public.skill_endorsements(endorser_id);

alter table public.skill_endorsements enable row level security;

create policy "skill_endorsements_select_authenticated" on public.skill_endorsements
  for select to authenticated using (true);

create policy "skill_endorsements_insert_endorser" on public.skill_endorsements for insert to authenticated
  with check (endorser_id = auth.uid());

create policy "skill_endorsements_delete_endorser" on public.skill_endorsements for delete to authenticated
  using (endorser_id = auth.uid());

-- ----------------------------------------------------------------------------
-- ATS: hiring-team notes on applications (visible to the company, never to
-- the candidate)
-- ----------------------------------------------------------------------------
create table public.application_notes (
  id uuid primary key default gen_random_uuid(),
  application_id uuid not null references public.applications(id) on delete cascade,
  author_id uuid not null references public.profiles(id) on delete cascade,
  body text not null,
  created_at timestamptz not null default now()
);

create index application_notes_application_idx on public.application_notes(application_id);

alter table public.application_notes enable row level security;

create policy "application_notes_company_only" on public.application_notes for all to authenticated
  using (
    exists (
      select 1 from public.applications a
      join public.jobs j on j.id = a.job_id
      where a.id = application_id and public.is_company_member(j.company_id)
    )
  )
  with check (
    author_id = auth.uid()
    and exists (
      select 1 from public.applications a
      join public.jobs j on j.id = a.job_id
      where a.id = application_id and public.is_company_member(j.company_id)
    )
  );

-- ----------------------------------------------------------------------------
-- Platform settings (admin-configurable knobs: flag threshold, spam keywords)
-- ----------------------------------------------------------------------------
create table public.app_settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

alter table public.app_settings enable row level security;

create policy "app_settings_select_authenticated" on public.app_settings
  for select to authenticated using (true);

create policy "app_settings_write_admin" on public.app_settings for all to authenticated
  using (public.is_platform_admin())
  with check (public.is_platform_admin());

insert into public.app_settings (key, value) values
  ('moderation.flag_threshold', '3'::jsonb),
  ('moderation.spam_keywords', '["crypto giveaway","get rich quick","wire transfer","western union","click here now","100% guaranteed income"]'::jsonb)
on conflict (key) do nothing;

-- ----------------------------------------------------------------------------
-- Auto-moderation: when open reports on a post/job reach the configured
-- threshold, limit its reach immediately (feed/search deprioritization) and
-- leave it for the human moderation queue. Deliberately never auto-removes.
-- ----------------------------------------------------------------------------
create or replace function public.auto_limit_reported_content()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  threshold int;
  open_reports int;
begin
  select coalesce((value)::int, 3) into threshold
  from public.app_settings where key = 'moderation.flag_threshold';
  threshold := coalesce(threshold, 3);

  if new.target_type not in ('post','job') then
    return new;
  end if;

  select count(*) into open_reports
  from public.reports
  where target_type = new.target_type
    and target_id = new.target_id
    and status in ('open','under_review');

  if open_reports >= threshold then
    if new.target_type = 'post' then
      update public.posts set visibility_status = 'limited_reach'
      where id = new.target_id and visibility_status = 'normal';
    elsif new.target_type = 'job' then
      update public.jobs set visibility_status = 'limited_reach'
      where id = new.target_id and visibility_status = 'normal';
    end if;
  end if;

  return new;
end;
$$;

create trigger reports_auto_limit_content
  after insert on public.reports
  for each row execute function public.auto_limit_reported_content();
