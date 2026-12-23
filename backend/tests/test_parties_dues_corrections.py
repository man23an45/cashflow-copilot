"""New customers/suppliers, money owed from before, and corrections (Notion #38).

A correction never edits or deletes: it appends a reversal and every figure is
worked out without the cancelled entry. Figures checked by hand in comments.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.overview import build_overview, build_records
from app.store import TransactionStore

NOW = datetime.now(timezone.utc)


@pytest.fixture
def book():
    return sample_book()


def ask(book, q):
    runner = ToolRunner(TransactionStore(book=book))
    reply = RulesProvider(runner).respond([{"role": "user", "content": q}])
    return reply, runner.pending


def save(book, p, n=1):
    return L.commit(book, p, now=NOW + timedelta(minutes=20 * n))[0]


# ---- understanding ---------------------------------------------------------------------
@pytest.mark.parametrize("q, party, amount, kind, new", [
    ("Ramesh owes me 8,000", "Ramesh", "8000.00", "customer", True),
    ("Add ₹8,000 old dues for Ramesh", "Ramesh", "8000.00", "customer", True),
    ("Ramesh se 8000 lene hain", "Ramesh", "8000.00", "customer", True),
    ("I owe Patel Traders 12,000", "Patel Traders", "12000.00", "supplier", False),
    ("Patel Traders ka 12000 dena hai", "Patel Traders", "12000.00", "supplier", False),
    ("Add ₹5,000 old dues for Sharma Stores", "Sharma Stores", "5000.00", "customer", False),
])
def test_old_dues_make_a_slip(book, q, party, amount, kind, new):
    _, p = ask(book, q)
    assert p is not None and p.action == "opening_due", q
    assert (p.data["party"], p.data["amount"], p.data["kind"], p.data["new_party"]) == (party, amount, kind, new)


def test_known_customer_claim_is_checked_not_added(book):
    r, p = ask(book, "Sharma owes me 8000")
    assert p is None and "₹36,000.00" in r.text and "Add ₹8,000.00 old dues for Sharma Stores" in r.text


@pytest.mark.parametrize("q, name, kind, phone", [
    ("Add customer Ramesh Kumar 98765 43210", "Ramesh Kumar", "customer", "9876543210"),
    ("New supplier Shree Ganesh Traders, phone 9876543210", "Shree Ganesh Traders", "supplier", "9876543210"),
    ("add new customer anita general store", "Anita General Store", "customer", ""),
])
def test_add_party_slip(book, q, name, kind, phone):
    _, p = ask(book, q)
    assert p.action == "add_party" and p.data == {**p.data, "name": name, "kind": kind, "phone": phone}


def test_add_existing_party_is_refused(book):
    r, p = ask(book, "Add customer Sharma Stores")
    assert p is None and "already have Sharma Stores" in r.text


def test_bad_phone_is_refused(book):
    with pytest.raises(L.LedgerError, match="10-digit"):
        L.prepare_add_party(book, "Ramesh", "customer", "12345")


def test_unknown_supplier_points_to_adding_them(book):
    r, p = ask(book, "Received 20 bags of sugar from Gupta Traders at ₹1,800 each")
    assert p is None and "Add supplier Gupta Traders" in r.text


@pytest.mark.parametrize("q", ["cancel E0001", "undo the last entry", "galti ho gayi, last entry hatao",
                               "E0001 galat hai, hata do"])
def test_correction_requests(book, q):
    b = save(book, L.prepare_cash_sale(book, item="sugar", qty=2, rate=2100))
    _, p = ask(b, q)
    assert p is not None and p.action == "correction" and p.data["reverses"] == "E0001"


def test_asking_about_corrections_explains_and_makes_no_slip(book):
    b = save(book, L.prepare_cash_sale(book, item="sugar", qty=2, rate=2100))
    r, p = ask(b, "Can I undo E0001?")
    assert p is None and "Cancel E0003" in r.text


# ---- what saving does -----------------------------------------------------------------
def test_old_dues_for_new_customer_then_payment(book):
    b = save(book, L.prepare_opening_due(book, "Ramesh", 8000), 1)
    assert [p.name for p in b.parties if p.added_by == "E0001"] == ["Ramesh"]
    assert L.balances_summary(b)["customers_owe_you"]["value"] == "103500.00"      # 95,500 + 8,000
    b = save(b, L.prepare_payment(b, "Ramesh", 3000, "in"), 2)
    assert L.party_balance(b, L.find_party(b, "Ramesh"))["owes_you"]["value"] == "5000.00"   # 8,000 - 3,000
    assert L.stock_of(b, "SUGAR") == 14                                             # stock untouched


def test_supplier_old_dues(book):
    b = save(book, L.prepare_opening_due(book, "Mehta Agro", 5000, "you_owe"))
    assert L.party_balance(b, L.find_party(b, "Mehta Agro"))["you_owe"]["value"] == "5000.00"


def test_correction_restores_stock_and_sales(book):
    b = save(book, L.prepare_cash_sale(book, item="sugar", qty=2, rate=2100, method="upi"), 1)
    assert L.stock_of(b, "SUGAR") == 12
    p = L.prepare_correction(b, "E0001", "typed wrong")
    assert "Sugar stock after saving: 12 → 14 bags" in p.lines
    b = save(b, p, 2)
    v = L.effective(b)
    assert L.stock_of(v, "SUGAR") == 14
    assert L.sales_and_expenses(v)["sales_total"]["value"] == "0.00"
    assert len(b.log) == 2 and b.cash_sales[0].id == "E0001"                       # nothing deleted
    assert L.reversed_by(b) == {"E0001": "E0002"}


def test_correction_of_old_dues_removes_new_party(book):
    b = save(book, L.prepare_opening_due(book, "Ramesh", 8000), 1)
    b = save(b, L.prepare_correction(b, "E0001"), 2)
    v = L.effective(b)
    assert all(p.name != "Ramesh" for p in v.parties)
    assert L.balances_summary(v)["customers_owe_you"]["value"] == "95500.00"


def test_cannot_cancel_twice_or_cancel_a_correction(book):
    b = save(book, L.prepare_expense(book, 2000, "electricity"), 1)
    b = save(b, L.prepare_correction(b, "E0001"), 2)
    with pytest.raises(L.LedgerError, match="already cancelled"):
        L.prepare_correction(b, "E0001")
    with pytest.raises(L.LedgerError, match="itself a correction"):
        L.prepare_correction(b, "E0002")


def test_cannot_cancel_invoice_with_payment_applied(book):
    b = save(book, L.prepare_opening_due(book, "Ramesh", 8000), 1)
    b = save(b, L.prepare_payment(b, "Ramesh", 3000, "in"), 2)
    with pytest.raises(L.LedgerError, match="Cancel that payment first"):
        L.prepare_correction(b, "E0001")


def test_cannot_cancel_goods_received_that_were_already_sold(book):
    b = save(book, L.prepare_receive(book, "sugar", 10, "Shree Sugar Co"), 1)     # 14 + 10 = 24
    b = save(b, L.prepare_cash_sale(b, item="sugar", qty=20, rate=2100), 2)        # 24 - 20 = 4
    with pytest.raises(L.LedgerError, match="below zero"):
        L.prepare_correction(b, "E0001")                                           # 4 - 10 < 0


def test_sale_check_uses_corrected_stock(book):
    b = save(book, L.prepare_receive(book, "sugar", 10, "Shree Sugar Co"), 1)     # 24
    b = save(b, L.prepare_correction(b, "E0001"), 2)                               # back to 14
    with pytest.raises(L.LedgerError, match="Only 14 bags"):
        L.prepare_cash_sale(L.effective(b), item="sugar", qty=20, rate=2100)


def test_overview_and_records_mark_cancelled_entries(book):
    b = save(book, L.prepare_expense(book, 2000, "electricity"), 1)
    b = save(b, L.prepare_correction(b, "E0001"), 2)
    o = build_overview(b, [])
    assert o["today"]["expenses_total"]["value"] == "0.00"
    marks = {e["id"]: e["reversed_by"] for e in o["recent_entries"]}
    assert marks == {"E0002": None, "E0001": "E0002"}
    r = build_records(b, TransactionStore(book=b))
    assert {e["id"]: e["reversed_by"] for e in r["entries"]}["E0001"] == "E0002"


def test_ai_tool_paths(book):
    runner = ToolRunner(TransactionStore(book=book))
    runner.prepare_entry("opening_due", party="Ramesh", amount=8000)
    assert runner.pending.action == "opening_due"
    runner.prepare_entry("add_party", party="Anita Stores", kind="customer", phone="9876543210")
    assert runner.pending.data["phone"] == "9876543210"
    b = save(book, L.prepare_expense(book, 450, "tea"))
    runner = ToolRunner(TransactionStore(book=b))
    runner.prepare_entry("correction")                                              # no number: last entry
    assert runner.pending.data["reverses"] == "E0001"


def test_old_dues_are_not_counted_as_sales(book):
    """Found by the full-journey check: opening balances showed up as today's sales on credit."""
    b = save(book, L.prepare_opening_due(book, "Ramesh", 8000), 1)
    b = save(b, L.prepare_cash_sale(b, amount=3500), 2)
    out = L.sales_and_expenses(b, "today")
    assert out["sales_on_credit"]["value"] == "0.00" and out["sales_total"]["value"] == "3500.00"
    assert L.balances_summary(b)["customers_owe_you"]["value"] == "103500.00"     # still owed: 95,500 + 8,000
