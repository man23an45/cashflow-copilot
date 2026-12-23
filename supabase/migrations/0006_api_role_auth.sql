-- 0006: let the API role use auth.uid() on Supabase.
--
-- 0002 ran `grant usage on schema auth to cashflow_api`, but on Supabase the auth
-- schema belongs to supabase_auth_admin, so the database owner's grant is silently
-- skipped and every request as cashflow_api fails with "permission denied for schema auth".
-- `authenticated` (Supabase's role for signed-in users) already has that usage, so
-- cashflow_api inherits it. This adds nothing a signed-in user can't already do through
-- Supabase's own API: the API still sets the user's JWT claims and RLS still decides.
grant authenticated to cashflow_api;
