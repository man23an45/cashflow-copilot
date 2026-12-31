-- Returns, damaged goods and home use (asked for by the shop, 31 Dec 2026).
-- Goods or money that moved without a sale, purchase or expense:
--   sales_return     a customer brought goods back
--   purchase_return  goods sent back to a supplier
--   stock_loss       damaged, expired or lost goods
--   own_use          goods or money the owner took for home
-- Same rules as the rest of the book: browsers read only their own shops; the API appends through
-- the Confirm slip; nothing is ever updated or deleted. No existing row changes. Safe to run more than once.

create table if not exists public.adjustments (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,
  date        date not null,
  kind        text not null check (kind in ('sales_return', 'purchase_return', 'stock_loss', 'own_use')),
  sku         text not null default '',
  qty         numeric(14,3) check (qty is null or qty > 0),
  restock     boolean not null default true,
  party       text not null default '',
  amount      numeric(14,2) check (amount is null or amount > 0),
  method      text not null default '' check (method in ('', 'cash', 'upi', 'card', 'bank')),
  allocations jsonb not null default '[]'::jsonb check (jsonb_typeof(allocations) = 'array'),
  note        text not null default '',
  entry_id    text,
  created_at  timestamptz not null default now(),
  primary key (business_id, id),
  check ((sku = '') = (qty is null)),
  check (qty is not null or amount is not null)
);

alter table public.adjustments enable row level security;
revoke all on public.adjustments from anon, authenticated, cashflow_api;
grant select on public.adjustments to authenticated;
grant select, insert on public.adjustments to cashflow_api;
drop policy if exists "members read" on public.adjustments;
create policy "members read" on public.adjustments for select to authenticated, cashflow_api
  using (public.is_member(business_id));
drop policy if exists "owner or staff append" on public.adjustments;
create policy "owner or staff append" on public.adjustments for insert to cashflow_api
  with check (public.can_write(business_id));
