-- ============================================================================
-- Recruit: companies + company membership/roles
-- ============================================================================

create table public.companies (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text unique,
  description text,
  logo_url text,
  website text,
  industry text,
  size text check (size in ('1-10','11-50','51-200','201-500','501-1000','1001-5000','5000+')),
  verification_status text not null default 'unverified'
    check (verification_status in ('unverified','pending','verified')),
  verified_at timestamptz,
  subscription_status text not null default 'free'
    check (subscription_status in ('free','trial','active','past_due','canceled')),
  trial_ends_at timestamptz,
  search_vector tsvector,
  created_by uuid not null references public.profiles(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index companies_name_trgm_idx on public.companies using gin (name gin_trgm_ops);
create index companies_verification_status_idx on public.companies(verification_status);
create index companies_created_by_idx on public.companies(created_by);

create trigger set_companies_updated_at
  before update on public.companies
  for each row execute function public.set_updated_at();

alter table public.companies enable row level security;

-- Company pages are public marketing surfaces, like the job board itself.
create policy "companies_select_all" on public.companies for select using (true);

create policy "companies_insert_authenticated" on public.companies for insert to authenticated
  with check (
    created_by = auth.uid()
    and exists (
      select 1 from public.profiles p
      where p.id = auth.uid() and p.role in ('employer','platform_admin')
    )
  );

-- Company members -----------------------------------------------------------
-- Declared here (table only) so the is_company_member() helper below can
-- reference it; RLS + policies for this table are set up further down,
-- after is_company_member() exists.
create table public.company_members (
  company_id uuid not null references public.companies(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  role text not null default 'member' check (role in ('owner','recruiter','member')),
  created_at timestamptz not null default now(),
  primary key (company_id, profile_id)
);

create index company_members_profile_idx on public.company_members(profile_id);

-- ----------------------------------------------------------------------------
-- Helper: does the current user belong to this company with one of the given
-- roles? Defaults to "any member" when no roles are specified.
-- ----------------------------------------------------------------------------
create or replace function public.is_company_member(
  target_company_id uuid,
  allowed_roles text[] default array['owner','recruiter','member']
)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.company_members
    where company_id = target_company_id
      and profile_id = auth.uid()
      and role = any(allowed_roles)
  );
$$;

create policy "companies_update_managers" on public.companies for update to authenticated
  using (public.is_company_member(id, array['owner','recruiter']) or public.is_platform_admin())
  with check (public.is_company_member(id, array['owner','recruiter']) or public.is_platform_admin());

create policy "companies_delete_owner" on public.companies for delete to authenticated
  using (public.is_company_member(id, array['owner']) or public.is_platform_admin());

-- Same reasoning as profiles: verification/subscription fields must not be
-- self-service for a company owner, only for platform admins.
create or replace function public.protect_company_privileged_columns()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if not public.is_platform_admin() then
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

create trigger companies_protect_privileged_columns
  before update on public.companies
  for each row execute function public.protect_company_privileged_columns();

alter table public.company_members enable row level security;

create policy "company_members_select_authenticated" on public.company_members
  for select to authenticated using (true);

create policy "company_members_insert_managers" on public.company_members for insert to authenticated
  with check (public.is_company_member(company_id, array['owner','recruiter']) or public.is_platform_admin());

create policy "company_members_update_owner" on public.company_members for update to authenticated
  using (public.is_company_member(company_id, array['owner']) or public.is_platform_admin())
  with check (public.is_company_member(company_id, array['owner']) or public.is_platform_admin());

create policy "company_members_delete_self_or_owner" on public.company_members for delete to authenticated
  using (
    profile_id = auth.uid()
    or public.is_company_member(company_id, array['owner'])
    or public.is_platform_admin()
  );

-- The creator of a company is auto-enrolled as its owner; this is what lets
-- company_members_insert_managers require an existing owner/recruiter for
-- every *subsequent* insert without a chicken-and-egg problem for the first.
create or replace function public.handle_new_company()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.company_members (company_id, profile_id, role)
  values (new.id, new.created_by, 'owner');
  return new;
end;
$$;

create trigger on_company_created
  after insert on public.companies
  for each row execute function public.handle_new_company();
