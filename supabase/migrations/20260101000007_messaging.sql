-- ============================================================================
-- Recruit: conversations, participants, messages
-- ============================================================================

create table public.conversations (
  id uuid primary key default gen_random_uuid(),
  is_group boolean not null default false,
  created_at timestamptz not null default now(),
  last_message_at timestamptz not null default now()
);

create table public.conversation_participants (
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  joined_at timestamptz not null default now(),
  last_read_at timestamptz,
  primary key (conversation_id, profile_id)
);

create index conversation_participants_profile_idx on public.conversation_participants(profile_id);

create or replace function public.is_conversation_participant(target_conversation_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from public.conversation_participants
    where conversation_id = target_conversation_id and profile_id = auth.uid()
  );
$$;

alter table public.conversations enable row level security;
alter table public.conversation_participants enable row level security;

create policy "conversations_select_participant" on public.conversations for select to authenticated
  using (public.is_conversation_participant(id));

-- Anyone can start a conversation; conversation_participants inserts (below)
-- are what actually grant/restrict access to it.
create policy "conversations_insert_authenticated" on public.conversations for insert to authenticated
  with check (true);

create policy "conversation_participants_select_participant" on public.conversation_participants
  for select to authenticated using (public.is_conversation_participant(conversation_id));

-- A user can add themselves (accepting/joining), or an existing participant
-- can add someone else (starting a DM or growing a group).
create policy "conversation_participants_insert" on public.conversation_participants for insert to authenticated
  with check (profile_id = auth.uid() or public.is_conversation_participant(conversation_id));

create policy "conversation_participants_update_self" on public.conversation_participants for update to authenticated
  using (profile_id = auth.uid())
  with check (profile_id = auth.uid());

create policy "conversation_participants_delete_self" on public.conversation_participants for delete to authenticated
  using (profile_id = auth.uid());

-- Messages ------------------------------------------------------------------
create table public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  sender_id uuid not null references public.profiles(id),
  content text not null,
  sent_at timestamptz not null default now(),
  read_at timestamptz
);

create index messages_conversation_idx on public.messages(conversation_id, sent_at desc);
create index messages_sender_idx on public.messages(sender_id);

-- Cached denormalization: lets the inbox list sort/filter conversations by
-- recency without a correlated subquery against messages per row.
create or replace function public.touch_conversation_last_message()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  update public.conversations set last_message_at = new.sent_at where id = new.conversation_id;
  return new;
end;
$$;

create trigger messages_touch_conversation
  after insert on public.messages
  for each row execute function public.touch_conversation_last_message();

alter table public.messages enable row level security;

create policy "messages_select_participant" on public.messages for select to authenticated
  using (public.is_conversation_participant(conversation_id));

create policy "messages_insert_participant" on public.messages for insert to authenticated
  with check (sender_id = auth.uid() and public.is_conversation_participant(conversation_id));

-- Simplification: read_at is a single column (per spec) suited to 1:1
-- conversations. conversation_participants.last_read_at above is the
-- mechanism that scales to group chats; see docs/ASSUMPTIONS.md.
create policy "messages_update_read_receipt" on public.messages for update to authenticated
  using (public.is_conversation_participant(conversation_id))
  with check (public.is_conversation_participant(conversation_id));
