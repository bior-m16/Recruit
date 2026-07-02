-- ============================================================================
-- Recruit: notifications
-- ============================================================================

create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid not null references public.profiles(id) on delete cascade,
  type text not null,
  payload jsonb not null default '{}'::jsonb,
  read_at timestamptz,
  created_at timestamptz not null default now()
);

create index notifications_profile_idx on public.notifications(profile_id, created_at desc);
create index notifications_unread_idx on public.notifications(profile_id) where read_at is null;

alter table public.notifications enable row level security;

create policy "notifications_select_own" on public.notifications for select to authenticated
  using (profile_id = auth.uid());

create policy "notifications_update_own" on public.notifications for update to authenticated
  using (profile_id = auth.uid())
  with check (profile_id = auth.uid());

-- No INSERT/DELETE policy for the authenticated role on purpose:
-- notifications are system-generated (new message, application status
-- change, etc.) by the FastAPI backend over its direct Postgres/service-role
-- connection, which bypasses RLS entirely. Clients only ever read/ack them.
