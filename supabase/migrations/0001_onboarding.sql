-- Cashflow Copilot: account, business profile and onboarding tables.
-- Run once in the Supabase SQL editor (or via `supabase db push`).
-- Every table is protected by row-level security: a user sees only their own rows.

create extension if not exists pgcrypto;

-- One row per signed-in person.
create table if not exists public.owners (
  id          uuid primary key references auth.users (id) on delete cascade,
  full_name   text check (char_length(full_name) between 1 and 120),
  mobile      text check (mobile is null or mobile ~ '^\+[1-9][0-9]{7,14}$'),
  email       text,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- A business belongs to one owner (one for now; more can be added later).
create table if not exists public.businesses (
  id               uuid primary key default gen_random_uuid(),
  owner_id         uuid not null references public.owners (id) on delete cascade,
  name             text not null check (char_length(name) between 1 and 120),
  category         text,
  business_type    text,
  city             text,
  operating_model  text,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index if not exists businesses_owner_idx on public.businesses (owner_id);

-- Optional financial context from onboarding. Every field is optional.
create table if not exists public.financial_profiles (
  business_id           uuid primary key references public.businesses (id) on delete cascade,
  revenue_range         text,
  major_expenses        text[] not null default '{}',
  payment_methods       text[] not null default '{}',
  typical_payment_delay text,
  supplier_payment_practice text,
  record_keeping_today  text,
  updated_at            timestamptz not null default now()
);

-- Where each person is in onboarding, so they can resume.
create table if not exists public.onboarding_progress (
  owner_id    uuid primary key references public.owners (id) on delete cascade,
  step        text not null default 'account'
              check (step in ('account', 'business', 'financial', 'data', 'done')),
  updated_at  timestamptz not null default now()
);

-- Keep updated_at current.
create or replace function public.touch_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

create trigger owners_touch before update on public.owners
  for each row execute function public.touch_updated_at();
create trigger businesses_touch before update on public.businesses
  for each row execute function public.touch_updated_at();
create trigger financial_touch before update on public.financial_profiles
  for each row execute function public.touch_updated_at();
create trigger onboarding_touch before update on public.onboarding_progress
  for each row execute function public.touch_updated_at();

-- Row-level security: owners see and change only their own rows.
alter table public.owners enable row level security;
alter table public.businesses enable row level security;
alter table public.financial_profiles enable row level security;
alter table public.onboarding_progress enable row level security;

create policy "owner reads own profile" on public.owners
  for select using (id = auth.uid());
create policy "owner writes own profile" on public.owners
  for all using (id = auth.uid()) with check (id = auth.uid());

create policy "owner manages own businesses" on public.businesses
  for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());

create policy "owner manages own financial profile" on public.financial_profiles
  for all using (
    exists (select 1 from public.businesses b
            where b.id = financial_profiles.business_id and b.owner_id = auth.uid())
  ) with check (
    exists (select 1 from public.businesses b
            where b.id = financial_profiles.business_id and b.owner_id = auth.uid())
  );

create policy "owner manages own onboarding" on public.onboarding_progress
  for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());

-- Create the owner row automatically when someone signs up.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.owners (id, email)
  values (new.id, new.email)
  on conflict (id) do nothing;
  insert into public.onboarding_progress (owner_id) values (new.id)
  on conflict (owner_id) do nothing;
  return new;
end $$;

create or replace trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();
