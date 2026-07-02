-- ============================================================================
-- Recruit: trust & safety (reports, moderation actions)
-- ============================================================================

-- target_type/target_id is a genuine polymorphic reference spanning
-- posts/jobs/messages/profiles/comments, so it is intentionally not an
-- enforced FK; integrity here is the app's responsibility (a standard,
-- accepted tradeoff for moderation/audit tables). Both posts and jobs
-- already carry the visibility_status column this flow drives.
create table public.reports (
  id uuid primary key default gen_random_uuid(),
  reporter_id uuid not null references public.profiles(id) on delete cascade,
  target_type text not null check (target_type in ('post','job','message','profile','comment')),
  target_id uuid not null,
  reason text not null,
  details text,
  status text not null default 'open' check (status in ('open','under_review','resolved','dismissed')),
  created_at timestamptz not null default now(),
  resolved_at timestamptz
);

create index reports_target_idx on public.reports(target_type, target_id);
create index reports_status_idx on public.reports(status);

alter table public.reports enable row level security;

create policy "reports_select_own_or_admin" on public.reports for select to authenticated
  using (reporter_id = auth.uid() or public.is_platform_admin());

create policy "reports_insert_self" on public.reports for insert to authenticated
  with check (reporter_id = auth.uid());

create policy "reports_update_admin" on public.reports for update to authenticated
  using (public.is_platform_admin())
  with check (public.is_platform_admin());

-- Moderation actions (internal audit log) ----------------------------------
create table public.moderation_actions (
  id uuid primary key default gen_random_uuid(),
  target_type text not null check (target_type in ('post','job','message','profile','comment')),
  target_id uuid not null,
  action text not null check (action in ('limited_reach','restored','removed','account_suspended','account_reinstated')),
  admin_id uuid not null references public.profiles(id),
  notes text,
  created_at timestamptz not null default now()
);

create index moderation_actions_target_idx on public.moderation_actions(target_type, target_id);

alter table public.moderation_actions enable row level security;

create policy "moderation_actions_admin_only" on public.moderation_actions for all to authenticated
  using (public.is_platform_admin())
  with check (public.is_platform_admin() and admin_id = auth.uid());
