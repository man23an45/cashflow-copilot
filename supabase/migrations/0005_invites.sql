-- Staff and accountant invites (Notion #47).
-- The owner invites an email with a role. Nothing is emailed by the app: the owner
-- shares the sign-in link themselves. When someone signs in with that (verified)
-- email, sync_membership() adds them to the shop with that role.

alter table public.business_members add column if not exists email text not null default '';

create table if not exists public.invites (
  id          uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  email       text not null check (email = lower(email) and email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  role        text not null check (role in ('staff', 'accountant')),
  invited_by  uuid not null,
  created_at  timestamptz not null default now(),
  accepted_at timestamptz,
  accepted_by uuid,
  revoked_at  timestamptz
);
create unique index if not exists invites_open_uq on public.invites (business_id, email)
  where accepted_at is null and revoked_at is null;

alter table public.invites enable row level security;
revoke all on public.invites from anon, authenticated, cashflow_api;
grant select, insert, update on public.invites to cashflow_api;
create policy "owners see invites" on public.invites for select to cashflow_api
  using (public.member_role(business_id) = 'owner');
create policy "owners invite" on public.invites for insert to cashflow_api
  with check (public.member_role(business_id) = 'owner' and invited_by = auth.uid());
create policy "owners revoke" on public.invites for update to cashflow_api
  using (public.member_role(business_id) = 'owner') with check (public.member_role(business_id) = 'owner');

grant select, delete on public.business_members to cashflow_api;
-- owners can remove staff and accountants, never an owner (the API also refuses removing yourself)
drop policy if exists "owners remove non-owners" on public.business_members;
create policy "owners remove non-owners" on public.business_members for delete to cashflow_api
  using (public.member_role(business_id) = 'owner' and role <> 'owner');

-- Called on every sign-in: records the member's email and accepts open invites for it.
create or replace function public.sync_membership() returns integer
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  em  text := lower(coalesce(current_setting('request.jwt.claims', true)::jsonb ->> 'email', ''));
  n   integer := 0;
  inv record;
begin
  if uid is null or em = '' then return 0; end if;
  update public.business_members set email = em where user_id = uid and email = '';
  for inv in select * from public.invites
             where email = em and accepted_at is null and revoked_at is null loop
    insert into public.business_members (business_id, user_id, role, email)
      values (inv.business_id, uid, inv.role, em) on conflict (business_id, user_id) do nothing;
    update public.invites set accepted_at = now(), accepted_by = uid where id = inv.id;
    n := n + 1;
  end loop;
  return n;
end $$;
revoke all on function public.sync_membership() from public;
grant execute on function public.sync_membership() to authenticated, cashflow_api;
