-- What a stock report says about each item, and money the owner puts in (fabric shop test, 2 Jan 2027).
--   items:        cost and selling price, who supplies it, where it is kept
--   adjustments:  owner_in   the owner's own money put into the shop (never a sale)
-- Only adds columns and allows one more kind. No existing row changes. Safe to run more than once.
-- Until it is run the app works as before: it leaves those columns of a file out, and says so.

alter table public.items add column if not exists cost_price numeric(14,2) check (cost_price is null or cost_price > 0);
alter table public.items add column if not exists sell_price numeric(14,2) check (sell_price is null or sell_price > 0);
alter table public.items add column if not exists supplier   text not null default '' check (char_length(supplier) <= 120);
alter table public.items add column if not exists place      text not null default '' check (char_length(place) <= 60);

alter table public.adjustments drop constraint if exists adjustments_kind_check;
alter table public.adjustments add constraint adjustments_kind_check
  check (kind in ('sales_return', 'purchase_return', 'stock_loss', 'own_use', 'owner_in'));
