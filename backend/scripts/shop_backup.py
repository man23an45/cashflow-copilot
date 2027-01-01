"""Back up one shop, or all of them, to a file, and put a shop back from it.

Run on your own computer, from backend/. The database address is read from SUPABASE_DB_URL in your terminal
(never typed into a chat, never printed):

    python scripts/shop_backup.py save shops.backup                 every shop
    python scripts/shop_backup.py save shops.backup --shop <id>     one shop
    python scripts/shop_backup.py look shops.backup                 what is in the file (names, entries, totals)
    python scripts/shop_backup.py restore shops.backup --shop <id>  put that shop back
    python scripts/shop_backup.py restore shops.backup --shop <id> --owner new@email   ...for a new sign-in

Restore never touches a shop that is still there: it refuses if the shop exists. It checks every row against the
file before finishing, and if anything differs nothing is changed. The file holds customers' names and phone numbers,
so keep it somewhere private; it is made readable only by you.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FORMAT = "cashflow-copilot-backup-1"
SKIP = {"usage_events", "feedback", "invites"}       # pilot counts and open invitations are not part of a shop's book


class BackupError(Exception):
    pass


def _tables(cur) -> list[str]:
    """Every table that belongs to a shop, parents before children."""
    cur.execute("""select c.table_name from information_schema.columns c join information_schema.tables t
                   using (table_schema, table_name) where c.table_schema = 'public' and c.column_name = 'business_id'
                   and t.table_type = 'BASE TABLE' order by 1""")
    left = [r[0] for r in cur.fetchall() if r[0] not in SKIP]
    cur.execute("""select conrelid::regclass::text, confrelid::regclass::text from pg_constraint
                   where contype = 'f' and connamespace = 'public'::regnamespace""")
    needs = [(a.split(".")[-1], b.split(".")[-1]) for a, b in cur.fetchall()]
    out: list[str] = []
    while left:
        free = [t for t in left if not any(a == t and b in left and b != t for a, b in needs)]
        if not free:
            raise BackupError("The tables depend on each other in a circle.")
        out += free
        left = [t for t in left if t not in free]
    return out


def _columns(cur, table: str) -> tuple[list[str], list[str]]:
    """Columns to write, and the ones the database numbers by itself."""
    cur.execute("""select column_name, is_identity = 'YES', is_generated = 'ALWAYS' from information_schema.columns
                   where table_schema = 'public' and table_name = %s order by ordinal_position""", (table,))
    rows = cur.fetchall()
    return [c for c, ident, gen in rows if not ident and not gen], [c for c, ident, _ in rows if ident]


def _rows(cur, table: str, shop: str) -> list[str]:
    _, numbered = _columns(cur, table)
    minus = "".join(f" - '{c}'" for c in numbered)
    order = f"t.{numbered[0]}" if numbered else "to_jsonb(t)::text"
    cur.execute(f"select (to_jsonb(t){minus})::text from public.{table} t where business_id = %s order by {order}", (shop,))
    return [r[0] for r in cur.fetchall()]


def save(conn, shop: str | None = None) -> dict:
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("set transaction isolation level repeatable read, read only")      # one moment in time for all tables
        tables = _tables(cur)
        cur.execute("""select b.id::text, to_jsonb(b)::text, u.email from public.businesses b
                       left join auth.users u on u.id = b.owner_id where %s::text is null or b.id::text = %s order by b.created_at""", (shop, shop))
        shops = [{"id": i, "business": b, "owner_email": e, "tables": {t: _rows(cur, t, i) for t in tables}}
                 for i, b, e in cur.fetchall()]
    if shop and not shops:
        raise BackupError("No shop with that id.")
    return {"format": FORMAT, "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "shops": shops}


def restore(conn, backup: dict, shop: str, owner_email: str | None = None) -> dict:
    one = next((s for s in backup["shops"] if s["id"] == shop), None)
    if one is None:
        raise BackupError("That shop is not in this file.")
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("select 1 from public.businesses where id = %s", (shop,))
        if cur.fetchone():
            raise BackupError("That shop is still in the database. Nothing was changed.")
        biz = json.loads(one["business"])
        old_owner = biz["owner_id"]
        cur.execute("select id::text from auth.users where " + ("lower(email) = lower(%s)" if owner_email else "id::text = %s"),
                    (owner_email or old_owner,))
        found = cur.fetchone()
        if not found:
            raise BackupError("The owner's sign-in isn't there. Ask them to sign in once, then use --owner with their email.")
        owner = found[0]
        cur.execute("insert into public.owners (id) values (%s) on conflict do nothing", (owner,))
        cur.execute("select id::text from auth.users")
        people = {r[0] for r in cur.fetchall()}
        swap = lambda text: text.replace(old_owner, owner)  # noqa: E731
        cols, _ = _columns(cur, "businesses")
        names = ", ".join(cols)
        cur.execute(f"insert into public.businesses ({names}) select {names} from jsonb_populate_record(null::public.businesses, %s::jsonb)",
                    (swap(one["business"]),))
        put, left_out = {}, 0
        now = _tables(cur)
        for t in sorted(one["tables"], key=lambda t: now.index(t) if t in now else -1):
            if t not in now:
                raise BackupError(f"This database has no table {t}. Run the migrations first.")
            cols, _ = _columns(cur, t)
            keep = []
            for row in map(swap, one["tables"][t]):
                who = json.loads(row).get("user_id")
                if who and who not in people:                  # someone who deleted their sign-in since
                    left_out += 1
                    continue
                keep.append(row)
            if t == "business_members":                        # the database adds the owner by itself
                cur.execute("delete from public.business_members where business_id = %s", (shop,))
            have = [c for c in cols if not keep or c in json.loads(keep[0])]      # a column added since keeps its default
            names = ", ".join(have)
            cur.executemany(f"insert into public.{t} ({names}) select {names} from jsonb_populate_record(null::public.{t}, %s::jsonb)",
                            [(r,) for r in keep])
            back = [json.loads(r) for r in _rows(cur, t, shop)]
            want = [json.loads(r) for r in keep]
            trim = lambda rows: sorted(json.dumps({k: v for k, v in r.items() if k in have}, sort_keys=True) for r in rows)  # noqa: E731
            if trim(back) != trim(want):
                raise BackupError(f"The rows in {t} didn't come back the same. Nothing was changed.")
            put[t] = len(keep)
    return {"rows": put, "left_out": left_out}


def look(backup: dict) -> list[str]:
    out = [f"Made {backup['made_at']}, {len(backup['shops'])} shop(s)"]
    for s in backup["shops"]:
        t = s["tables"]
        out.append(f"- {json.loads(s['business'])['name']} ({s['id']}): {len(t.get('entries', []))} entries, {len(t.get('items', []))} items, "
                   f"{len(t.get('parties', []))} customers and suppliers, {len(t.get('statements', []))} statements")
    return out


def write(path: Path, backup: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)        # never over an older backup
    with os.fdopen(fd, "wb") as f:
        f.write(gzip.compress(json.dumps(backup, ensure_ascii=False).encode()))


def read(path: Path) -> dict:
    try:
        b = json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, EOFError, ValueError) as exc:
        raise BackupError("That file can't be read as a backup.") from exc
    if b.get("format") != FORMAT:
        raise BackupError("That file isn't a backup made by this script.")
    return b


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Back up and restore shops")
    p.add_argument("what", choices=["save", "look", "restore"])
    p.add_argument("file", type=Path)
    p.add_argument("--shop")
    p.add_argument("--owner")
    a = p.parse_args(argv)
    try:
        if a.what == "look":
            print("\n".join(look(read(a.file))))
            return 0
        url = os.environ.get("SUPABASE_DB_URL")
        if not url:
            raise BackupError("Set SUPABASE_DB_URL in this terminal first.")
        if a.what == "restore" and not a.shop:
            raise BackupError("Say which shop with --shop. 'look' lists them.")
        if a.what == "save" and a.file.exists():
            raise BackupError("That file exists already. Choose a new name.")
        try:
            conn = psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=15)
        except psycopg.Error:
            raise BackupError("Couldn't connect to the database. Check SUPABASE_DB_URL.") from None     # never echo the address
        with conn:
            if a.what == "save":
                backup = save(conn, a.shop)
                write(a.file, backup)
                print("\n".join(look(read(a.file))))
            else:
                done = restore(conn, read(a.file), a.shop, a.owner)
                print(f"Restored and checked: {sum(done['rows'].values())} rows."
                      + (f" {done['left_out']} rows left out: their people no longer have a sign-in." if done["left_out"] else ""))
    except BackupError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
