"""A shop's book comes back exactly from a backup: the full demo general store, saved through the app's own
confirm path, backed up, deleted, and restored."""
import importlib.util
import json
from pathlib import Path

import pytest

from tests.test_storage import _as, _user, dburl, psycopg, pytestmark  # noqa: F401

from app.ledger import book as ledger
from app.storage import book_store

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("shop_backup", ROOT / "scripts" / "shop_backup.py")
sb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sb)


def _book(url, shop):
    from psycopg.rows import dict_row
    with psycopg.connect(url, row_factory=dict_row) as c, c.cursor() as cur:
        return book_store.load_book(cur, shop)


@pytest.fixture
def shop(dburl, monkeypatch):  # noqa: F811
    """One shop with items, people, sales, part payments, a return, an expense, a cancelled entry, a statement and a chat."""
    monkeypatch.setenv("LEDGER_SECRET", "x" * 48)
    import uuid
    from psycopg.rows import dict_row
    uid = _user(dburl, f"{uuid.uuid4().hex[:8]}@example.test")
    with _as(dburl, uid) as c:
        bid = c.execute("insert into businesses (owner_id, name) values (%s, 'Backup Shop') returning id::text", (uid,)).fetchone()[0]
        c.commit()
    L = ledger
    steps = [lambda b: L.prepare_add_item(b, "Milk 500 ml", "packs", "40.5", 10), lambda b: L.prepare_add_party(b, "D'Souza \"Bakery\" हींग", "customer", "9876543210"),
             lambda b: L.prepare_add_party(b, "Patel Traders", "supplier"),
             lambda b: L.prepare_sale(b, "Milk 500 ml", "3.25", "D'Souza \"Bakery\" हींग", rate="29.50"),
             lambda b: L.prepare_receive(b, "Milk 500 ml", 12, "Patel Traders", rate="27"),
             lambda b: L.prepare_payment(b, "D'Souza \"Bakery\" हींग", "40.01", "in"),
             lambda b: L.prepare_expense(b, "250", "Tea, food & staff"),
             lambda b: L.prepare_return(b, "sales_return", "D'Souza \"Bakery\" हींग", "Milk 500 ml", "0.25", rate="29.50")]
    with psycopg.connect(dburl, row_factory=dict_row) as c, c.cursor() as cur:
        for make in steps:
            old = book_store.load_book(cur, bid)
            new, entry = L.commit(old, make(L.effective(old)))
            book_store.append_commit(cur, bid, old, new, entry)
        old = book_store.load_book(cur, bid)
        new, entry = L.commit(old, L.prepare_correction(old, "E0007"))
        book_store.append_commit(cur, bid, old, new, entry)
        book_store.save_statement(cur, bid, "bank.csv", "Date,Narration\n01/12/2026,\"SHOP, RENT\"\n")
        cur.execute("insert into chat_messages (business_id, user_id, role, body) values (%s, %s, 'user', %s), (%s, %s, 'assistant', %s)",
                    (bid, uid, json.dumps({"text": "first ₹"}), bid, uid, json.dumps({"text": "second"})))
    return bid, uid


def test_a_deleted_shop_comes_back_exactly(dburl, shop, tmp_path):  # noqa: F811
    bid, uid = shop
    before = _book(dburl, bid)
    assert len(before.log) == 9 and before.adjustments and before.reversals
    file = tmp_path / "shops.backup"
    with psycopg.connect(dburl, autocommit=True) as c:
        sb.write(file, sb.save(c, bid))
        assert file.stat().st_mode & 0o077 == 0                       # readable only by its owner
        with pytest.raises(FileExistsError):
            sb.write(file, {})                                       # never over an older backup
        with pytest.raises(sb.BackupError, match="still in the database"):
            sb.restore(c, sb.read(file), bid)
        c.execute("delete from businesses where id = %s", (bid,))
        assert c.execute("select count(*) from entries where business_id = %s", (bid,)).fetchone()[0] == 0
        done = sb.restore(c, sb.read(file), bid)
        assert done["left_out"] == 0 and done["rows"]["entries"] == 9
        chat = [r[0]["text"] for r in c.execute("select body from chat_messages where business_id = %s order by id", (bid,))]
    assert chat == ["first ₹", "second"]
    after = _book(dburl, bid)
    assert after.model_dump() == before.model_dump()
    assert ledger.balances_summary(ledger.effective(after)) == ledger.balances_summary(ledger.effective(before))
    with _as(dburl, uid) as c:                                       # the owner sees it again, and can carry on
        assert c.execute("select name from businesses where id = %s", (bid,)).fetchone()[0] == "Backup Shop"


def test_restore_for_a_new_sign_in_and_a_broken_file(dburl, shop, tmp_path):  # noqa: F811
    bid, uid = shop
    with psycopg.connect(dburl, autocommit=True) as c:
        b = sb.save(c, bid)
        c.execute("delete from auth.users where id = %s", (uid,))      # the sign-in went, and the shop with it
        with pytest.raises(sb.BackupError, match="sign-in isn't there"):
            sb.restore(c, b, bid)
        new = _user(dburl, f"new-{uid[:6]}@example.test")
        broken = json.loads(json.dumps(b))
        broken["shops"][0]["tables"]["allocations"][0] = broken["shops"][0]["tables"]["allocations"][0].replace("INV-", "NO-")
        with pytest.raises(psycopg.Error):
            sb.restore(c, broken, bid, f"new-{uid[:6]}@example.test")
        assert c.execute("select count(*) from businesses where id = %s", (bid,)).fetchone()[0] == 0      # all or nothing
        sb.restore(c, b, bid, f"NEW-{uid[:6]}@example.test")
        assert c.execute("select role from business_members where business_id = %s and user_id = %s", (bid, new)).fetchone()[0] == "owner"
    bad = tmp_path / "x"
    bad.write_bytes(b"not a backup")
    with pytest.raises(sb.BackupError):
        sb.read(bad)


def test_the_address_is_never_printed(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://u:topsecret@127.0.0.1:1/none")
    assert sb.main(["save", str(tmp_path / "a")]) == 1
    out = capsys.readouterr()
    assert "topsecret" not in out.out + out.err and "127.0.0.1" not in out.out + out.err
