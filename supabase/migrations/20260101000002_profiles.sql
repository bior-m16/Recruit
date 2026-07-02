-- ============================================================================
-- Recruit: profiles (1:1 with auth.users) + role-based helper functions
-- ============================================================================

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  role text not null default 'candidate'
    check (role in ('candidate','employer','school_admin','platform_admin')),
  full_name text not null default '',
  headline text,
  bio text,
  avatar_url text,
  location text,
  account_status text not null default 'active' check (account_status in ('active','suspended')),
  subscription_status text not null default 'free'
    check (subscription_status in ('free','trial','active','past_due','canceled')),
  trial_ends_at timestamptz,
  search_vector tsvector,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.profiles is 'One row per auth.users identity; base profile shared by every role.';

create index profiles_role_idx on public.profiles(role);
create index profiles_location_idx on public.profiles(location);
create index profiles_full_name_trgm_idx on public.profiles using gin (full_name gin_trgm_ops);

create trigger set_profiles_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

alter table public.profiles enable row level security;

-- ----------------------------------------------------------------------------
-- Helper: is the current JWT holder a platform admin?
-- security definer + fixed search_path so it can read profiles regardless of
-- the caller's own RLS visibility, without being hijacked via search_path.
-- ----------------------------------------------------------------------------
create or replace function public.is_platform_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.profiles where id = auth.uid() and role = 'platform_admin'
  );
$$;

create policy "profiles_select_authenticated"
  on public.profiles for select
  to authenticated
  using (true);

create policy "profiles_insert_self"
  on public.profiles for insert
  to authenticated
  with check (id = auth.uid());

create policy "profiles_update_self_or_admin"
  on public.profiles for update
  to authenticated
  using (id = auth.uid() or public.is_platform_admin())
  with check (id = auth.uid() or public.is_platform_admin());

create policy "profiles_delete_admin"
  on public.profiles for delete
  to authenticated
  using (public.is_platform_admin());

-- ----------------------------------------------------------------------------
-- RLS can't express column-level restrictions, so a normal "update my own
-- profile" policy above would let any candidate promote themselves to
-- platform_admin or grant themselves a paid subscription. Close that hole
-- with a trigger that only platform admins can get past.
-- ----------------------------------------------------------------------------
create or replace function public.protect_profile_privileged_columns()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if not public.is_platform_admin() then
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

create trigger profiles_protect_privileged_columns
  before update on public.profiles
  for each row execute function public.protect_profile_privileged_columns();

-- ----------------------------------------------------------------------------
-- Auto-provision a profile row whenever a new Supabase Auth user signs up.
-- role/full_name are seeded from signup metadata (e.g. supabase.auth.signUp
-- options.data), defaulting to 'candidate' when unspecified.
-- ----------------------------------------------------------------------------
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, email, role, full_name)
  values (
    new.id,
    new.email,
    coalesce(new.raw_user_meta_data->>'role', 'candidate'),
    coalesce(new.raw_user_meta_data->>'full_name', '')
  );
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();
