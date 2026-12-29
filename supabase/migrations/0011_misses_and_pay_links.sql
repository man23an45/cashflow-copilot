-- 0011: what the app fails to understand (pilot review) and the shop's UPI ID for pay links.
--
-- usage_events gains three columns, filled only when a message was not understood or out of scope:
--   topic       a rough topic from a fixed list (stock, dues, payment, sale, …, other)
--   words       how many words the message had (capped at 99)
--   has_amount  whether it had a number in it
-- Still no message text, names or figures. The words themselves reach Manan only when the person taps
-- "Help it learn" on that message, which sends it through Send feedback.
alter table public.usage_events add column if not exists topic text
  check (topic in ('greeting', 'stock', 'dues', 'payment', 'sale', 'purchase', 'expense', 'cash_flow',
                   'report', 'correction', 'other'));
alter table public.usage_events add column if not exists words smallint check (words between 0 and 99);
alter table public.usage_events add column if not exists has_amount boolean;

-- for the pilot review: `select * from pilot_misses;` in the SQL editor
create or replace view public.pilot_misses as
select coalesce(e.topic, 'other') as topic,
       e.outcome,
       e.language,
       count(*)                                  as messages,
       count(*) filter (where e.has_amount)      as with_amount,
       round(avg(e.words), 1)                    as avg_words,
       count(distinct e.business_id)             as shops
from public.usage_events e
where e.kind = 'message' and e.outcome in ('not_understood', 'out_of_scope')
group by 1, 2, 3 order by messages desc;
revoke all on public.pilot_misses from public, anon, authenticated, cashflow_api;

-- the shop's own UPI ID (name@bank). Reminder drafts can then carry a link that opens the customer's
-- UPI app with the amount filled in; the money goes straight to the shop. Owner sets it in Settings.
alter table public.book_settings add column if not exists upi_id text
  check (upi_id is null or upi_id ~ '^[a-z0-9][a-z0-9._-]{1,63}@[a-z][a-z0-9]{1,31}$');
