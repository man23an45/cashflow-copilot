# Alerts and backups

## When the app breaks

`.github/workflows/uptime.yml` checks the live app and website every 15 minutes (`scripts/uptime.py`): the pages, the server,
whether shops' records can be reached, and a real question in Chat with the sample shop. If one fails three times in a row,
it opens a GitHub issue assigned to the owner, and GitHub emails him. The issue closes by itself when the app works again.
GitHub may start a check late, and it stops scheduled checks after 60 days without a change to the repo.

It tells when the app is down, not when one shop meets an error. That needs an error-tracking service (not set up).

## Backing up shops

Run on your own computer, in `backend/`, with `SUPABASE_DB_URL` set in that terminal only (never in a chat or in a file here):

    python scripts/shop_backup.py save ~/Private/shops-2027-01-01.backup
    python scripts/shop_backup.py look ~/Private/shops-2027-01-01.backup

The file holds customers' names, phone numbers and dues: keep it private, and never in this repo, which is public.

## Putting a shop back

    python scripts/shop_backup.py restore ~/Private/shops-2027-01-01.backup --shop <id from "look">

It refuses if the shop is still there, checks every row against the file, and changes nothing if anything differs. If the
owner's sign-in was deleted too, they sign in once again and you add `--owner their@email`. Tested in
`backend/tests/test_shop_backup.py` on a local database with the real migrations; not yet tried on the live project.
