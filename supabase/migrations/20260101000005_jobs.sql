-- ============================================================================
-- Recruit: jobs, school-targeted visibility, application questions,
-- applications, application answers, saved jobs
-- ============================================================================

create table public.jobs (
  id uuid primary key default gen_random_uuid(),
  company_id uuid not null references public.companies(id) on delete cascade,
  title text not null,
  description text not null,
  location text,
  employment_type text not null
    check (employment_type in ('full_time','part_time','internship','contract','temporary')),
  pay_min numeric(12,2),
  pay_max numeric(12,2),
  pay_currency text not null default 'USD',
  status text not null default 'draft' check (status in ('draft','open','closed')),
  visibility text not null default 'public' check (visibility in ('public','school_targeted')),
  visibility_status text not null default 'normal'
    check (visibility_status in ('normal','limited_reach','removed')),
  application_deadline timestamptz,
  is_featured boolean not null default false,
  applicant_count integer not null default 0,
  view_count integer not null default 0,
  search_vector tsvector,
  created_by uuid not null references public.profiles(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint jobs_pay_range check (pay_min is null or pay_max is null or pay_min <= pay_max)
);

create index jobs_company_idx on public.jobs(company_id);
create index jobs_status_idx on public.jobs(status);
create index jobs_visibility_idx on public.jobs(visibility);
create index jobs_created_at_idx on public.jobs(created_at desc);
create index jobs_employment_type_idx on public.jobs(employment_type);
create index jobs_title_trgm_idx on public.jobs using gin (title gin_trgm_ops);
-- Covers the hot path: the public "open jobs" feed, newest first.
create index jobs_open_public_feed_idx on public.jobs(created_at desc)
  where status = 'open' and visibility_status <> 'removed';

create trigger set_jobs_updated_at
  before update on public.jobs
  for each row execute function public.set_updated_at();

-- Join table for school-targeted job visibility. Declared before the jobs
-- RLS policies below because the select policy needs to query it.
create table public.job_school_targets (
  job_id uuid not null references public.jobs(id) on delete cascade,
  school_id uuid not null references public.schools(id) on delete cascade,
  primary key (job_id, school_id)
);

create index job_school_targets_school_idx on public.job_school_targets(school_id);

alter table public.jobs enable row level security;
alter table public.job_school_targets enable row level security;

-- Logged-in visibility: open+public jobs, open+school-targeted jobs for
-- verified affiliates of a targeted school, or anything at your own company.
create policy "jobs_select_scoped" on public.jobs for select to authenticated using (
  (
    status = 'open' and visibility_status <> 'removed' and (
      visibility = 'public'
      or exists (
        select 1
        from public.job_school_targets jst
        join public.candidate_school_affiliations csa on csa.school_id = jst.school_id
        where jst.job_id = jobs.id and csa.candidate_id = auth.uid() and csa.verified = true
      )
    )
  )
  or public.is_company_member(company_id)
  or public.is_platform_admin()
);

-- Logged-out visibility: only fully public, normal-visibility open jobs
-- (supports SEO / browse-before-signup).
create policy "jobs_select_public_open" on public.jobs for select to anon using (
  status = 'open' and visibility_status = 'normal' and visibility = 'public'
);

create policy "jobs_insert_managers" on public.jobs for insert to authenticated
  with check (public.is_company_member(company_id, array['owner','recruiter']) and created_by = auth.uid());

create policy "jobs_update_managers_or_admin" on public.jobs for update to authenticated
  using (public.is_company_member(company_id, array['owner','recruiter']) or public.is_platform_admin())
  with check (public.is_company_member(company_id, array['owner','recruiter']) or public.is_platform_admin());

create policy "jobs_delete_managers_or_admin" on public.jobs for delete to authenticated
  using (public.is_company_member(company_id, array['owner','recruiter']) or public.is_platform_admin());

create policy "job_school_targets_select_authenticated" on public.job_school_targets
  for select to authenticated using (true);

-- Split into insert/update/delete (rather than "for all") on purpose: "for
-- all" also governs SELECT, and this policy's own subquery back into jobs
-- would then chain into jobs_select_scoped's subquery into
-- job_school_targets, producing infinite RLS recursion on every jobs read.
create policy "job_school_targets_insert_managers" on public.job_school_targets for insert to authenticated
  with check (
    exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  );

create policy "job_school_targets_update_managers" on public.job_school_targets for update to authenticated
  using (
    exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  )
  with check (
    exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  );

create policy "job_school_targets_delete_managers" on public.job_school_targets for delete to authenticated
  using (
    exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  );

-- Custom application questions per job --------------------------------------
create table public.job_questions (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null references public.jobs(id) on delete cascade,
  question_text text not null,
  question_type text not null default 'short_text'
    check (question_type in ('short_text','long_text','yes_no','multiple_choice')),
  options jsonb,
  is_required boolean not null default true,
  sort_order integer not null default 0
);

create index job_questions_job_idx on public.job_questions(job_id);

alter table public.job_questions enable row level security;

create policy "job_questions_select" on public.job_questions for select to authenticated using (
  exists (
    select 1 from public.jobs j
    where j.id = job_id
      and (
        (
          j.status = 'open' and j.visibility_status <> 'removed' and (
            j.visibility = 'public'
            or exists (
              select 1
              from public.job_school_targets jst
              join public.candidate_school_affiliations csa on csa.school_id = jst.school_id
              where jst.job_id = j.id and csa.candidate_id = auth.uid() and csa.verified = true
            )
          )
        )
        or public.is_company_member(j.company_id)
        or public.is_platform_admin()
      )
  )
);

create policy "job_questions_write_managers" on public.job_questions for all to authenticated
  using (
    exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  )
  with check (
    exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  );

-- Applications ----------------------------------------------------------
create table public.applications (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null references public.jobs(id) on delete cascade,
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  status text not null default 'applied'
    check (status in ('applied','under_review','interviewing','offer','rejected','withdrawn')),
  resume_url_snapshot text,
  cover_note text,
  applied_at timestamptz not null default now(),
  status_updated_at timestamptz not null default now(),
  unique (job_id, candidate_id)
);

create index applications_job_idx on public.applications(job_id);
create index applications_candidate_idx on public.applications(candidate_id);
create index applications_status_idx on public.applications(status);

create or replace function public.set_application_status_updated_at()
returns trigger
language plpgsql
as $$
begin
  if new.status is distinct from old.status then
    new.status_updated_at = now();
  end if;
  return new;
end;
$$;

create trigger applications_status_updated_at
  before update on public.applications
  for each row execute function public.set_application_status_updated_at();

-- Cached counter: avoids a COUNT(*) join against applications every time a
-- job card or employer pipeline view renders "N applicants".
create or replace function public.maintain_job_applicant_count()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'INSERT' then
    update public.jobs set applicant_count = applicant_count + 1 where id = new.job_id;
  elsif tg_op = 'DELETE' then
    update public.jobs set applicant_count = greatest(applicant_count - 1, 0) where id = old.job_id;
  end if;
  return null;
end;
$$;

create trigger applications_maintain_job_count
  after insert or delete on public.applications
  for each row execute function public.maintain_job_applicant_count();

alter table public.applications enable row level security;

create policy "applications_select_candidate_or_company" on public.applications for select to authenticated using (
  candidate_id = auth.uid()
  or exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id))
  or public.is_platform_admin()
);

create policy "applications_insert_candidate" on public.applications for insert to authenticated
  with check (candidate_id = auth.uid());

-- Both the candidate (e.g. withdrawing) and hiring team (status changes) can
-- update a row; the app layer is expected to restrict which status
-- transitions a candidate-driven update may make.
create policy "applications_update_candidate_or_company" on public.applications for update to authenticated
  using (
    candidate_id = auth.uid()
    or exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  )
  with check (
    candidate_id = auth.uid()
    or exists (select 1 from public.jobs j where j.id = job_id and public.is_company_member(j.company_id, array['owner','recruiter']))
    or public.is_platform_admin()
  );

create policy "applications_delete_candidate_or_admin" on public.applications for delete to authenticated
  using (candidate_id = auth.uid() or public.is_platform_admin());

-- Application answers -----------------------------------------------------
create table public.application_answers (
  id uuid primary key default gen_random_uuid(),
  application_id uuid not null references public.applications(id) on delete cascade,
  job_question_id uuid not null references public.job_questions(id) on delete cascade,
  answer_text text,
  created_at timestamptz not null default now(),
  unique (application_id, job_question_id)
);

create index application_answers_application_idx on public.application_answers(application_id);

alter table public.application_answers enable row level security;

create policy "application_answers_select" on public.application_answers for select to authenticated using (
  exists (
    select 1 from public.applications a
    where a.id = application_id
      and (
        a.candidate_id = auth.uid()
        or exists (select 1 from public.jobs j where j.id = a.job_id and public.is_company_member(j.company_id))
      )
  )
  or public.is_platform_admin()
);

create policy "application_answers_insert_candidate" on public.application_answers for insert to authenticated
  with check (exists (select 1 from public.applications a where a.id = application_id and a.candidate_id = auth.uid()));

-- Saved jobs ---------------------------------------------------------------
create table public.saved_jobs (
  candidate_id uuid not null references public.candidate_profiles(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  saved_at timestamptz not null default now(),
  primary key (candidate_id, job_id)
);

create index saved_jobs_job_idx on public.saved_jobs(job_id);

alter table public.saved_jobs enable row level security;

create policy "saved_jobs_owner_only" on public.saved_jobs for all to authenticated
  using (candidate_id = auth.uid())
  with check (candidate_id = auth.uid());
