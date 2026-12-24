-- 0009: pilot measurement for the review (Notion #44).
--
-- usage_events: one row per chat message from a signed-in shop, and per confirmed entry.
-- It records the outcome, never the words: no message text, no amounts, no names.
-- feedback: what a person chooses to type into "Send feedback" in Settings.
-- Both are written only by the API, and read by Manan in the SQL editor (pilot_summary).
create table if not exists public.usage_events (
  id          bigint generated always as identity primary key,
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id     uuid references auth.users (id) on delete set null default auth.uid(),
  at          timestamptz not null default now(),
  kind        text not null check (kind in ('message', 'confirmed')),
  outcome     text check (outcome in ('answered', 'entry_prepared', 'not_understood', 'out_of_scope',
                                      'chat', 'ai_failed', 'saved')),
  intent      text check (char_length(intent) <= 40),           -- tool or entry type, e.g. get_stock, payment_in
  input       text check (input in ('typed', 'voice', 'suggestion')),
  language    text check (language in ('english', 'hinglish', 'devanagari')),
  engine      text check (engine in ('free', 'ai', 'fallback'))
);
create index if not exists usage_events_shop_idx on public.usage_events (business_id, at);

create table if not exists public.feedback (
  id          bigint generated always as identity primary key,
  business_id uuid references public.businesses (id) on delete cascade,
  user_id     uuid references auth.users (id) on delete cascade default auth.uid(),
  at          timestamptz not null default now(),
  body        text not null check (char_length(body) between 1 and 2000)
);

alter table public.usage_events enable row level security;
alter table public.feedback enable row level security;
revoke all on public.usage_events, public.feedback from anon, authenticated, cashflow_api;
grant insert on public.usage_events, public.feedback to cashflow_api;
create policy "members add usage" on public.usage_events for insert to cashflow_api
  with check (public.is_member(business_id) and user_id = auth.uid());
create policy "members send feedback" on public.feedback for insert to cashflow_api
  with check ((business_id is null or public.is_member(business_id)) and user_id = auth.uid());

-- for the pilot review: run `select * from pilot_summary;` in the SQL editor
create or replace view public.pilot_summary as
select b.name as shop,
       count(*) filter (where e.kind = 'message')                                   as messages,
       count(*) filter (where e.kind = 'confirmed')                                 as entries_saved,
       count(*) filter (where e.outcome = 'answered')                               as answered,
       count(*) filter (where e.outcome = 'entry_prepared')                         as entries_prepared,
       count(*) filter (where e.outcome = 'not_understood')                         as not_understood,
       count(*) filter (where e.outcome = 'out_of_scope')                           as out_of_scope,
       count(*) filter (where e.input = 'voice')                                    as spoken,
       count(*) filter (where e.language in ('hinglish', 'devanagari'))             as hindi_or_hinglish,
       count(distinct e.at::date)                                                   as active_days,
       min(e.at)::date                                                              as first_day,
       max(e.at)::date                                                              as last_day
from public.usage_events e join public.businesses b on b.id = e.business_id
group by b.name order by messages desc;
revoke all on public.pilot_summary from public, anon, authenticated, cashflow_api;
