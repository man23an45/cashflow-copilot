-- Cash (counter) sales and shop expenses (Notion #36, Stage D core).
-- Same rules as the rest of the book: browsers read only their own shops; the API
-- appends through the Confirm slip; nothing is ever updated or deleted.

create table if not exists public.cash_sales (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,
  date        date not null,
  amount      numeric(14,2) not null check (amount > 0),
  method      text not null default 'cash' check (method in ('cash', 'upi', 'card', 'bank')),
  sku         text not null default '',
  qty         numeric(14,3) check (qty is null or qty > 0),
  customer    text not null default '',
  note        text not null default '',
  entry_id    text,
  created_at  timestamptz not null default now(),
  primary key (business_id, id),
  check ((sku = '') = (qty is null))
);

create table if not exists public.expenses (
  business_id uuid not null references public.businesses (id) on delete cascade,
  id          text not null,
  date        date not null,
  amount      numeric(14,2) not null check (amount > 0),
  category    text not null check (length(category) between 1 and 60),
  paid_from   text not null default 'cash' check (paid_from in ('cash', 'upi', 'card', 'bank')),
  note        text not null default '',
  entry_id    text,
  created_at  timestamptz not null default now(),
  primary key (business_id, id)
);

do $$
declare t text;
begin
  foreach t in array array['cash_sales', 'expenses'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('revoke all on public.%I from cashflow_api', t);
    execute format('grant select, insert on public.%I to cashflow_api', t);
    execute format('create policy "members read" on public.%I for select to authenticated, cashflow_api using (public.is_member(business_id))', t);
    execute format('create policy "owner or staff append" on public.%I for insert to cashflow_api with check (public.can_write(business_id))', t);
  end loop;
end $$;
