-- 0010: where the shop keeps its books (chosen at shop setup, changed in Settings by the owner).
--
-- software: the app the shop already uses (none, Khatabook, Vyapar, myBillBook, TallyPrime, Zoho Books, other).
-- mode:     'copilot' = this book is the main book (exports go to Tally/Zoho for the CA);
--           'mirror'  = the other app stays the main book; this one only reads its exports and
--                       never saves sales, udhaar or payments of its own (no second book that drifts).
-- Every member can read it (the app needs it to decide what to offer); only the owner can change it.
create table if not exists public.book_settings (
  business_id uuid primary key references public.businesses (id) on delete cascade,
  software    text not null default 'none'
              check (software in ('none', 'khatabook', 'vyapar', 'mybillbook', 'tally', 'zoho', 'other')),
  mode        text not null default 'copilot' check (mode in ('copilot', 'mirror')),
  updated_by  uuid references auth.users (id) on delete set null default auth.uid(),
  updated_at  timestamptz not null default now()
);

create trigger book_settings_touch before update on public.book_settings
  for each row execute function public.touch_updated_at();

alter table public.book_settings enable row level security;
revoke all on public.book_settings from anon, authenticated, cashflow_api;
grant select, insert, update on public.book_settings to cashflow_api;

create policy "members read book settings" on public.book_settings for select to cashflow_api
  using (public.is_member(business_id));
create policy "owner sets book settings" on public.book_settings for insert to cashflow_api
  with check (public.member_role(business_id) = 'owner');
create policy "owner changes book settings" on public.book_settings for update to cashflow_api
  using (public.member_role(business_id) = 'owner')
  with check (public.member_role(business_id) = 'owner');
