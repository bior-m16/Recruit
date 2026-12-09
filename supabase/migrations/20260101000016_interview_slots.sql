-- ============================================================================
-- Recruit: interview scheduling
--
-- Once an application is in the "interviewing" stage, the hiring team offers
-- one or more time slots and the candidate books one. A slot is 'open' until
-- the candidate books it, and 'cancelled' when the hiring team withdraws it.
-- At most one slot per application can be booked at a time; the other open
-- slots stay on offer so a candidate can release a booking and pick again.
-- ============================================================================

create table public.interview_slots (
  id uuid primary key default gen_random_uuid(),
  application_id uuid not null references public.applications(id) on delete cascade,
  starts_at timestamptz not null,
  duration_minutes integer not null default 30
    check (duration_minutes between 10 and 480),
  location text,           -- video link, phone number or address
  status text not null default 'open' check (status in ('open','booked','cancelled')),
  booked_at timestamptz,
  created_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default now()
);

create index interview_slots_application_idx on public.interview_slots(application_id, starts_at);

-- The database, not just the API, guarantees a single booking per application
-- (two concurrent "book" requests can't both win).
create unique index interview_slots_one_booking_idx
  on public.interview_slots(application_id) where status = 'booked';

alter table public.interview_slots enable row level security;

create policy "interview_slots_select_candidate_or_company" on public.interview_slots
  for select to authenticated using (
    exists (
      select 1 from public.applications a join public.jobs j on j.id = a.job_id
      where a.id = application_id
        and (a.candidate_id = auth.uid() or public.is_company_member(j.company_id))
    )
    or public.is_platform_admin()
  );

create policy "interview_slots_write_company" on public.interview_slots
  for all to authenticated using (
    exists (
      select 1 from public.applications a join public.jobs j on j.id = a.job_id
      where a.id = application_id
        and public.is_company_member(j.company_id, array['owner','recruiter'])
    )
    or public.is_platform_admin()
  ) with check (
    exists (
      select 1 from public.applications a join public.jobs j on j.id = a.job_id
      where a.id = application_id
        and public.is_company_member(j.company_id, array['owner','recruiter'])
    )
    or public.is_platform_admin()
  );

-- Candidates book and release slots through the API (service context), so no
-- candidate write policy is needed here.
