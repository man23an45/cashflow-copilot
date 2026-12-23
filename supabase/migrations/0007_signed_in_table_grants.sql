-- 0007: explicit table rights for signed-in users.
--
-- New Supabase projects don't grant tables in `public` to `authenticated` automatically,
-- so the app's own direct calls (creating a shop, renaming it) were refused with
-- "permission denied for table businesses". Grant only what the owner policies in 0001
-- already describe; row-level security still decides which rows. No deletes: the book
-- is append-only and shops are never deleted from the browser.
grant select, insert, update on public.businesses to authenticated;
grant select, insert, update on public.owners to authenticated;
grant select, insert, update on public.onboarding_progress to authenticated;
grant select, insert, update on public.financial_profiles to authenticated;
grant select on public.business_members to authenticated;
