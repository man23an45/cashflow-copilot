-- 0008: "Delete my account" (privacy review, Notion #35).
--
-- Removes, for the signed-in person only:
--   * every shop they own, and with it (on delete cascade) all of that shop's book,
--     statements, chat, staff memberships and invites;
--   * their membership of other people's shops (as staff or accountant), their chat
--     messages there, and pending invites sent to their email;
--   * their owner profile and onboarding answers;
--   * their sign-in itself, where the database is allowed to. If Supabase refuses that,
--     the profile is wiped and recreated empty, and the API tells the person their
--     sign-in email will be removed by hand (Supabase > Authentication > Users).
-- Entries they made in someone else's shop stay in that shop's book (they belong to that
-- shop's record) with the author cleared, as the existing foreign keys already do.
-- The book is append-only for everyone else: no other role can delete anything.
create or replace function public.delete_my_account()
returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid  uuid := auth.uid();
  em   text := lower(coalesce(current_setting('request.jwt.claims', true)::jsonb ->> 'email', ''));
  shops integer := 0;
  login_removed boolean := false;
begin
  if uid is null then raise exception 'not signed in'; end if;
  delete from public.chat_messages where user_id = uid;
  if to_regclass('public.feedback') is not null then            -- pilot tables (0009)
    execute 'delete from public.feedback where user_id = $1' using uid;
    execute 'update public.usage_events set user_id = null where user_id = $1' using uid;
  end if;
  delete from public.business_members where user_id = uid and role <> 'owner';
  if em <> '' then
    delete from public.invites where email = em and accepted_at is null;
  end if;
  with gone as (delete from public.businesses where owner_id = uid returning 1)
    select count(*) into shops from gone;
  begin
    delete from auth.users where id = uid;          -- cascades to owners and onboarding
    login_removed := true;
  exception when insufficient_privilege then
    login_removed := false;
  end;
  if not login_removed then
    -- the sign-in stays (Manan removes it in Supabase > Authentication > Users); wipe the
    -- profile and start it again empty, so signing in again is a fresh start, not an error
    delete from public.owners where id = uid;
    insert into public.owners (id) values (uid);
    insert into public.onboarding_progress (owner_id) values (uid) on conflict (owner_id) do nothing;
  end if;
  return jsonb_build_object('shops_deleted', shops, 'login_removed', login_removed);
end $$;
-- Supabase grants new functions to anon and authenticated by default: revoke both, so
-- only the API (after the typed confirmation) can call it.
revoke all on function public.delete_my_account() from public, anon, authenticated;
grant execute on function public.delete_my_account() to cashflow_api;
