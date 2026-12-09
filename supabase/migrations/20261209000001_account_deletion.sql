-- =============================================================================
-- Recruit: self-serve account deletion
--
-- Deleting a user removes auth.users -> public.profiles (cascade) and with it
-- everything they own. Three tables record "who created this" on rows that
-- belong to an organization rather than the person (companies, jobs, events).
-- Those rows must outlive their creator, so the creator reference becomes
-- nullable and is cleared on delete instead of blocking it.
--
-- messages.sender_id and moderation_actions.admin_id stay restrictive on
-- purpose: the deletion endpoint removes a user's messages explicitly, and
-- platform admins cannot self-delete.
-- =============================================================================

alter table public.companies alter column created_by drop not null;
alter table public.companies drop constraint companies_created_by_fkey;
alter table public.companies add constraint companies_created_by_fkey
  foreign key (created_by) references public.profiles(id) on delete set null;

alter table public.jobs alter column created_by drop not null;
alter table public.jobs drop constraint jobs_created_by_fkey;
alter table public.jobs add constraint jobs_created_by_fkey
  foreign key (created_by) references public.profiles(id) on delete set null;

alter table public.events alter column created_by drop not null;
alter table public.events drop constraint events_created_by_fkey;
alter table public.events add constraint events_created_by_fkey
  foreign key (created_by) references public.profiles(id) on delete set null;
