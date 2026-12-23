"""Shop setup from the chat (Notion #40): a brand-new, empty shop adds its items with
the stock in hand, then customers/suppliers and old dues, all through Confirm slips."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.overview import build_overview
from app.store import TransactionStore

NOW = datetime.now(timezone.utc)


def ask(book, q):
    runner = ToolRunner(TransactionStore(book=book))
    reply = RulesProvider(runner).respond([{"role": "user", "content": q}])
    return reply, runner.pending


def save(book, p, n=1):
    return L.commit(book, p, now=NOW + timedelta(minutes=20 * n))[0]


@pytest.mark.parametrize("q, name, unit, qty, reorder, note", [
    ("Add item Jaggery, 30 kg bags, 14 in stock, reorder at 10", "Jaggery", "bags", "14", "10", "30 kg each"),
    ("New item Maggi noodles: cartons, 20 in stock", "Maggi noodles", "cartons", "20", "0", ""),
    ("Add Parle-G biscuits as a new item, 30 boxes in stock, reorder at 10", "Parle-G biscuits", "boxes", "30", "10", ""),
    ("naya item Surf Excel 24 packets hai", "Surf Excel", "packets", "24", "0", ""),
])
def test_add_item_slip(q, name, unit, qty, reorder, note):
    _, p = ask(L.Book(business="Anita Stores"), q)
    assert p is not None and p.action == "add_item", q
    d = p.data
    assert (d["name"], d["unit"], Decimal(d["qty"]), Decimal(d["reorder"]), d["unit_note"]) == \
        (name, unit, Decimal(qty), Decimal(reorder), note)


def test_add_item_asks_for_unit_and_refuses_duplicates():
    r, p = ask(L.Book(), "Add item Rin soap")
    assert p is None and "What do you count Rin soap in" in r.text
    r, p = ask(sample_book(), "Add item Sugar, bags")
    assert p is None and "already have Sugar" in r.text


def test_empty_shop_set_up_end_to_end():
    b = L.Book(business="Anita Stores")
    assert build_overview(b, [])["counts"] == {"items": 0, "parties": 0, "invoices": 0, "entries": 0}
    steps = ["Add item Jaggery, 30 kg bags, 14 in stock, reorder at 10",
             "Add customer Sharma Stores 98765 43210",
             "Sharma Stores owes me ₹12,000 from before",
             "Sold 4 bags of jaggery to Sharma Stores at ₹1,500 each",
             "Sharma ne 5000 diye"]
    for n, q in enumerate(steps, 1):
        _, p = ask(b, q)
        assert p is not None, q
        b = save(b, p, n)
    v = L.effective(b)
    assert L.stock_of(v, "JAGGERY") == 10                                       # 14 opening - 4 sold
    owed = L.party_balance(v, L.find_party(v, "Sharma Stores"))["owes_you"]["value"]
    assert owed == "13000.00"                                                   # 12,000 + 6,000 - 5,000
    assert L.low_stock(v) == []                                                 # 10 is not below 10
    r, _ = ask(b, "kitna jaggery bacha hai")
    assert "10 bags" in r.text
    assert build_overview(b, [])["counts"]["items"] == 1


def test_cancel_add_item_only_while_unused():
    b = save(L.Book(), L.prepare_add_item(L.Book(), "Jaggery", "bags", 14, 10), 1)
    p = L.prepare_correction(b, "E0001")
    assert "Removes from your items: Jaggery" in p.lines
    b2 = save(b, L.prepare_cash_sale(b, item="jaggery", qty=2, rate=1500), 2)
    with pytest.raises(L.LedgerError, match="already has stock entries"):
        L.prepare_correction(b2, "E0001")


def test_unit_words_normalised():
    assert L.prepare_add_item(L.Book(), "Oil", "tin", 3).data["unit"] == "tins"
    assert L.prepare_add_item(L.Book(), "Rice", "kgs", 3).data["unit"] == "kg"
    with pytest.raises(L.LedgerError):
        L.prepare_add_item(L.Book(), "Oil", "", 3)
