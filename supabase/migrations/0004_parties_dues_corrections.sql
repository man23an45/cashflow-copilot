-- New parties and old dues from the chat, and corrections (Notion #38).
-- Parties added from the chat already carry entry_id (0002). Old dues are invoices
-- with id OB-<entry>. A correction never edits or deletes: it appends a reversal,
-- and every figure is worked out without the cancelled entry.

create table if not exists public.reversals (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,                -- the correction's entry id
  reverses    text not null,                -- the entry it cancels
  date        date not null,
  reason      text not null default '',
  entry_id    text,
  created_at  timestamptz not null default now(),
  primary key (business_id, id),
  unique (business_id, reverses)            -- an entry can be cancelled once
);

alter table public.reversals enable row level security;
revoke all on public.reversals from anon, authenticated, cashflow_api;
grant select on public.reversals to authenticated;
grant select, insert on public.reversals to cashflow_api;
create policy "members read" on public.reversals for select to authenticated, cashflow_api
  using (public.is_member(business_id));
create policy "owner or staff append" on public.reversals for insert to cashflow_api
  with check (public.can_write(business_id));
