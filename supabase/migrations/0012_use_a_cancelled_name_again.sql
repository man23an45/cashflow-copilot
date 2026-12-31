-- After an entry that added a customer, supplier or item is cancelled, the same name can be added again.
-- The book is append-only, so the cancelled row stays; until now its name blocked the new one, and the
-- shop could never use that name again. The API still refuses a name that is in the book now (it checks
-- the corrected book, one save at a time per shop). No existing row changes. Safe to run more than once.

drop index if exists public.items_name_uq;
create index if not exists items_name_idx on public.items (business_id, lower(name));

alter table public.parties drop constraint if exists parties_pkey;
create unique index if not exists parties_entry_uq on public.parties (business_id, name, kind, coalesce(entry_id, ''));
