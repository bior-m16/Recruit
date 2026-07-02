-- ============================================================================
-- Recruit: posts, likes, comments, connections, company follows
-- ============================================================================

-- Posts are always authored by an acting profile; company_id is set when a
-- post is made "as" a company page (requires membership), which is a
-- cleaner model than a polymorphic author_type/author_id and keeps an audit
-- trail of which human posted on the company's behalf.
create table public.posts (
  id uuid primary key default gen_random_uuid(),
  author_profile_id uuid not null references public.profiles(id) on delete cascade,
  company_id uuid references public.companies(id) on delete set null,
  content text not null,
  media_urls text[] not null default '{}',
  visibility text not null default 'public' check (visibility in ('public','connections','private')),
  visibility_status text not null default 'normal'
    check (visibility_status in ('normal','limited_reach','removed')),
  like_count integer not null default 0,
  comment_count integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index posts_author_idx on public.posts(author_profile_id);
create index posts_company_idx on public.posts(company_id);
create index posts_created_at_idx on public.posts(created_at desc);
create index posts_feed_idx on public.posts(created_at desc)
  where visibility = 'public' and visibility_status = 'normal';

create trigger set_posts_updated_at
  before update on public.posts
  for each row execute function public.set_updated_at();

-- Connections (works for candidate<->candidate and candidate<->employer) ---
create table public.connections (
  id uuid primary key default gen_random_uuid(),
  requester_id uuid not null references public.profiles(id) on delete cascade,
  addressee_id uuid not null references public.profiles(id) on delete cascade,
  status text not null default 'pending' check (status in ('pending','accepted','declined')),
  created_at timestamptz not null default now(),
  responded_at timestamptz,
  check (requester_id <> addressee_id),
  unique (requester_id, addressee_id)
);

create index connections_addressee_idx on public.connections(addressee_id);
create index connections_status_idx on public.connections(status);

alter table public.connections enable row level security;

create or replace function public.are_connected(a uuid, b uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.connections
    where status = 'accepted'
      and ((requester_id = a and addressee_id = b) or (requester_id = b and addressee_id = a))
  );
$$;

create policy "connections_select_participants" on public.connections for select to authenticated using (
  requester_id = auth.uid() or addressee_id = auth.uid() or public.is_platform_admin()
);

create policy "connections_insert_requester" on public.connections for insert to authenticated
  with check (requester_id = auth.uid());

create policy "connections_update_addressee" on public.connections for update to authenticated
  using (addressee_id = auth.uid() or public.is_platform_admin())
  with check (addressee_id = auth.uid() or public.is_platform_admin());

create policy "connections_delete_participant" on public.connections for delete to authenticated
  using (requester_id = auth.uid() or addressee_id = auth.uid() or public.is_platform_admin());

-- Shared visibility check reused by posts, post_likes and post_comments so
-- the "can I see this post" rule (and therefore its likes/comments) lives
-- in exactly one place.
create or replace function public.can_view_post(target_post_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select
    case
      when p.author_profile_id = auth.uid() then true
      when public.is_platform_admin() then true
      when p.visibility_status = 'removed' then false
      when p.visibility = 'public' then true
      when p.visibility = 'connections' then public.are_connected(auth.uid(), p.author_profile_id)
      else false
    end
  from public.posts p
  where p.id = target_post_id;
$$;

alter table public.posts enable row level security;

create policy "posts_select_visible" on public.posts for select to authenticated
  using (public.can_view_post(id));

create policy "posts_select_anon_public" on public.posts for select to anon using (
  visibility = 'public' and visibility_status = 'normal'
);

create policy "posts_insert_author" on public.posts for insert to authenticated with check (
  author_profile_id = auth.uid()
  and (company_id is null or public.is_company_member(company_id))
);

create policy "posts_update_author" on public.posts for update to authenticated
  using (author_profile_id = auth.uid())
  with check (author_profile_id = auth.uid());

-- Separate permissive policy so moderators can flip visibility_status
-- without being able to rewrite someone else's content.
create policy "posts_update_admin_moderation" on public.posts for update to authenticated
  using (public.is_platform_admin())
  with check (public.is_platform_admin());

create policy "posts_delete_author_or_admin" on public.posts for delete to authenticated
  using (author_profile_id = auth.uid() or public.is_platform_admin());

-- Post likes ----------------------------------------------------------------
create table public.post_likes (
  post_id uuid not null references public.posts(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (post_id, profile_id)
);

create index post_likes_profile_idx on public.post_likes(profile_id);

create or replace function public.maintain_post_like_count()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'INSERT' then
    update public.posts set like_count = like_count + 1 where id = new.post_id;
  elsif tg_op = 'DELETE' then
    update public.posts set like_count = greatest(like_count - 1, 0) where id = old.post_id;
  end if;
  return null;
end;
$$;

create trigger post_likes_maintain_count
  after insert or delete on public.post_likes
  for each row execute function public.maintain_post_like_count();

alter table public.post_likes enable row level security;

create policy "post_likes_select_visible" on public.post_likes for select to authenticated
  using (public.can_view_post(post_id));

create policy "post_likes_insert_self" on public.post_likes for insert to authenticated
  with check (profile_id = auth.uid() and public.can_view_post(post_id));

create policy "post_likes_delete_self" on public.post_likes for delete to authenticated
  using (profile_id = auth.uid());

-- Post comments ---------------------------------------------------------
create table public.post_comments (
  id uuid primary key default gen_random_uuid(),
  post_id uuid not null references public.posts(id) on delete cascade,
  author_profile_id uuid not null references public.profiles(id) on delete cascade,
  content text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index post_comments_post_idx on public.post_comments(post_id);

create trigger set_post_comments_updated_at
  before update on public.post_comments
  for each row execute function public.set_updated_at();

create or replace function public.maintain_post_comment_count()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'INSERT' then
    update public.posts set comment_count = comment_count + 1 where id = new.post_id;
  elsif tg_op = 'DELETE' then
    update public.posts set comment_count = greatest(comment_count - 1, 0) where id = old.post_id;
  end if;
  return null;
end;
$$;

create trigger post_comments_maintain_count
  after insert or delete on public.post_comments
  for each row execute function public.maintain_post_comment_count();

alter table public.post_comments enable row level security;

create policy "post_comments_select_visible" on public.post_comments for select to authenticated
  using (public.can_view_post(post_id));

create policy "post_comments_insert_self" on public.post_comments for insert to authenticated
  with check (author_profile_id = auth.uid() and public.can_view_post(post_id));

create policy "post_comments_update_self" on public.post_comments for update to authenticated
  using (author_profile_id = auth.uid())
  with check (author_profile_id = auth.uid());

create policy "post_comments_delete_self_or_admin" on public.post_comments for delete to authenticated
  using (author_profile_id = auth.uid() or public.is_platform_admin());

-- Company follows -----------------------------------------------------------
create table public.company_follows (
  profile_id uuid not null references public.profiles(id) on delete cascade,
  company_id uuid not null references public.companies(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (profile_id, company_id)
);

create index company_follows_company_idx on public.company_follows(company_id);

alter table public.company_follows enable row level security;

create policy "company_follows_select_authenticated" on public.company_follows
  for select to authenticated using (true);

create policy "company_follows_write_self" on public.company_follows for all to authenticated
  using (profile_id = auth.uid())
  with check (profile_id = auth.uid());
