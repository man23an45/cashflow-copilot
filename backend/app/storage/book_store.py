"""Load a business into the engine's `Book`, and append what `commit()` produced.

Writes are append-only: rows that are new in the committed book are inserted,
nothing is updated or deleted (the database refuses both anyway). Each write
runs under a per-business advisory lock, so two confirms of the same business
are serialised: entry numbers stay gap-free and the duplicate check sees the
latest book. `unique (business_id, pending_id)` is the last line of defence.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

import psycopg

from app.ledger import book as ledger


def _d(x) -> Decimal:
    """Database numerics back as plain Decimals: 10.000 -> 10, 2.500 -> 2.5."""
    x = Decimal(x)
    return Decimal(int(x)) if x == x.to_integral() else x.normalize()


def role(cur: psycopg.Cursor, business_id: str) -> str | None:
    """The API-side membership check (rule 10); RLS enforces the same in the database."""
    cur.execute("select public.member_role(%s::uuid) as role", (business_id,))
    row = cur.fetchone()
    return row["role"] if row else None


def businesses(cur: psycopg.Cursor) -> list[dict[str, Any]]:
    cur.execute("""
        select b.id::text, b.name, m.role, b.shop_type, b.tracking, b.created_at
        from public.business_members m join public.businesses b on b.id = m.business_id
        where m.user_id = auth.uid() order by b.created_at""")
    return [dict(r) for r in cur.fetchall()]


def lock(cur: psycopg.Cursor, business_id: str) -> None:
    cur.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"book:{business_id}",))


def load_book(cur: psycopg.Cursor, business_id: str) -> ledger.Book:
    cur.execute("select name from public.businesses where id = %s", (business_id,))
    biz = cur.fetchone()
    if biz is None:
        raise LookupError("business not found")
    q = lambda sql: (cur.execute(sql, (business_id,)), cur.fetchall())[1]  # noqa: E731
    items = [ledger.Item(sku=r["sku"], name=r["name"], unit=r["unit"], unit_note=r["unit_note"],
                         reorder_level=_d(r["reorder_level"]), aliases=r["aliases"],
                         added_by=r["entry_id"] if r["entry_id"] and r["entry_id"].startswith("E") else "",
                         cost=r.get("cost_price"), price=r.get("sell_price"), supplier=r.get("supplier") or "", place=r.get("place") or "")
             for r in q("select * from public.items where business_id = %s order by created_at, sku")]
    parties = [ledger.Party(name=r["name"], kind=r["kind"], phone=r["phone"],
                            added_by=r["entry_id"] if r["entry_id"] and r["entry_id"].startswith("E") else "")
               for r in q("select * from public.parties where business_id = %s order by created_at, name")]
    movements = [ledger.Movement(id=r["id"], date=r["date"], type=r["type"], sku=r["sku"],
                                 qty=_d(r["qty"]), party=r["party"], note=r["note"])
                 for r in q("select * from public.movements where business_id = %s order by date, id")]
    invoices = [ledger.Invoice(id=r["id"], kind=r["kind"], party=r["party"], date=r["date"], due=r["due"],
                               amount=r["amount"], note=r["note"])
                for r in q("select * from public.invoices where business_id = %s order by date, id")]
    allocs: dict[str, list[ledger.Allocation]] = {}
    for r in q("select * from public.allocations where business_id = %s order by payment_id, invoice_id"):
        allocs.setdefault(r["payment_id"], []).append(ledger.Allocation(invoice=r["invoice_id"], amount=r["amount"]))
    payments = [ledger.Payment(id=r["id"], date=r["date"], direction=r["direction"], party=r["party"],
                               amount=r["amount"], note=r["note"], allocations=allocs.get(r["id"], []))
                for r in q("select * from public.payments where business_id = %s order by date, id")]
    cash_sales = [ledger.CashSale(id=r["id"], date=r["date"], amount=r["amount"], method=r["method"],
                                  sku=r["sku"], qty=_d(r["qty"]) if r["qty"] is not None else None,
                                  customer=r["customer"], note=r["note"])
                  for r in q("select * from public.cash_sales where business_id = %s order by date, id")]
    expenses = [ledger.Expense(id=r["id"], date=r["date"], amount=r["amount"], category=r["category"],
                               paid_from=r["paid_from"], note=r["note"])
                for r in q("select * from public.expenses where business_id = %s order by date, id")]
    reversals = [ledger.Reversal(id=r["id"], reverses=r["reverses"], date=r["date"], reason=r["reason"])
                 for r in q("select * from public.reversals where business_id = %s order by id")]
    log = [ledger.LogEntry(id=r["id"], at=r["created_at"].isoformat(), action=r["action"], summary=r["summary"],
                           fingerprint=r["fingerprint"], pending_id=r["pending_id"])
           for r in q("select * from public.entries where business_id = %s order by seq")]
    cur.execute("select to_regclass('public.book_settings') is not null as ok, "
                "to_regclass('public.adjustments') is not null as adj")
    there = cur.fetchone()
    adjustments = [ledger.Adjustment(id=r["id"], date=r["date"], kind=r["kind"], sku=r["sku"],
                                     qty=_d(r["qty"]) if r["qty"] is not None else None, restock=r["restock"],
                                     party=r["party"], amount=r["amount"], method=r["method"],
                                     allocations=[ledger.Allocation(**a) for a in r["allocations"]], note=r["note"])
                   for r in (q("select * from public.adjustments where business_id = %s order by date, id")
                             if there["adj"] else [])]       # none until migration 0013 is run
    st = None
    if there["ok"]:              # until migration 0010 is run, every shop keeps its book here
        upi = ", upi_id" if _has_upi(cur) else ""
        cur.execute(f"select software, mode{upi} from public.book_settings where business_id = %s", (business_id,))
        st = cur.fetchone()
    setup = (ledger.BookSetup(software=st["software"], mode=st["mode"], upi_id=st.get("upi_id"))
             if st else ledger.BookSetup())
    return ledger.Book(business=biz["name"], setup=setup, items=items, parties=parties, movements=movements,
                       invoices=invoices, payments=payments, cash_sales=cash_sales, expenses=expenses,
                       adjustments=adjustments, reversals=reversals, log=log)


def _has_upi(cur: psycopg.Cursor) -> bool:
    """Until migration 0011 is run there is no upi_id column; the app works without pay links."""
    cur.execute("select exists (select 1 from information_schema.columns where table_schema = 'public'"
                " and table_name = 'book_settings' and column_name = 'upi_id') as ok")
    return bool(cur.fetchone()["ok"])


def has_item_details(cur: psycopg.Cursor) -> bool:
    """Until migration 0014 is run there is nowhere to keep prices, supplier and rack."""
    cur.execute("select exists (select 1 from information_schema.columns where table_schema = 'public'"
                " and table_name = 'items' and column_name = 'place') as ok")
    return bool(cur.fetchone()["ok"])


def save_setup(cur: psycopg.Cursor, business_id: str, setup: ledger.BookSetup) -> None:
    """Owner only (RLS). Not a book entry: it changes what the app offers, not any figure."""
    if _has_upi(cur):
        cur.execute("""insert into public.book_settings (business_id, software, mode, upi_id) values (%s, %s, %s, %s)
                       on conflict (business_id) do update set software = excluded.software, mode = excluded.mode,
                       upi_id = excluded.upi_id""", (business_id, setup.software, setup.mode, setup.upi_id))
        return
    if setup.upi_id:
        raise ledger.LedgerError("Pay links need a database update (migration 0011). Your other settings were not changed.")
    cur.execute("""insert into public.book_settings (business_id, software, mode) values (%s, %s, %s)
                   on conflict (business_id) do update set software = excluded.software, mode = excluded.mode""",
                (business_id, setup.software, setup.mode))


def load_statements(cur: psycopg.Cursor, business_id: str) -> list[dict[str, str]]:
    cur.execute("""select id::text, name, text from public.statements
                   where business_id = %s and removed_at is null order by created_at""", (business_id,))
    return [dict(r) for r in cur.fetchall()]


def save_statement(cur: psycopg.Cursor, business_id: str, name: str, text: str) -> str:
    # replacing a statement of the same name hides the old one (no deletes)
    cur.execute("""update public.statements set removed_at = now()
                   where business_id = %s and name = %s and removed_at is null""", (business_id, name))
    cur.execute("""insert into public.statements (business_id, name, text) values (%s, %s, %s)
                   returning id::text""", (business_id, name, text))
    return cur.fetchone()["id"]


def remove_statements(cur: psycopg.Cursor, business_id: str, ago: float = 0, name: str | None = None) -> int:
    """One by its name, or all of them. `ago`: seconds since the owner pressed Remove, when it is finished later; anything added since stays."""
    cur.execute("""update public.statements set removed_at = now()
                   where business_id = %s and removed_at is null and (%s::text is null or name = %s)
                   and created_at <= now() - make_interval(secs => %s)""", (business_id, name, name, ago))
    return cur.rowcount


def append_commit(cur: psycopg.Cursor, business_id: str, old: ledger.Book, new: ledger.Book,
                  entry: ledger.LogEntry) -> None:
    """Insert the rows `commit()` added, all linked to `entry`. Raises on any constraint."""
    if len(new.adjustments) > len(old.adjustments):
        cur.execute("select to_regclass('public.adjustments') is not null as ok")
        if not cur.fetchone()["ok"]:
            raise ledger.LedgerError("Returns, damaged goods and home use need a small update to the shop's database "
                                     "(migration 0013). Not saved. Everything else works as before.")
    cur.execute("""insert into public.entries (business_id, id, seq, action, summary, fingerprint, pending_id, created_at)
                   values (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (business_id, entry.id, int(entry.id[1:]), entry.action, entry.summary,
                 entry.fingerprint, entry.pending_id, entry.at))
    if any(a.kind == "owner_in" for a in new.adjustments[len(old.adjustments):]) and not has_item_details(cur):
        raise ledger.LedgerError("Money you put in needs a small update to the shop's database (migration 0014). Not saved. "
                                 "Everything else works as before.")
    have = lambda rows, key: {key(r) for r in rows}  # noqa: E731
    known = have(old.items, lambda r: r.sku)
    details = len(new.items) > len(old.items) and has_item_details(cur)
    for it in new.items:
        if it.sku not in known:
            row = (business_id, it.sku, it.name, it.unit, it.unit_note, it.reorder_level, it.aliases, entry.id)
            if details:
                cur.execute("""insert into public.items (business_id, sku, name, unit, unit_note, reorder_level, aliases, entry_id,
                               cost_price, sell_price, supplier, place) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (*row, it.cost, it.price, it.supplier, it.place))
            else:
                cur.execute("""insert into public.items (business_id, sku, name, unit, unit_note, reorder_level, aliases, entry_id)
                               values (%s,%s,%s,%s,%s,%s,%s,%s)""", row)
    for p in new.parties[len(old.parties):]:      # by position: a cancelled party's name may be used again
        cur.execute("""insert into public.parties (business_id, name, kind, phone, entry_id)
                       values (%s,%s,%s,%s,%s)""", (business_id, p.name, p.kind, p.phone, entry.id))
    for m in new.movements:
        if m.id not in have(old.movements, lambda r: r.id):
            cur.execute("""insert into public.movements (business_id, id, date, type, sku, qty, party, note, entry_id)
                           values (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (business_id, m.id, m.date, m.type, m.sku, m.qty, m.party, m.note, entry.id))
    for i in new.invoices:
        if i.id not in have(old.invoices, lambda r: r.id):
            cur.execute("""insert into public.invoices (business_id, id, kind, party, date, due, amount, note, entry_id)
                           values (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (business_id, i.id, i.kind, i.party, i.date, i.due, i.amount, i.note, entry.id))
    for p in new.payments:
        if p.id not in have(old.payments, lambda r: r.id):
            cur.execute("""insert into public.payments (business_id, id, date, direction, party, amount, note, entry_id)
                           values (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (business_id, p.id, p.date, p.direction, p.party, p.amount, p.note, entry.id))
            for a in p.allocations:
                cur.execute("""insert into public.allocations (business_id, payment_id, invoice_id, amount)
                               values (%s,%s,%s,%s)""", (business_id, p.id, a.invoice, a.amount))
    for c in new.cash_sales:
        if c.id not in have(old.cash_sales, lambda r: r.id):
            cur.execute("""insert into public.cash_sales (business_id, id, date, amount, method, sku, qty, customer, note, entry_id)
                           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (business_id, c.id, c.date, c.amount, c.method, c.sku, c.qty, c.customer, c.note, entry.id))
    for a in new.adjustments:
        if a.id not in have(old.adjustments, lambda r: r.id):
            cur.execute("""insert into public.adjustments (business_id, id, date, kind, sku, qty, restock, party, amount,
                           method, allocations, note, entry_id) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (business_id, a.id, a.date, a.kind, a.sku, a.qty, a.restock, a.party, a.amount, a.method,
                         psycopg.types.json.Jsonb([x.model_dump(mode="json") for x in a.allocations]), a.note, entry.id))
    for r in new.reversals:
        if r.id not in have(old.reversals, lambda z: z.id):
            cur.execute("""insert into public.reversals (business_id, id, reverses, date, reason, entry_id)
                           values (%s,%s,%s,%s,%s,%s)""", (business_id, r.id, r.reverses, r.date, r.reason, entry.id))
    for x in new.expenses:
        if x.id not in have(old.expenses, lambda r: r.id):
            cur.execute("""insert into public.expenses (business_id, id, date, amount, category, paid_from, note, entry_id)
                           values (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (business_id, x.id, x.date, x.amount, x.category, x.paid_from, x.note, entry.id))


def chat_history(cur: psycopg.Cursor, business_id: str, limit: int = 40) -> list[dict[str, Any]]:
    cur.execute("""select role, body from public.chat_messages where business_id = %s and user_id = auth.uid()
                   and not body ? 'slipCancelled' order by id desc limit %s""", (business_id, limit))
    rows = [{"role": r["role"], **r["body"]} for r in reversed(cur.fetchall())]
    slips = [m["pending"]["id"] for m in rows if isinstance(m.get("pending"), dict) and m["pending"].get("id")]
    gone = cancelled_slips(cur, business_id, slips) if slips else {}
    for m in rows:
        slip = m["pending"].get("id") if isinstance(m.get("pending"), dict) else None
        if slip in gone:
            m["cancelled"], m["changed"] = True, gone[slip]
    return rows


def cancelled_slips(cur: psycopg.Cursor, business_id: str, slips: list[str]) -> dict[str, bool]:
    """Which of these slips this person cancelled, on any device, and whether a correction took the slip's place.
    The chat is only added to, so a cancel is a small note of its own beside the messages."""
    cur.execute("""select body from public.chat_messages where business_id = %s and user_id = auth.uid()
                   and body ? 'slipCancelled' and body->>'slipCancelled' = any(%s) order by id""", (business_id, slips))
    return {r["body"]["slipCancelled"]: bool(r["body"].get("changed")) for r in cur.fetchall()}


def cancel_slip(cur: psycopg.Cursor, business_id: str, slip: str, changed: bool = False) -> str | None:
    """Keep that a slip was cancelled. If it was already saved (on another device), nothing changes and its entry is returned."""
    cur.execute("select id from public.entries where business_id = %s and pending_id = %s", (business_id, slip))
    if (saved := cur.fetchone()):
        return saved["id"]
    if slip not in cancelled_slips(cur, business_id, [slip]):
        add_chat(cur, business_id, [{"role": "assistant", "slipCancelled": slip, "changed": changed}])
    return None


def add_chat(cur: psycopg.Cursor, business_id: str, messages: list[dict[str, Any]]) -> None:
    for m in messages:
        body = {k: v for k, v in m.items() if k != "role"}
        cur.execute("insert into public.chat_messages (business_id, role, body) values (%s, %s, %s::jsonb)",
                    (business_id, m["role"], psycopg.types.json.Jsonb(body)))


def clear_chat(cur: psycopg.Cursor, business_id: str, ago: float = 0) -> int:
    cur.execute("""delete from public.chat_messages where business_id = %s and user_id = auth.uid()
                   and created_at <= now() - make_interval(secs => %s)""", (business_id, ago))
    return cur.rowcount


# ---- people: members and invites (Notion #47) --------------------------------------
def sync_membership(cur) -> int:
    cur.execute("select public.sync_membership() as n")
    return cur.fetchone()["n"]


def people(cur, business_id: str, is_owner: bool) -> dict:
    cur.execute("""select user_id::text, email, role, created_at from public.business_members
                   where business_id = %s order by (role = 'owner') desc, created_at""", (business_id,))
    members = [{"user_id": r["user_id"], "email": r["email"], "role": r["role"]} for r in cur.fetchall()]
    invites = []
    if is_owner:
        cur.execute("""select id::text, email, role, created_at from public.invites
                       where business_id = %s and accepted_at is null and revoked_at is null
                       order by created_at""", (business_id,))
        invites = [{"id": r["id"], "email": r["email"], "role": r["role"], "created_at": r["created_at"].isoformat()}
                   for r in cur.fetchall()]
    return {"members": members, "invites": invites}


def invite(cur, business_id: str, email: str, role: str) -> dict:
    cur.execute("""insert into public.invites (business_id, email, role, invited_by)
                   values (%s, %s, %s, auth.uid()) returning id::text, email, role""", (business_id, email, role))
    return dict(cur.fetchone())


def revoke_invite(cur, business_id: str, invite_id: str) -> int:
    cur.execute("""update public.invites set revoked_at = now()
                   where id = %s and business_id = %s and accepted_at is null and revoked_at is null""",
                (invite_id, business_id))
    return cur.rowcount


def remove_member(cur, business_id: str, user_id: str) -> int:
    cur.execute("delete from public.business_members where business_id = %s and user_id = %s and role <> 'owner'",
                (business_id, user_id))
    return cur.rowcount


def delete_my_account(cur) -> dict:
    """Delete the signed-in person's shops, memberships and profile (0008)."""
    cur.execute("select public.delete_my_account() as result")
    row = cur.fetchone()
    return row["result"] if isinstance(row, dict) else row[0]
