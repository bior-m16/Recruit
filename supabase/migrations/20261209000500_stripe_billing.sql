-- ============================================================================
-- Recruit: Stripe billing
--
-- Links profiles (candidate Premium) and companies (employer Premium) to
-- their Stripe customer + subscription, and records processed webhook events
-- so Stripe's at-least-once delivery can't apply the same event twice.
--
-- subscription_status stays the single source of truth for what a user or
-- company can do (see backend/app/deps.py effective_tier); the Stripe webhook
-- is the only thing that writes it in production, besides the platform-admin
-- override. The existing protect_*_privileged_columns triggers already stop
-- clients from changing it, and the new stripe_* columns are covered below.
-- ============================================================================

alter table public.profiles
  add column stripe_customer_id text unique,
  add column stripe_subscription_id text unique;

alter table public.companies
  add column stripe_customer_id text unique,
  add column stripe_subscription_id text unique;

create table public.stripe_events (
  id text primary key,                 -- Stripe event id (evt_...)
  type text not null,
  received_at timestamptz not null default now()
);

alter table public.stripe_events enable row level security;
-- No policies: only the backend's service connection reads or writes this.

-- Clients must not be able to point their account at someone else's Stripe
-- customer/subscription, so extend the privileged-column guards.
create or replace function public.protect_stripe_columns()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if auth.uid() is not null and not public.is_platform_admin() then
    if new.stripe_customer_id is distinct from old.stripe_customer_id
       or new.stripe_subscription_id is distinct from old.stripe_subscription_id then
      raise exception 'Only the billing system may change Stripe identifiers';
    end if;
  end if;
  return new;
end;
$$;

create trigger profiles_protect_stripe_columns
  before update on public.profiles
  for each row execute function public.protect_stripe_columns();

create trigger companies_protect_stripe_columns
  before update on public.companies
  for each row execute function public.protect_stripe_columns();
