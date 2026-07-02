-- ============================================================================
-- Recruit: events + RSVPs
-- ============================================================================

-- Host is modeled as two nullable FKs with a check constraint (exactly one
-- set) rather than a generic host_type/host_id pair, so referential
-- integrity for the host is enforced by the database, not the app.
create table public.events (
  id uuid primary key default gen_random_uuid(),
  company_id uuid references public.companies(id) on delete cascade,
  school_id uuid references public.schools(id) on delete cascade,
  title text not null,
  description text,
  event_type text not null check (event_type in ('virtual','in_person')),
  start_time timestamptz not null,
  end_time timestamptz,
  location_or_link text,
  created_by uuid not null references public.profiles(id),
  created_at timestamptz not null default now(),
  check (
    (company_id is not null and school_id is null) or
    (company_id is null and school_id is not null)
  )
);

create index events_company_idx on public.events(company_id);
create index events_school_idx on public.events(school_id);
create index events_start_time_idx on public.events(start_time);

alter table public.events enable row level security;

create policy "events_select_all" on public.events for select using (true);

create policy "events_insert_managers" on public.events for insert to authenticated with check (
  (company_id is not null and public.is_company_member(company_id, array['owner','recruiter']))
  or (school_id is not null and public.is_school_admin(school_id))
  or public.is_platform_admin()
);

create policy "events_update_managers" on public.events for update to authenticated using (
  (company_id is not null and public.is_company_member(company_id, array['owner','recruiter']))
  or (school_id is not null and public.is_school_admin(school_id))
  or public.is_platform_admin()
) with check (
  (company_id is not null and public.is_company_member(company_id, array['owner','recruiter']))
  or (school_id is not null and public.is_school_admin(school_id))
  or public.is_platform_admin()
);

create policy "events_delete_managers" on public.events for delete to authenticated using (
  (company_id is not null and public.is_company_member(company_id, array['owner','recruiter']))
  or (school_id is not null and public.is_school_admin(school_id))
  or public.is_platform_admin()
);

-- Event RSVPs -------------------------------------------------------------
create table public.event_rsvps (
  event_id uuid not null references public.events(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  rsvp_status text not null default 'interested' check (rsvp_status in ('going','interested','not_going')),
  created_at timestamptz not null default now(),
  primary key (event_id, profile_id)
);

create index event_rsvps_profile_idx on public.event_rsvps(profile_id);

alter table public.event_rsvps enable row level security;

create policy "event_rsvps_select_authenticated" on public.event_rsvps for select to authenticated using (true);

create policy "event_rsvps_write_self" on public.event_rsvps for all to authenticated
  using (profile_id = auth.uid())
  with check (profile_id = auth.uid());
