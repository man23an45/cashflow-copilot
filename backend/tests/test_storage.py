"""Signed-in mode against a real Postgres with the repo's migrations.

Proves: each shop's records are isolated (RLS + the API's membership check),
browsers can't write the book directly, the book is append-only, accountants
can read but not save, the same slip saves exactly once even when confirmed
twice at the same time, LEDGER_SECRET is enforced, and the figures from the
database match the engine on the same records (the engine is the oracle).

Runs when TEST_DATABASE_URL points at a Postgres superuser (CI starts one);
skipped otherwise. Uses supabase/tests/supabase_shim.sql in place of Supabase.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import date
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")
jwt = pytest.importorskip("jwt")

BASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not BASE_URL, reason="TEST_DATABASE_URL not set")

ROOT = Path(__file__).resolve().parents[2]
SQL = [ROOT / "supabase/tests/supabase_shim.sql", *sorted((ROOT / "supabase/migrations").glob("*.sql"))]
JWT_SECRET = "test-jwt-secret-for-local-runs-only-0123456789"
LEDGER_SECRET = "x" * 48
AS_OF = "2026-12-08"


def _db_url(name: str) -> str:
    base, _, _ = BASE_URL.rpartition("/")
    return f"{base}/{name}"


@pytest.fixture(scope="module")
def dburl():
    name = f"cc_t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(BASE_URL, autocommit=True) as c:
        c.execute(f"create database {name}")
    url = _db_url(name)
    with psycopg.connect(url, autocommit=True) as c:
        for f in SQL:
            c.execute(f.read_text())
    yield url
    with psycopg.connect(BASE_URL, autocommit=True) as c:
        c.execute(f"drop database {name} with (force)")


def _user(dburl, email):
    uid = str(uuid.uuid4())
    with psycopg.connect(dburl, autocommit=True) as c:
        c.execute("insert into auth.users (id, email) values (%s, %s)", (uid, email))
    return uid


def _as(dburl, uid, role="authenticated"):
    c = psycopg.connect(dburl)
    c.execute(f"set role {role}")
    c.execute("select set_config('request.jwt.claims', %s, false)", (json.dumps({"sub": uid}),))
    return c


def _seed_sample(dburl, bid):
    """Load the synthetic sample shop into a business (as the database owner, like an import)."""
    from app.ledger import book as ledger
    from app.ledger.sample import SAMPLE_BOOK
    b = ledger.Book.model_validate(SAMPLE_BOOK)
    with psycopg.connect(dburl, autocommit=True) as c:
        for i in b.items:
            c.execute("insert into items (business_id, sku, name, unit, unit_note, reorder_level, aliases) values (%s,%s,%s,%s,%s,%s,%s)",
                      (bid, i.sku, i.name, i.unit, i.unit_note, i.reorder_level, i.aliases))
        for p in b.parties:
            c.execute("insert into parties (business_id, name, kind, phone) values (%s,%s,%s,%s)", (bid, p.name, p.kind, p.phone))
        for m in b.movements:
            c.execute("insert into movements (business_id, id, date, type, sku, qty, party, note) values (%s,%s,%s,%s,%s,%s,%s,%s)",
                      (bid, m.id, m.date, m.type, m.sku, m.qty, m.party, m.note))
        for v in b.invoices:
            c.execute("insert into invoices (business_id, id, kind, party, date, due, amount, note) values (%s,%s,%s,%s,%s,%s,%s,%s)",
                      (bid, v.id, v.kind, v.party, v.date, v.due, v.amount, v.note))
        for p in b.payments:
            c.execute("insert into payments (business_id, id, date, direction, party, amount, note) values (%s,%s,%s,%s,%s,%s,%s)",
                      (bid, p.id, p.date, p.direction, p.party, p.amount, p.note))
            for a in p.allocations:
                c.execute("insert into allocations (business_id, payment_id, invoice_id, amount) values (%s,%s,%s,%s)",
                          (bid, p.id, a.invoice, a.amount))
    return b


@pytest.fixture(scope="module")
def world(dburl):
    """Owner A with the sample shop, owner B with an empty shop, accountant C on A's shop."""
    a, b, c = _user(dburl, "a@example.test"), _user(dburl, "b@example.test"), _user(dburl, "c@example.test")
    ids = {}
    for uid, name in ((a, "Sri Lakshmi Traders (sample)"), (b, "Other Shop")):
        # the website creates the business as the signed-in owner (0001's policy)
        with _as(dburl, uid) as conn:
            ids[uid] = conn.execute("insert into businesses (owner_id, name) values (%s, %s) returning id::text",
                                    (uid, name)).fetchone()[0]
            conn.commit()
    sample = _seed_sample(dburl, ids[a])
    with psycopg.connect(dburl, autocommit=True) as conn:
        conn.execute("insert into business_members (business_id, user_id, role) values (%s, %s, 'accountant')", (ids[a], c))
    return {"a": a, "b": b, "c": c, "shop_a": ids[a], "shop_b": ids[b], "sample": sample}


@pytest.fixture()
def client(dburl, monkeypatch):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.chat.rules import RulesProvider
    from app.chat.tools import ToolRunner
    monkeypatch.setenv("SUPABASE_DB_URL", dburl)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("LEDGER_SECRET", LEDGER_SECRET)
    return TestClient(create_app(provider_factory=lambda store: RulesProvider(ToolRunner(store)), hybrid=True))


def _h(uid, email="", exp=3600):
    tok = jwt.encode({"sub": uid, "email": email, "aud": "authenticated", "role": "authenticated",
                      "exp": int(time.time()) + exp}, JWT_SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {tok}"}


# ---- identity and isolation ---------------------------------------------------------

def test_me_lists_only_own_shops(client, world):
    r = client.get("/api/me", headers=_h(world["a"])).json()
    assert [(s["id"], s["role"]) for s in r["businesses"]] == [(world["shop_a"], "owner")]
    r = client.get("/api/me", headers=_h(world["c"])).json()
    assert [(s["id"], s["role"]) for s in r["businesses"]] == [(world["shop_a"], "accountant")]


def test_expired_or_forged_token_is_refused(client, world):
    assert client.get("/api/me", headers=_h(world["a"], exp=-10)).status_code == 401
    forged = jwt.encode({"sub": world["a"], "aud": "authenticated", "exp": int(time.time()) + 60}, "wrong" * 10, algorithm="HS256")
    assert client.get("/api/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_other_user_cannot_reach_shop_through_api(client, world):
    a = world["shop_a"]
    assert client.get(f"/api/book?business_id={a}", headers=_h(world["b"])).status_code == 404
    assert client.post("/api/overview", json={"business_id": a}, headers=_h(world["b"])).status_code == 404
    assert client.post("/api/chat", json={"message": "Who has unpaid invoices?", "business_id": a},
                       headers=_h(world["b"])).status_code == 404


def test_rls_isolates_shops_in_the_database(dburl, world):
    with _as(dburl, world["b"]) as conn:
        for t in ("items", "parties", "movements", "invoices", "payments", "entries", "statements", "chat_messages"):
            assert conn.execute(f"select count(*) from {t} where business_id = %s", (world["shop_a"],)).fetchone()[0] == 0
        assert conn.execute("select count(*) from businesses where id = %s", (world["shop_a"],)).fetchone()[0] == 0
    with _as(dburl, world["b"], "cashflow_api") as conn:
        assert conn.execute("select count(*) from items where business_id = %s", (world["shop_a"],)).fetchone()[0] == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("insert into items (business_id, sku, name, unit) values (%s, 'X', 'Hack', 'bags')", (world["shop_a"],))


def test_browsers_cannot_write_the_book_and_it_is_append_only(dburl, world):
    with _as(dburl, world["a"]) as conn:                       # the owner's own browser key
        assert conn.execute("select count(*) from items where business_id = %s", (world["shop_a"],)).fetchone()[0] > 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("insert into entries (business_id, id, seq, action, summary, fingerprint, pending_id) "
                         "values (%s, 'E9999', 9999, 'x', 'x', 'x', 'x')", (world["shop_a"],))
    for stmt in ("update items set name = 'Changed' where business_id = %s",
                 "delete from invoices where business_id = %s"):
        with _as(dburl, world["a"], "cashflow_api") as conn:  # even the API can't edit or delete
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(stmt, (world["shop_a"],))


# ---- the book, loaded from the database ------------------------------------------

def test_figures_match_the_engine_on_the_same_records(client, world):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    guest = TestClient(create_app()).post("/api/overview", json={"book": world["sample"].model_dump(mode="json"), "as_of": AS_OF}).json()
    signed = client.post("/api/overview", json={"business_id": world["shop_a"], "as_of": AS_OF}, headers=_h(world["a"])).json()
    assert signed["attention"] == guest["attention"]
    assert signed["attention"]["dues"]["to_collect"]["display"] == "₹95,500.00"   # hand-checked figure


def test_chat_answers_from_the_shops_own_book_and_syncs(client, world):
    r = client.post("/api/chat", json={"message": "How much stock of Basmati rice is left?", "business_id": world["shop_a"]},
                    headers=_h(world["a"])).json()
    assert "32" in r["reply"]
    hist = client.get(f"/api/chat/history?business_id={world['shop_a']}", headers=_h(world["a"])).json()["messages"]
    assert hist[-2]["role"] == "user" and hist[-1]["role"] == "assistant" and "32" in hist[-1]["text"]
    # the accountant shares the shop but not the owner's conversation
    assert client.get(f"/api/chat/history?business_id={world['shop_a']}", headers=_h(world["c"])).json()["messages"] == []


def test_confirm_saves_once_and_numbers_entries(client, world, dburl):
    h = _h(world["a"])
    r = client.post("/api/chat", json={"message": "Record 20 cartons received from Patel Traders.", "business_id": world["shop_a"]}, headers=h).json()
    pending = r["pending"]
    assert pending, r["reply"]
    with psycopg.connect(dburl) as c:      # nothing is saved before Confirm
        assert c.execute("select count(*) from entries where business_id = %s", (world["shop_a"],)).fetchone()[0] == 0
    ok = client.post("/api/ledger/confirm", json={"business_id": world["shop_a"], "pending": pending}, headers=h)
    assert ok.status_code == 200 and ok.json()["entry"]["id"] == "E0001"
    again = client.post("/api/ledger/confirm", json={"business_id": world["shop_a"], "pending": pending}, headers=h)
    assert again.status_code == 409 and "Already saved" in again.json()["detail"]
    book = client.get(f"/api/book?business_id={world['shop_a']}", headers=h).json()["book"]
    assert book["log"][-1]["id"] == "E0001"
    stock = client.post("/api/chat", json={"message": "How much stock of Basmati rice is left?", "business_id": world["shop_a"]}, headers=h).json()
    assert "52" in stock["reply"]
    with psycopg.connect(dburl) as c:
        row = c.execute("select created_by::text from entries where business_id = %s and id = 'E0001'", (world["shop_a"],)).fetchone()
        assert row[0] == world["a"]                 # who saved it is recorded


def test_concurrent_confirms_of_one_slip_give_one_entry(client, world, dburl):
    h = _h(world["a"])
    pending = client.post("/api/chat", json={"message": "Record 3 bags of Sugar received from Shree Sugar Co.",
                                             "business_id": world["shop_a"]}, headers=h).json()["pending"]
    codes = []
    def go():
        codes.append(client.post("/api/ledger/confirm", json={"business_id": world["shop_a"], "pending": pending}, headers=h).status_code)
    threads = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [200, 409, 409, 409]
    with psycopg.connect(dburl) as c:
        n = c.execute("select count(*) from entries where business_id = %s and pending_id = %s", (world["shop_a"], pending["id"])).fetchone()[0]
        assert n == 1


def test_accountant_reads_but_cannot_save(client, world):
    h = _h(world["c"])
    assert client.get(f"/api/book?business_id={world['shop_a']}", headers=h).status_code == 200
    pending = client.post("/api/chat", json={"message": "Record 2 bags of Sugar received from Shree Sugar Co.",
                                             "business_id": world["shop_a"]}, headers=h).json()["pending"]
    r = client.post("/api/ledger/confirm", json={"business_id": world["shop_a"], "pending": pending}, headers=h)
    assert r.status_code == 403


def test_statements_are_kept_with_the_shop(client, world):
    from app.api.main import SAMPLE
    h = _h(world["a"])
    assert client.post("/api/statements/save", json={"business_id": world["shop_a"], "name": "sample.csv",
                                                      "text": SAMPLE.read_text()}, headers=h).status_code == 200
    o = client.post("/api/overview", json={"business_id": world["shop_a"], "as_of": AS_OF}, headers=h).json()
    assert o["cash"]["balance"]["display"] == "₹5,18,359.25"
    assert client.post("/api/statements/save", json={"business_id": world["shop_b"], "name": "x.csv",
                                                      "text": SAMPLE.read_text()}, headers=h).status_code == 404
    client.post("/api/statements/remove", json={"business_id": world["shop_a"]}, headers=h)
    assert client.post("/api/overview", json={"business_id": world["shop_a"]}, headers=h).json()["cash"] is None


def test_ledger_secret_is_required_with_storage_on(client, world, monkeypatch):
    monkeypatch.setenv("LEDGER_SECRET", "")
    r = client.post("/api/chat", json={"message": "Record 4 bags of Sugar received from Shree Sugar Co.",
                                       "business_id": world["shop_a"]}, headers=_h(world["a"])).json()
    assert r["pending"] is None and "LEDGER_SECRET" in r["reply"]


def test_guest_mode_unchanged_when_storage_is_on(client):
    from app.ledger.sample import SAMPLE_BOOK
    r = client.post("/api/chat", json={"message": "How much stock of Basmati rice is left?", "book": SAMPLE_BOOK}).json()
    assert "32" in r["reply"]


def test_cash_sales_and_expenses_are_stored_and_reloaded(client, world, dburl):
    h, shop = _h(world["a"]), world["shop_a"]
    for msg in ("Sold 2 bags of sugar at ₹2,100 each by UPI", "Paid ₹2,000 electricity bill", "Today's cash sales ₹3,500"):
        pending = client.post("/api/chat", json={"message": msg, "business_id": shop}, headers=h).json()["pending"]
        assert pending and pending["action"] in ("cash_sale", "expense"), msg
        assert client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=h).status_code == 200
    with psycopg.connect(dburl) as c:
        sales = c.execute("select amount, method, sku from cash_sales where business_id = %s order by id", (shop,)).fetchall()
        assert [(str(a), m, s) for a, m, s in sales] == [("4200.00", "upi", "SUGAR"), ("3500.00", "cash", "")]
        assert c.execute("select category, amount::text from expenses where business_id = %s", (shop,)).fetchall() \
            == [("Electricity & utilities", "2000.00")]
    book = client.get(f"/api/book?business_id={shop}", headers=h).json()["book"]
    assert len(book["cash_sales"]) == 2 and len(book["expenses"]) == 1
    r = client.post("/api/chat", json={"message": "How much did I sell today?", "business_id": shop}, headers=h).json()
    assert "₹7,700.00" in r["reply"]                         # hand-checked: 4,200 + 3,500
    with _as(dburl, world["a"]) as conn:                      # browsers still can't write
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("insert into expenses (business_id, id, date, amount, category) values (%s, 'X1', now(), 1, 'Rent')", (shop,))
    with _as(dburl, world["a"], "cashflow_api") as conn:      # and the API can't edit or delete
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("delete from cash_sales where business_id = %s", (shop,))


def test_old_dues_new_party_and_correction_are_stored(client, world, dburl):
    h, shop = _h(world["a"]), world["shop_a"]
    def say(msg):
        pending = client.post("/api/chat", json={"message": msg, "business_id": shop}, headers=h).json()["pending"]
        assert pending, msg
        r = client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=h)
        assert r.status_code == 200, r.text
        return r.json()["entry"]["id"]
    due = say("Ramesh owes me 8,000")
    say(f"cancel {due}")
    with psycopg.connect(dburl) as c:
        assert c.execute("select kind, entry_id from parties where business_id = %s and name = 'Ramesh'",
                         (shop,)).fetchone() == ("customer", due)
        assert c.execute("select amount::text from invoices where business_id = %s and id = %s",
                         (shop, f"OB-{due}")).fetchone() == ("8000.00",)
        assert c.execute("select reverses from reversals where business_id = %s", (shop,)).fetchone() == (due,)
    r = client.post("/api/chat", json={"message": "Who owes me money?", "business_id": shop}, headers=h).json()
    assert "Ramesh" not in r["reply"]                         # cancelled: not counted, but not deleted either
    recs = client.post("/api/records", json={"business_id": shop}, headers=h).json()
    assert {e["id"]: e["reversed_by"] for e in recs["entries"]}[due] is not None


def test_new_empty_shop_is_set_up_from_chat(client, world, dburl):
    h = _h(world["a"])
    with psycopg.connect(dburl, autocommit=True) as c:
        shop = c.execute("insert into businesses (owner_id, name) values (%s, 'Anita Stores') returning id",
                         (world["a"],)).fetchone()[0]
    shop = str(shop)
    for msg in ("Add item Jaggery, 30 kg bags, 14 in stock, reorder at 10", "Add customer Sharma Stores 98765 43210",
                "Sold 4 bags of jaggery to Sharma Stores at ₹1,500 each"):
        pending = client.post("/api/chat", json={"message": msg, "business_id": shop}, headers=h).json()["pending"]
        assert pending, msg
        assert client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=h).status_code == 200
    o = client.post("/api/overview", json={"business_id": shop}, headers=h).json()
    assert o["counts"]["items"] == 1 and o["counts"]["parties"] == 1
    r = client.post("/api/chat", json={"message": "kitna jaggery bacha hai", "business_id": shop}, headers=h).json()
    assert "10 bags" in r["reply"]                                              # 14 - 4, reloaded from Postgres
    with psycopg.connect(dburl) as c:
        assert c.execute("select type, qty::text from movements where business_id = %s order by id",
                         (shop,)).fetchall() == [("opening", "14.000"), ("sold", "4.000")]


def test_spreadsheet_import_signed_in(client, world, dburl):
    import base64
    h, shop = _h(world["a"]), world["shop_a"]
    data = base64.b64encode(b"Name,Type,Phone,Old dues\nRamesh Kumar,customer,9876543210,8000\n").decode()
    j = client.post("/api/import/preview", json={"filename": "people.csv", "content_b64": data, "business_id": shop},
                    headers=h).json()
    assert j["counts"]["new"] == 1
    assert client.post("/api/ledger/confirm", json={"business_id": shop, "pending": j["pending"]}, headers=h).status_code == 200
    with psycopg.connect(dburl) as c:
        assert c.execute("select amount::text from invoices where business_id = %s and id like 'OB1-%%'", (shop,)).fetchone() \
            == ("8000.00",)
    again = client.post("/api/import/preview", json={"filename": "people.csv", "content_b64": data, "business_id": shop},
                        headers=h).json()
    assert again["counts"] == {"new": 0, "skip": 1, "error": 0} and again["pending"] is None
    acc = client.post("/api/import/preview", json={"filename": "people.csv", "content_b64": data, "business_id": shop},
                      headers=_h(world["c"]))
    assert acc.status_code == 403


def test_invites_staff_and_accountant_end_to_end(client, world, dburl):
    """#47: owner invites by email; the person joins on sign-in with that email; roles apply; revoke/remove work."""
    a, shop = world["a"], world["shop_a"]
    ha = _h(a, "a@example.test")
    staff = _user(dburl, "ravi@example.test")
    hs = _h(staff, "Ravi@Example.test")                              # email case doesn't matter
    # before the invite: not a member
    assert client.get("/api/me", headers=hs).json()["businesses"] == []
    r = client.post("/api/people/invite", json={"business_id": shop, "email": "RAVI@example.test", "role": "staff"}, headers=ha)
    assert r.status_code == 200 and r.json()["invite"]["email"] == "ravi@example.test"
    dup = client.post("/api/people/invite", json={"business_id": shop, "email": "ravi@example.test", "role": "accountant"}, headers=ha)
    assert dup.status_code == 409
    # only the owner can invite
    assert client.post("/api/people/invite", json={"business_id": shop, "email": "x@example.test", "role": "staff"},
                       headers=_h(world["c"], "c@example.test")).status_code == 403
    # signing in accepts it
    me = client.get("/api/me", headers=hs).json()
    assert me["joined"] == 1 and [(b["id"], b["role"]) for b in me["businesses"]] == [(shop, "staff")]
    # staff can record
    pending = client.post("/api/chat", json={"message": "Paid ₹450 tea for staff", "business_id": shop}, headers=hs).json()["pending"]
    assert client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=hs).status_code == 200
    # the owner sees people; open invite gone
    p = client.get(f"/api/people?business_id={shop}", headers=ha).json()
    assert {m["email"]: m["role"] for m in p["members"]}["ravi@example.test"] == "staff" and p["invites"] == []
    assert [m for m in p["members"] if m["you"]][0]["role"] == "owner"
    # staff can see who's in the shop but not invites, and can't manage people
    ps = client.get(f"/api/people?business_id={shop}", headers=hs).json()
    assert ps["your_role"] == "staff" and ps["invites"] == []
    assert client.post("/api/people/remove", json={"business_id": shop, "id": a}, headers=hs).status_code == 403
    # owner can't remove themselves or another owner; can remove staff
    assert client.post("/api/people/remove", json={"business_id": shop, "id": a}, headers=ha).status_code == 400
    assert client.post("/api/people/remove", json={"business_id": shop, "id": staff}, headers=ha).status_code == 200
    assert client.get(f"/api/book?business_id={shop}", headers=hs).status_code == 404
    # revoke: an invite that was revoked is not accepted on sign-in
    acct = _user(dburl, "meena@example.test")
    inv = client.post("/api/people/invite", json={"business_id": shop, "email": "meena@example.test", "role": "accountant"},
                      headers=ha).json()["invite"]
    assert client.post("/api/people/revoke", json={"business_id": shop, "id": inv["id"]}, headers=ha).status_code == 200
    assert client.get("/api/me", headers=_h(acct, "meena@example.test")).json()["businesses"] == []
    # invites can't be read or written from the browser directly
    with _as(dburl, a) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select * from invites").fetchall()
    # another owner can't invite into this shop
    assert client.post("/api/people/invite", json={"business_id": shop, "email": "z@example.test", "role": "staff"},
                       headers=_h(world["b"], "b@example.test")).status_code == 404


def test_accountant_invite_is_read_only(client, world, dburl):
    shop, ha = world["shop_a"], _h(world["a"], "a@example.test")
    acct = _user(dburl, "ca@example.test")
    client.post("/api/people/invite", json={"business_id": shop, "email": "ca@example.test", "role": "accountant"}, headers=ha)
    h = _h(acct, "ca@example.test")
    assert client.get("/api/me", headers=h).json()["businesses"][0]["role"] == "accountant"
    pending = client.post("/api/chat", json={"message": "Paid ₹450 tea for staff", "business_id": shop}, headers=h).json()["pending"]
    r = client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=h)
    assert r.status_code == 403


# ---- delete my account (privacy review, #35) -----------------------------------------

def _count(dburl, sql, *args):
    with psycopg.connect(dburl, autocommit=True) as c:
        return c.execute(sql, args).fetchone()[0]


def test_delete_account_needs_typed_confirmation(client, world, dburl):
    r = client.post("/api/account/delete", json={"confirm": "yes"}, headers=_h(world["a"], "a@example.test"))
    assert r.status_code == 400 and "DELETE" in r.json()["detail"]
    assert client.post("/api/account/delete", json={"confirm": "DELETE"}).status_code == 401
    assert _count(dburl, "select count(*) from businesses where id = %s", world["shop_a"]) == 1


def test_staff_deleting_their_account_leaves_the_shop_and_its_book(client, world, dburl):
    a, shop = world["a"], world["shop_a"]
    staff = _user(dburl, "ravi@example.test")
    client.post("/api/people/invite", json={"business_id": shop, "email": "ravi@example.test", "role": "staff"},
                headers=_h(a, "a@example.test"))
    hs = _h(staff, "ravi@example.test")
    assert client.get("/api/me", headers=hs).json()["joined"] == 1
    pending = client.post("/api/chat", json={"message": "Paid ₹380 for packing bags", "business_id": shop}, headers=hs).json()["pending"]
    assert client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=hs).status_code == 200
    entries_before = _count(dburl, "select count(*) from expenses where business_id = %s", shop)
    r = client.post("/api/account/delete", json={"confirm": "DELETE"}, headers=hs).json()
    assert r == {"ok": True, "shops_deleted": 0, "login_removed": True}
    assert _count(dburl, "select count(*) from business_members where user_id = %s", staff) == 0
    assert _count(dburl, "select count(*) from chat_messages where user_id = %s", staff) == 0
    assert _count(dburl, "select count(*) from auth.users where id = %s", staff) == 0
    # the shop keeps its book: the entry stays, its author cleared
    assert _count(dburl, "select count(*) from expenses where business_id = %s", shop) == entries_before
    assert _count(dburl, "select count(*) from businesses where id = %s", shop) == 1


def test_owner_deleting_their_account_removes_their_shop_only(client, world, dburl):
    # a fresh owner with a full sample shop, so the shared world stays intact
    a = _user(dburl, "dee@example.test")
    with _as(dburl, a) as conn:
        shop = conn.execute("insert into businesses (owner_id, name) values (%s, 'Dee Stores') returning id::text",
                            (a,)).fetchone()[0]
        conn.commit()
    _seed_sample(dburl, shop)
    other = world["shop_b"]
    ha = _h(a, "dee@example.test")
    client.post("/api/chat", json={"message": "How much stock of sugar?", "business_id": shop}, headers=ha)
    client.post("/api/people/invite", json={"business_id": shop, "email": "new@example.test", "role": "staff"}, headers=ha)
    other_rows = _count(dburl, "select count(*) from items where business_id = %s", other)
    tables = [r[0] for r in psycopg.connect(dburl, autocommit=True).execute(
        "select table_name from information_schema.columns where table_schema = 'public' "
        "and column_name = 'business_id' group by table_name").fetchall()]
    assert any(_count(dburl, f"select count(*) from {t} where business_id = %s", shop) for t in tables)
    r = client.post("/api/account/delete", json={"confirm": "DELETE"}, headers=ha).json()
    assert r["ok"] and r["shops_deleted"] == 1 and r["login_removed"] is True
    for t in tables:                                    # every table that holds shop data
        assert _count(dburl, f"select count(*) from {t} where business_id = %s", shop) == 0, t
    for sql in ("select count(*) from owners where id = %s", "select count(*) from onboarding_progress where owner_id = %s",
                "select count(*) from auth.users where id = %s"):
        assert _count(dburl, sql, a) == 0
    # the other owner's shop and the accountant's own login are untouched
    assert _count(dburl, "select count(*) from businesses where id = %s", other) == 1
    assert _count(dburl, "select count(*) from items where business_id = %s", other) == other_rows
    assert _count(dburl, "select count(*) from auth.users where id = %s", world["c"]) == 1


def test_delete_function_cannot_be_called_from_the_browser(world, dburl):
    with _as(dburl, world["a"]) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select public.delete_my_account()")


def test_accounts_answer_in_free_mode_until_ai_is_switched_on(dburl, world, monkeypatch):
    """Real shop data never reaches the AI provider unless AI_FOR_ACCOUNTS is on (#26)."""
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.chat.rules import RulesProvider
    from app.chat.tools import ToolRunner
    monkeypatch.setenv("SUPABASE_DB_URL", dburl)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("LEDGER_SECRET", LEDGER_SECRET)
    calls = []

    class Spy(RulesProvider):
        name = "spy-ai"
        def respond(self, history):
            calls.append(history[-1]["content"])
            return super().respond(history)

    c = TestClient(create_app(provider_factory=lambda store: Spy(ToolRunner(store)), hybrid=False))
    h = _h(world["a"], "a@example.test")
    q = {"message": "can you write me a poem about rice", "business_id": world["shop_a"]}
    monkeypatch.delenv("AI_FOR_ACCOUNTS", raising=False)
    assert c.post("/api/chat", json=q, headers=h).json()["mode"] == "free" and calls == []
    assert c.post("/api/chat", json={"message": "write me a poem"}).status_code == 200 and calls   # guest: as before
    calls.clear()
    monkeypatch.setenv("AI_FOR_ACCOUNTS", "on")
    c.post("/api/chat", json=q, headers=h)
    assert calls and calls[0] == "can you write me a poem about rice"


# ---- pilot measurement (#44) ------------------------------------------------------------

def test_pilot_counts_record_outcomes_never_words(client, world, dburl):
    shop, h = world["shop_b"], _h(world["b"], "b@example.test")
    before = _count(dburl, "select count(*) from usage_events where business_id = %s", shop)
    client.post("/api/chat", json={"message": "Add item Basmati Rice 20 bags", "business_id": shop, "via": "voice"}, headers=h)
    client.post("/api/chat", json={"message": "kitna stock hai cheeni ka", "business_id": shop}, headers=h)
    client.post("/api/chat", json={"message": "write me a cricket poem", "business_id": shop}, headers=h)
    with psycopg.connect(dburl, autocommit=True) as c:
        rows = c.execute("select kind, outcome, intent, input, language, engine from usage_events "
                         "where business_id = %s order by id", (shop,)).fetchall()[before:]
        cols = [r[0] for r in c.execute("select column_name from information_schema.columns "
                                        "where table_name = 'usage_events'").fetchall()]
    assert rows[0] == ("message", "entry_prepared", "add_item", "voice", "english", "free")
    assert rows[1][1] in ("answered", "not_understood") and rows[1][3:5] == ("typed", "hinglish")
    assert rows[2][1] == "out_of_scope"
    assert not {"text", "message", "body", "amount"} & set(cols)          # no words, no amounts
    # a confirmed entry counts as saved
    pending = client.post("/api/chat", json={"message": "Paid ₹220 for packing bags", "business_id": shop}, headers=h).json()["pending"]
    client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=h)
    assert _count(dburl, "select count(*) from usage_events where business_id = %s and kind = 'confirmed' "
                         "and intent = 'expense'", shop) == 1
    # the browser can't read or write these, and the summary is for the SQL editor only
    for sql in ("select * from usage_events", "select * from pilot_summary",
                "insert into usage_events (business_id, kind) values ('%s', 'message')" % shop):
        with _as(dburl, world["b"]) as conn:          # a fresh browser-role session each time
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)
    with psycopg.connect(dburl, autocommit=True) as c:
        summary = {r[0]: r for r in c.execute("select * from pilot_summary").fetchall()}
    assert summary["Other Shop"][1] >= 4


def test_feedback_is_stored_for_members_only(client, world, dburl):
    h = _h(world["b"], "b@example.test")
    assert client.post("/api/feedback", json={"body": "Voice works well, add Marathi", "business_id": world["shop_b"]},
                       headers=h).status_code == 200
    assert _count(dburl, "select count(*) from feedback where body = 'Voice works well, add Marathi'") == 1
    assert client.post("/api/feedback", json={"body": "hi"}).status_code == 401
    # not a member of shop A: refused
    r = client.post("/api/feedback", json={"body": "sneaky", "business_id": world["shop_a"]}, headers=h)
    assert r.status_code == 404 and _count(dburl, "select count(*) from feedback where body = 'sneaky'") == 0


# ---- where the shop keeps its books (0010) ------------------------------------------------
def test_book_setup_owner_only_and_members_see_it(client, world, dburl):
    body = {"software": "khatabook", "mode": "mirror", "business_id": world["shop_a"]}
    r = client.post("/api/books/setup", json=body, headers=_h(world["c"]))       # accountant
    assert r.status_code == 403 and "owner" in r.json()["detail"]
    r = client.post("/api/books/setup", json=body, headers=_h(world["b"]))       # another shop's owner
    assert r.status_code == 404
    r = client.post("/api/books/setup", json=body, headers=_h(world["a"]))
    assert r.status_code == 200 and r.json()["book"]["setup"] == {"software": "khatabook", "mode": "mirror", "upi_id": None}
    seen = client.get(f"/api/book?business_id={world['shop_a']}", headers=_h(world["c"])).json()
    assert seen["book"]["setup"]["mode"] == "mirror"
    # mirror mode: the chat offers no slip, and exports are refused
    r = client.post("/api/chat", json={"message": "Sold 2 bags of sugar to Sharma Stores on credit at 2100",
                                       "business_id": world["shop_a"]}, headers=_h(world["a"])).json()
    assert r["pending"] is None and "Khatabook" in r["reply"]
    r = client.post("/api/export", json={"app": "tally", "business_id": world["shop_a"]}, headers=_h(world["a"]))
    assert r.status_code == 409
    # the API role can't write the table directly for someone else's shop either (RLS)
    with _as(dburl, world["b"], "cashflow_api") as c:
        n = c.execute("update public.book_settings set mode = 'copilot' where business_id = %s",
                      (world["shop_a"],)).rowcount
        assert n == 0
    r = client.post("/api/books/setup", json={**body, "mode": "copilot", "software": "tally"}, headers=_h(world["a"]))
    assert r.json()["book"]["setup"] == {"software": "tally", "mode": "copilot", "upi_id": None}
    r = client.post("/api/export", json={"app": "tally", "business_id": world["shop_a"]}, headers=_h(world["c"]))
    assert r.status_code == 200 and r.json()["filename"].startswith("tally-export-")
    client.post("/api/books/setup", json={**body, "mode": "copilot", "software": "none"}, headers=_h(world["a"]))


# ---- missed-message shape and pay links (0011) ---------------------------------------------
def test_missed_messages_keep_shape_not_words(client, world, dburl):
    shop, h = world["shop_b"], _h(world["b"], "b@example.test")
    client.post("/api/chat", json={"message": "write me a cricket poem about 11 players", "business_id": shop}, headers=h)
    with psycopg.connect(dburl, autocommit=True) as c:
        row = c.execute("select outcome, topic, words, has_amount from usage_events where business_id = %s "
                        "order by id desc limit 1", (shop,)).fetchone()
        misses = c.execute("select topic, outcome, messages from pilot_misses").fetchall()
    assert row == ("out_of_scope", "other", 8, True)
    assert any(m[1] == "out_of_scope" and m[2] >= 1 for m in misses)
    with _as(dburl, world["b"]) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select * from pilot_misses")


def test_upi_id_owner_sets_members_get_link(client, world, dburl):
    body = {"software": "none", "mode": "copilot", "business_id": world["shop_a"]}
    r = client.post("/api/books/setup", json={**body, "upi_id": "shopa@okhdfc"}, headers=_h(world["c"]))   # accountant
    assert r.status_code == 403
    r = client.post("/api/books/setup", json={**body, "upi_id": "ShopA@okhdfc"}, headers=_h(world["a"]))
    assert r.status_code == 200 and r.json()["book"]["setup"]["upi_id"] == "shopa@okhdfc"
    r = client.post("/api/books/setup", json={**body, "software": "tally"}, headers=_h(world["a"]))        # kept
    assert r.json()["book"]["setup"]["upi_id"] == "shopa@okhdfc"
    seen = client.get(f"/api/book?business_id={world['shop_a']}", headers=_h(world["c"])).json()
    assert seen["book"]["setup"]["upi_id"] == "shopa@okhdfc"
    with psycopg.connect(dburl, autocommit=True) as c:                    # the database checks it too
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute("update public.book_settings set upi_id = 'not a upi' where business_id = %s", (world["shop_a"],))
    client.post("/api/books/setup", json={**body, "upi_id": None}, headers=_h(world["a"]))
    assert client.get(f"/api/book?business_id={world['shop_a']}", headers=_h(world["a"])).json()["book"]["setup"]["upi_id"] is None


def test_a_cancelled_name_can_be_added_again(dburl, client):
    """31 Dec 2026: the slip said Saved but the customer never appeared, and the item was refused for good."""
    from app.ledger import book as ledger
    uid = _user(dburl, "again@example.test")
    with _as(dburl, uid) as conn:
        bid = conn.execute("insert into businesses (owner_id, name) values (%s, 'Again') returning id::text", (uid,)).fetchone()[0]
        conn.commit()
    c, h = client, _h(uid, "again@example.test")

    def say(message):
        j = c.post("/api/chat", headers=h, json={"message": message, "business_id": bid, "free_only": True}).json()
        assert j["pending"], (message, j["reply"])
        r = c.post("/api/ledger/confirm", headers=h, json={"pending": j["pending"], "business_id": bid})
        assert r.status_code == 200, r.text
        return r.json()["entry"]["id"]
    for first, again in (("Add customer Kiran Stores", "Add customer Kiran Stores 9876543210"),
                         ("Add item Jaggery, 30 kg bags, 14 in stock, reorder at 10", "Add item Jaggery, 30 kg bags, 15 in stock, reorder at 10")):
        e = say(first)
        say(f"cancel {e}")
        say(again)
    say("Kiran Stores owes me ₹500 from before")
    book = c.get(f"/api/book?business_id={bid}", headers=h).json()["book"]
    now = ledger.effective(ledger.Book.model_validate(book))
    assert [p.phone for p in now.parties] == ["9876543210"] and [i.name for i in now.items] == ["Jaggery"]
    assert ledger.stock_of(now, now.items[0].sku) == 15
    r = c.post("/api/chat", headers=h, json={"message": "How much does Kiran Stores owe me?", "business_id": bid, "free_only": True})
    assert "₹500.00" in r.json()["reply"]


def test_before_the_update_it_says_so_and_saves_nothing(dburl, client):
    """A shop whose database hasn't had migration 0012 yet gets the truth, not "Saved"."""
    uid = _user(dburl, "older@example.test")
    with _as(dburl, uid) as conn:
        bid = conn.execute("insert into businesses (owner_id, name) values (%s, 'Older') returning id::text", (uid,)).fetchone()[0]
        conn.commit()
    h = _h(uid, "older@example.test")
    with psycopg.connect(dburl, autocommit=True) as c:
        c.execute("create unique index items_name_uq on public.items (business_id, lower(name)) where business_id = '" + bid + "'")
    try:
        def slip(m):
            return client.post("/api/chat", headers=h, json={"message": m, "business_id": bid, "free_only": True}).json()["pending"]
        confirm = lambda p: client.post("/api/ledger/confirm", headers=h, json={"pending": p, "business_id": bid})  # noqa: E731
        e = confirm(slip("Add item Jaggery, 30 kg bags, 14 in stock")).json()["entry"]["id"]
        confirm(slip(f"cancel {e}"))
        r = confirm(slip("Add item Jaggery, 30 kg bags, 15 in stock"))
        assert r.status_code == 409 and "migration 0012" in r.json()["detail"] and "Not saved" in r.json()["detail"]
        assert len(client.get(f"/api/book?business_id={bid}", headers=h).json()["book"]["log"]) == 2
    finally:
        with psycopg.connect(dburl, autocommit=True) as c:
            c.execute("drop index public.items_name_uq")


def test_odd_input_is_refused_plainly(client, world):
    h = _h(world["a"])
    shop = world["shop_a"]
    assert client.post("/api/people/remove", headers=h, json={"business_id": shop, "id": "nope"}).status_code == 422
    r = client.post("/api/feedback", headers=h, json={"body": "  \x00 ", "business_id": shop})
    assert r.status_code == 422 and r.json()["detail"] == "Please write something first."


def test_returns_losses_home_use_and_a_second_yes_are_stored(client, world, dburl):
    from app.ledger import book as ledger
    h, shop = _h(world["a"]), world["shop_a"]
    say = lambda m: client.post("/api/chat", headers=h, json={"message": m, "business_id": shop, "free_only": True}).json()  # noqa: E731

    def save(m, **more):
        p = say(m)["pending"]
        assert p, m
        return client.post("/api/ledger/confirm", headers=h, json={"pending": p, "business_id": shop, **more})
    get = lambda: ledger.effective(ledger.Book.model_validate(  # noqa: E731
        client.get(f"/api/book?business_id={shop}", headers=h).json()["book"]))
    was = get()
    sharma, sugar = ledger.find_party(was, "Sharma Stores"), ledger.find_item(was, "Sugar").sku
    for m in ("Sharma Stores returned 1 bag of sugar at 2100 each", "1 bag of sugar damaged", "Took 1500 from galla for home"):
        assert save(m).status_code == 200, m
    now = get()
    assert [a.kind for a in now.adjustments[-3:]] == ["sales_return", "stock_loss", "own_use"]
    assert ledger._owed(was, sharma) - ledger._owed(now, sharma) == 2100 and ledger.stock_of(now, sugar) == ledger.stock_of(was, sugar)
    r = save("Took 1500 from galla for home")
    assert r.status_code == 409 and r.json()["duplicate_of"] == now.log[-1].id and len(get().log) == len(now.log)
    assert save("Took 1500 from galla for home", again=now.log[-1].id).status_code == 200
    assert sum(a.amount or 0 for a in get().adjustments if a.kind == "own_use") == 3000
    with _as(dburl, world["b"]) as c:                                 # another shop sees none of it
        assert c.execute("select count(*) from adjustments").fetchone()[0] == 0
    with _as(dburl, world["a"]) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute("delete from adjustments")


def test_before_migration_0013_everything_else_still_works(client, world, dburl):
    h, shop = _h(world["a"]), world["shop_a"]

    def save(m):
        p = client.post("/api/chat", headers=h, json={"message": m, "business_id": shop, "free_only": True}).json()["pending"]
        return client.post("/api/ledger/confirm", headers=h, json={"pending": p, "business_id": shop})
    with psycopg.connect(dburl, autocommit=True) as c:
        c.execute("alter table public.adjustments rename to adjustments_later")
    try:
        assert save("Sold ₹777 cash").status_code == 200
        n = len(client.get(f"/api/book?business_id={shop}", headers=h).json()["book"]["log"])
        r = save("Took 999 from galla for home")
        assert r.status_code == 409 and "migration 0013" in r.json()["detail"] and "Not saved" in r.json()["detail"]
        assert len(client.get(f"/api/book?business_id={shop}", headers=h).json()["book"]["log"]) == n
    finally:
        with psycopg.connect(dburl, autocommit=True) as c:
            c.execute("alter table public.adjustments_later rename to adjustments")


def test_migration_0013_can_run_twice(dburl):
    with psycopg.connect(dburl, autocommit=True) as c:
        c.execute((ROOT / "supabase/migrations/0013_returns_losses_home_use.sql").read_text())


STOCK = ("sku,fabric_name,unit,opening_stock_m,closing_stock_m,cost_price_per_m_inr,selling_price_per_m_inr,reorder_level_m,supplier,rack_location\n"
         "ZZ901,Test Lawn,metre,90,70,40,65,20,Loom House,Z1\n")


def _import_stock(client, h, shop):
    import base64
    r = client.post("/api/import/preview", headers=h, json={"filename": "s.csv", "content_b64": base64.b64encode(STOCK.encode()).decode(), "business_id": shop})
    assert r.status_code == 200, r.text
    return r.json()


def test_item_details_and_owners_money_are_kept(client, world, dburl):
    h, shop = _h(world["a"]), world["shop_a"]
    ask = lambda m: client.post("/api/chat", headers=h, json={"message": m, "business_id": shop, "free_only": True}).json()  # noqa: E731
    with psycopg.connect(dburl, autocommit=True) as c:                # as it is before migration 0014 is run
        c.execute("alter table adjustments drop constraint adjustments_kind_check")
        c.execute("alter table adjustments add constraint adjustments_kind_check check (kind in ('sales_return','purchase_return','stock_loss','own_use'))")
        c.execute("alter table items drop column cost_price, drop column sell_price, drop column supplier, drop column place")
    try:
        r = client.post("/api/ledger/confirm", headers=h, json={"pending": ask("I put 15000 of my own money into the shop")["pending"], "business_id": shop})
        assert r.status_code == 409 and "0014" in r.json()["detail"] and "Not saved" in r.json()["detail"]
        early = _import_stock(client, h, shop)
        assert "0014" in json.dumps(early)                            # said on the slip, never dropped in silence
        assert client.get(f"/api/book?business_id={shop}", headers=h).status_code == 200
    finally:
        with psycopg.connect(dburl, autocommit=True) as c:
            for _ in range(2):                                        # it can run twice
                c.execute((ROOT / "supabase/migrations/0014_item_details_and_owner_money.sql").read_text())
    got = _import_stock(client, h, shop)
    assert client.post("/api/ledger/confirm", headers=h, json={"pending": got["pending"], "business_id": shop}).status_code == 200
    it = next(i for i in client.get(f"/api/book?business_id={shop}", headers=h).json()["book"]["items"] if i["name"] == "Test Lawn")
    assert (float(it["cost"]), float(it["price"]), it["supplier"], it["place"]) == (40, 65, "Loom House", "Z1")
    assert "₹40.00" in ask("What is the cost price of Test Lawn?")["reply"]
    assert client.post("/api/ledger/confirm", headers=h, json={"pending": ask("I put 15000 of my own money into the shop")["pending"], "business_id": shop}).status_code == 200
    last = client.get(f"/api/book?business_id={shop}", headers=h).json()["book"]["adjustments"][-1]
    assert last["kind"] == "owner_in" and float(last["amount"]) == 15000


def test_one_statement_can_be_removed_on_its_own(client, world):
    h, shop = _h(world["b"]), world["shop_b"]
    for n in ("one.csv", "two.csv"):
        assert client.post("/api/statements/save", headers=h, json={"business_id": shop, "name": n, "text": "Date,Description,Debit,Credit,Balance\n01/12/2026,x,,10.00,10.00\n"}).status_code == 200
    assert client.post("/api/statements/remove", headers=h, json={"business_id": shop, "name": "one.csv"}).json()["removed"] == 1
    assert [s["name"] for s in client.get(f"/api/book?business_id={shop}", headers=h).json()["statements"]] == ["two.csv"]


def test_a_removal_finished_later_keeps_what_came_after(dburl):
    from app.storage import book_store
    from psycopg.rows import dict_row
    uid = _user(dburl, "leaver@example.test")            # a shop of its own: other tests change the shared ones
    with _as(dburl, uid) as conn:
        shop = conn.execute("insert into businesses (owner_id, name) values (%s, 'Leaver') returning id::text", (uid,)).fetchone()[0]
        conn.commit()
    with psycopg.connect(dburl, row_factory=dict_row) as c, c.cursor() as cur:
        cur.execute("set role cashflow_api")
        cur.execute("select set_config('request.jwt.claims', %s, false)", (json.dumps({"sub": uid}),))
        book_store.save_statement(cur, shop, "old.csv", "a")
        book_store.add_chat(cur, shop, [{"role": "user", "text": "old"}])
        cur.execute("reset role")
        cur.execute("update chat_messages set created_at = now() - interval '60 seconds' where business_id = %s", (shop,))
        cur.execute("update statements set created_at = now() - interval '60 seconds' where business_id = %s", (shop,))
        cur.execute("set role cashflow_api")
        book_store.save_statement(cur, shop, "new.csv", "b")
        book_store.add_chat(cur, shop, [{"role": "user", "text": "new"}])
        assert book_store.clear_chat(cur, shop, 30) == 1 and book_store.remove_statements(cur, shop, 30) == 1
        assert [m["text"] for m in book_store.chat_history(cur, shop)] == ["new"]
        assert [s["name"] for s in book_store.load_statements(cur, shop)] == ["new.csv"]
        c.rollback()


def _slip(client, h, shop, text="Record 3 bags of Sugar received from Shree Sugar Co."):
    return client.post("/api/chat", json={"message": text, "business_id": shop}, headers=h).json()["pending"]


def _history(client, h, shop):
    return client.get(f"/api/chat/history?business_id={shop}", headers=h).json()["messages"]


def test_a_cancelled_slip_is_closed_on_every_device(client, world, dburl):
    h, shop = _h(world["a"]), world["shop_a"]
    pending = _slip(client, h, shop)
    before = _count(dburl, "select count(*) from entries where business_id = %s", shop)
    for _ in range(2):                                     # a second cancel changes nothing
        r = client.post("/api/chat/slip/cancel", json={"business_id": shop, "slip": pending["id"]}, headers=h)
        assert r.json() == {"cancelled": True, "saved": None}
    last = _history(client, h, shop)[-1]
    assert last["pending"]["id"] == pending["id"] and last["cancelled"] is True and last["changed"] is False
    assert all("slipCancelled" not in m for m in _history(client, h, shop))
    assert _count(dburl, "select count(*) from chat_messages where body->>'slipCancelled' = %s", pending["id"]) == 1
    # a page still open elsewhere can't save it
    for lang, words in (("en", "cancelled on another device"), ("hinglish", "doosre device par cancel")):
        r = client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending, "lang": lang}, headers=h)
        assert r.status_code == 409 and words in r.json()["detail"]
    assert _count(dburl, "select count(*) from entries where business_id = %s", shop) == before


def test_cancelling_a_slip_already_saved_elsewhere_says_so(client, world):
    h, shop = _h(world["a"]), world["shop_a"]
    pending = _slip(client, h, shop, "Record 4 bags of Sugar received from Shree Sugar Co.")
    saved = client.post("/api/ledger/confirm", json={"business_id": shop, "pending": pending}, headers=h).json()["entry"]["id"]
    assert client.post("/api/chat/slip/cancel", json={"business_id": shop, "slip": pending["id"]}, headers=h).json() == {"cancelled": False, "saved": saved}
    assert "cancelled" not in _history(client, h, shop)[-1]


def test_only_your_own_slips_and_your_own_shop(client, world):
    shop = world["shop_a"]
    pending = _slip(client, _h(world["a"]), shop, "Record 5 bags of Sugar received from Shree Sugar Co.")
    client.post("/api/chat/slip/cancel", json={"business_id": shop, "slip": pending["id"]}, headers=_h(world["c"]))       # the accountant
    assert "cancelled" not in _history(client, _h(world["a"]), shop)[-1]
    assert client.post("/api/chat/slip/cancel", json={"business_id": shop, "slip": pending["id"]}, headers=_h(world["b"])).status_code in (403, 404)
    assert client.post("/api/chat/slip/cancel", json={"business_id": shop, "slip": pending["id"]}).status_code == 401
