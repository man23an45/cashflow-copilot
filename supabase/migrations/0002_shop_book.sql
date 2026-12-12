-- Cashflow Copilot: the shop book (ledger), members and synced chat.
-- Builds on 0001_onboarding.sql (owners, businesses, financial_profiles,
-- onboarding_progress), which the marketing website writes at sign-up.
--
-- Safety model (DESIGN.md decisions 2026-12-08/09, Stage A §2):
--   * Every row carries business_id; row-level security limits every query to
--     businesses the signed-in user is a member of.
--   * The signed-in user's own key (role `authenticated`, used by browsers) can
--     only READ the book. It cannot insert, update or delete ledger rows, so
--     nothing can reach the book without going through the API's checks and the
--     owner's Confirm.
--   * The API writes as role `cashflow_api` with the user's JWT claims set, so
--     RLS still applies to its writes: only members with role owner or staff
--     can add rows (the accountant reads and exports only).
--   * The book is append-only: nobody gets UPDATE or DELETE on ledger tables.
--     Corrections are new entries. Deleting a whole business (privacy) runs as
--     a server function with the service role and cascades.
--   * Money is numeric(14,2); business dates are `date` (Asia/Kolkata);
--     timestamps are timestamptz (UTC).

-- ---------------------------------------------------------------- roles --
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'cashflow_api') then
    create role cashflow_api nologin;
  end if;
end $$;
grant usage on schema public, auth to cashflow_api;
grant execute on function auth.uid() to cashflow_api;
-- the API connects as the database owner (pooler) and switches to cashflow_api per request
grant cashflow_api to current_user;

-- ------------------------------------------------------------ businesses --
alter table public.businesses
  add column if not exists shop_type text
    check (shop_type is null or shop_type in ('kirana', 'wholesale', 'hardware', 'pharmacy', 'clothing', 'other')),
  add column if not exists tracking text[] not null default '{}'
    check (tracking <@ array['stock', 'udhaar', 'sales_expenses', 'bank']::text[]),
  add column if not exists gstin text check (gstin is null or gstin ~ '^[0-9A-Z]{15}$'),
  add column if not exists address text,
  add column if not exists phone text,
  add column if not exists settings jsonb not null default '{}'::jsonb;

-- ------------------------------------------------------------- members --
create table if not exists public.business_members (
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id     uuid not null references auth.users (id) on delete cascade,
  role        text not null check (role in ('owner', 'staff', 'accountant')),
  created_at  timestamptz not null default now(),
  primary key (business_id, user_id)
);
create index if not exists business_members_user_idx on public.business_members (user_id);

-- every existing business gets its owner as a member; new ones get it automatically
insert into public.business_members (business_id, user_id, role)
  select id, owner_id, 'owner' from public.businesses
  on conflict do nothing;

create or replace function public.add_owner_member() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.business_members (business_id, user_id, role)
  values (new.id, new.owner_id, 'owner') on conflict do nothing;
  return new;
end $$;
create or replace trigger businesses_add_owner after insert on public.businesses
  for each row execute function public.add_owner_member();

-- membership helpers (security definer so policies don't recurse through RLS)
create or replace function public.member_role(b uuid) returns text
language sql stable security definer set search_path = public as $$
  select role from public.business_members where business_id = b and user_id = auth.uid()
$$;
create or replace function public.is_member(b uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select public.member_role(b) is not null
$$;
create or replace function public.can_write(b uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select coalesce(public.member_role(b) in ('owner', 'staff'), false)
$$;
grant execute on function public.member_role(uuid), public.is_member(uuid), public.can_write(uuid)
  to authenticated, cashflow_api;

alter table public.business_members enable row level security;
create policy "members see their business's members" on public.business_members
  for select using (public.is_member(business_id));
-- only owners manage members (invites come later); owners can't remove the last owner via the API
create policy "owners manage members" on public.business_members
  for all using (public.member_role(business_id) = 'owner')
  with check (public.member_role(business_id) = 'owner');

-- staff and accountants can read the business profile too (0001 lets only the owner)
create policy "members read business" on public.businesses
  for select using (public.is_member(id));

-- ------------------------------------------------------------ the book --
create table if not exists public.items (
  business_id   uuid not null references public.businesses (id) on delete cascade,
  sku           text not null,
  name          text not null check (char_length(name) between 1 and 120),
  unit          text not null check (char_length(unit) between 1 and 40),
  unit_note     text not null default '',
  reorder_level numeric(14,3) not null default 0 check (reorder_level >= 0),
  aliases       text[] not null default '{}',
  entry_id      text,
  created_at    timestamptz not null default now(),
  primary key (business_id, sku)
);
create unique index if not exists items_name_uq on public.items (business_id, lower(name));

create table if not exists public.parties (
  business_id uuid not null references public.businesses (id) on delete cascade,
  name        text not null check (char_length(name) between 1 and 120),
  kind        text not null check (kind in ('customer', 'supplier')),
  phone       text not null default '',
  entry_id    text,
  created_at  timestamptz not null default now(),
  primary key (business_id, name, kind)
);

create table if not exists public.entries (
  business_id       uuid not null references public.businesses (id) on delete cascade,
  id                text not null check (id ~ '^E[0-9]{4,}$'),
  seq               integer not null check (seq > 0),
  action            text not null,
  summary           text not null,
  fingerprint       text not null,
  pending_id        text not null,
  created_by        uuid references auth.users (id) on delete set null default auth.uid(),
  created_at        timestamptz not null default now(),
  reverses_entry_id text,
  import_batch_id   uuid,
  primary key (business_id, id),
  unique (business_id, seq),
  unique (business_id, pending_id)       -- the same slip can only ever be saved once
);
create index if not exists entries_fingerprint_idx on public.entries (business_id, fingerprint, created_at desc);

create table if not exists public.movements (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,
  date        date not null,
  type        text not null check (type in ('opening', 'received', 'sold', 'adjustment')),
  sku         text not null,
  qty         numeric(14,3) not null check (qty > 0),
  party       text not null default '',
  note        text not null default '',
  entry_id    text,
  primary key (business_id, id),
  foreign key (business_id, sku) references public.items (business_id, sku)
);

create table if not exists public.invoices (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,
  kind        text not null check (kind in ('sale', 'purchase')),
  party       text not null,
  date        date not null,
  due         date not null,
  amount      numeric(14,2) not null check (amount > 0),
  note        text not null default '',
  entry_id    text,
  primary key (business_id, id),
  check (due >= date)
);

create table if not exists public.payments (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,
  date        date not null,
  direction   text not null check (direction in ('in', 'out')),
  party       text not null,
  amount      numeric(14,2) not null check (amount > 0),
  note        text not null default '',
  entry_id    text,
  primary key (business_id, id)
);

create table if not exists public.allocations (
  business_id uuid not null references public.businesses (id) on delete cascade,
  payment_id  text not null,
  invoice_id  text not null,
  amount      numeric(14,2) not null check (amount > 0),
  primary key (business_id, payment_id, invoice_id),
  foreign key (business_id, payment_id) references public.payments (business_id, id),
  foreign key (business_id, invoice_id) references public.invoices (business_id, id)
);

-- bank statements: the raw CSV text is kept (the engine parses it, as in guest mode)
create table if not exists public.statements (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          uuid not null default gen_random_uuid(),
  name        text not null check (char_length(name) between 1 and 200),
  text        text not null check (octet_length(text) <= 2097152),
  uploaded_by uuid references auth.users (id) on delete set null default auth.uid(),
  created_at  timestamptz not null default now(),
  removed_at  timestamptz,
  primary key (business_id, id)
);

-- the one conversation, synced across the user's devices (owner decision 2026-12-09)
create table if not exists public.chat_messages (
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id     uuid not null references auth.users (id) on delete cascade default auth.uid(),
  id          bigint generated always as identity,
  role        text not null check (role in ('user', 'assistant', 'error')),
  body        jsonb not null,
  created_at  timestamptz not null default now(),
  primary key (business_id, id)
);
create index if not exists chat_messages_user_idx on public.chat_messages (business_id, user_id, id desc);

-- ------------------------------------------------- privileges and RLS --
do $$
declare t text;
begin
  foreach t in array array['items', 'parties', 'entries', 'movements', 'invoices', 'payments',
                           'allocations', 'statements', 'chat_messages'] loop
    execute format('alter table public.%I enable row level security', t);
    -- browsers (anon / authenticated) may only read, and only their businesses
    execute format('revoke all on public.%I from anon, authenticated', t);
    execute format('grant select on public.%I to authenticated', t);
    -- the API may read and append; never update or delete (append-only book)
    execute format('revoke all on public.%I from cashflow_api', t);
    execute format('grant select, insert on public.%I to cashflow_api', t);
    execute format('create policy "members read" on public.%I for select to authenticated, cashflow_api using (public.is_member(business_id))', t);
  end loop;
  foreach t in array array['items', 'parties', 'entries', 'movements', 'invoices', 'payments',
                           'allocations', 'statements'] loop
    execute format('create policy "owner or staff append" on public.%I for insert to cashflow_api with check (public.can_write(business_id))', t);
  end loop;
end $$;

-- statements can be removed from view (soft delete) by owner/staff through the API
grant update (removed_at) on public.statements to cashflow_api;
create policy "owner or staff remove statement" on public.statements
  for update to cashflow_api using (public.can_write(business_id)) with check (public.can_write(business_id));

-- chat: each person sees and adds only their own messages in a business they belong to
drop policy if exists "members read" on public.chat_messages;
create policy "own messages read" on public.chat_messages
  for select to authenticated, cashflow_api using (public.is_member(business_id) and user_id = auth.uid());
create policy "own messages add" on public.chat_messages
  for insert to cashflow_api with check (public.is_member(business_id) and user_id = auth.uid());
grant delete on public.chat_messages to cashflow_api;          -- "New chat" clears your own messages
create policy "own messages clear" on public.chat_messages
  for delete to cashflow_api using (public.is_member(business_id) and user_id = auth.uid());

-- the API reads the business profile and members as the user too
grant select on public.businesses, public.business_members, public.owners, public.onboarding_progress to cashflow_api;
create policy "api reads member businesses" on public.businesses for select to cashflow_api using (public.is_member(id));
create policy "api reads own owner row" on public.owners for select to cashflow_api using (id = auth.uid());
create policy "api reads own onboarding" on public.onboarding_progress for select to cashflow_api using (owner_id = auth.uid());
