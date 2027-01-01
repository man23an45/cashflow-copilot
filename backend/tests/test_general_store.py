"""The demo general store (demo/general-store): 72 items and 33 people with the names a real shop has, and 100 messages.
Every saved entry, stock count and balance is checked against a count made without the app's code."""
import subprocess
import sys
from pathlib import Path

import pytest

from app.chat.names import Shield, short_forms
from app.ledger.book import Book, Item, LedgerError, Party, _qty

DEMO = Path(__file__).resolve().parents[2] / "demo" / "general-store"


def test_a_month_in_the_demo_shop_adds_up():
    r = subprocess.run([sys.executable, str(DEMO / "rehearse.py")], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert "Everything matches." in r.stdout


def _book():
    items = [("Milk 500 ml", "packs"), ("Sugar (loose)", "kg"), ("Sugar 1 kg pack", "packs"), ("Eggs", "trays"), ("Notebook 200 pages", "pieces")]
    return Book(business="t", items=[Item(sku=f"I{n}", name=a, unit=u, reorder_level=0) for n, (a, u) in enumerate(items)],
                parties=[Party(name="Flat 302", kind="customer"), Party(name="Sharma ji", kind="customer"), Party(name="Sharma Sweets", kind="customer")],
                movements=[], invoices=[], payments=[], log=[])


def test_numbers_inside_a_name_are_hidden_and_come_back():
    s = Shield(_book(), "Sold 2 pieces of Notebook 200 pages to Flat 302 at 50 each")
    assert "200" not in s.text and "302" not in s.text and " 2 pieces" in s.text and "50 each" in s.text
    assert s.open(s.text) == "Sold 2 pieces of Notebook 200 pages to Flat 302 at 50 each"
    assert s.open({"party": [w for w, n in s.names.items() if n == "Flat 302"]}) == {"party": ["Flat 302"]}


def test_plain_names_are_left_as_they_were():
    assert Shield(_book(), "Sharma Sweets paid 500").text == "Sharma Sweets paid 500"


def test_the_real_book_is_never_touched():
    b = _book()
    before = b.model_dump()
    Shield(b, "Flat 302 ko 2 Milk 500 ml diya")
    assert b.model_dump() == before


@pytest.mark.parametrize("name, said", [("Milk 500 ml", "milk"), ("Toffees", "toffee"), ("Sugar 1 kg pack", "sugar"), ("Bread (large)", "bread"),
                                        ("Potato chips Rs 10", "potato chips"), ("Sunflower oil 15 L tin", "sunflower oil")])
def test_short_names(name, said):
    assert said in short_forms(name)


@pytest.mark.parametrize("item, qty, unit, want", [(1, 500, "g", "0.5"), (0, 4, "packet", "4"), (0, 4, "pkts", "4"), (4, 2, "pcs", "2"), (3, 2, "tray", "2")])
def test_units_people_say(item, qty, unit, want):
    assert str(_qty(qty, _book().items[item], unit)) == want


@pytest.mark.parametrize("item, unit", [(3, "pieces"), (1, "pieces"), (0, "kg"), (4, "bottles")])
def test_a_unit_that_means_something_else_is_asked_about(item, unit):
    with pytest.raises(LedgerError, match="counted in"):
        _qty(6, _book().items[item], unit)


# ---- a question back to the owner must reach them (the app shows "I didn't get that" only when `lost`)
@pytest.fixture
def ask(monkeypatch):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    monkeypatch.setenv("LEDGER_SECRET", "test-only-test-only-test-only-test")
    api, book = TestClient(create_app()), {**_book().model_dump(mode="json"), "movements": [{"id": "O1", "date": "2026-12-01", "type": "opening", "sku": "I1", "qty": 50}]}
    return lambda m: api.post("/api/chat", json={"message": m, "book": book, "history": []}).json()


@pytest.mark.parametrize("message, says", [("Sharma ji paid 500 on 31 Feb", "date doesn't exist"), ("Add customer", "name"),
                                           ("Sold 2 kg of Sugar (loose) on credit at 60 each", "Who took it"),
                                           ("Sharma ji ko 500 g Sugar 1 kg pack udhaar", "How many packs")])
def test_a_helpful_question_is_not_marked_lost(ask, message, says):
    r = ask(message)
    assert says in r["reply"] and r["pending"] is None and r["lost"] is False


def test_only_the_general_help_is_lost(ask):
    r = ask("asdf")
    assert r["lost"] is True and r["outcome"] == "not_understood"


def test_something_that_has_not_happened_is_said_back(ask):
    r = ask("kal Sharma ji 5000 dega")
    assert "haven't made an entry" in r["reply"] and r["pending"] is None and r["lost"] is False


def test_udhaar_without_a_verb_is_goods_given(ask):
    for m in ("Sharma ji ko 2 kg Sugar (loose) 60 wali udhaar", "Sharma ji ko 2 kg Sugar (loose) udhaar 60 wali"):
        r = ask(m)
        assert r["reply"] and (r["pending"] or {}).get("action") == "sell_goods", r["reply"]
    assert ask("Sharma ji ko 2 kg Sugar (loose) udhaar?")["pending"] is None


def test_paying_suppliers_has_its_own_line():
    from datetime import date
    from decimal import Decimal
    from app.importers.categoriser import categorise
    from app.models import Transaction
    say = lambda d, a="-100": categorise(Transaction(date=date(2026, 12, 1), description=d, amount=Decimal(a)))  # noqa: E731
    assert say("NEFT MAHAVIR WHOLESALE") == say("UPI FRESH DAIRY AGENCY") == say("DIWALI STOCK PURCHASE") == "Stock & suppliers"
    assert say("SHARMA TRAVEL AGENCY") == "Travel & transport"
    assert say("NEFT PATEL TRADERS", "500") == "Customer receipts"


def test_goods_that_share_a_customers_first_name():
    from app.ledger.book import parties_in_text
    b = _book()
    b.items.append(Item(sku="P", name="Poha", unit="kg", reorder_level=0))
    b.parties.append(Party(name="Poha Point", kind="customer"))
    who = lambda t: [p.name for p in parties_in_text(b, t)]  # noqa: E731
    assert who("Sold 3.5 kg of Poha to Flat 302 on credit at 64 each") == ["Flat 302"]
    assert who("Flat 302 ko 2 kg poha udhaar diya 64 wala") == ["Flat 302"]
    assert who("Sold 2 kg poha for cash at 64 each") == [] == who("Sold 2 kg of Poha for cash at 64 each")
    assert who("Sold 4 kg of Poha to Poha Point on credit at 64 each") == ["Poha Point"]
    assert who("Poha paid 500") == ["Poha Point"]
