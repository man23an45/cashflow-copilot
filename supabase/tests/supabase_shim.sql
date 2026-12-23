-- LOCAL TESTS ONLY. A minimal stand-in for what Supabase provides, so the real
-- migrations and the row-level-security tests run against plain Postgres in CI.
-- Never run this against the Supabase project.
create schema if not exists auth;
create table if not exists auth.users (
  id uuid primary key,
  email text,
  raw_user_meta_data jsonb default '{}'::jsonb
);
create or replace function auth.uid() returns uuid language sql stable as $$
  select nullif(current_setting('request.jwt.claims', true)::jsonb ->> 'sub', '')::uuid
$$;
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then create role authenticated nologin; end if;
  if not exists (select 1 from pg_roles where rolname = 'service_role') then create role service_role nologin bypassrls; end if;
end $$;
grant usage on schema public, auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;
-- New Supabase projects (2026) no longer grant table rights on public to anon/authenticated
-- by default: each table must be granted explicitly (0007). Mirror that here so tests catch it.
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
