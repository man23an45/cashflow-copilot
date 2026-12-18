"""Counter (cash/UPI) sales and shop expenses: Notion #36.

Every one of these only prepares a slip; saving still needs Confirm. Figures are
checked by hand in the comments.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.store import TransactionStore


@pytest.fixture
def book():
    return sample_book()


def ask(book, q):
    runner = ToolRunner(TransactionStore(book=book))
    reply = RulesProvider(runner).respond([{"role": "user", "content": q}])
    return reply, runner.pending


# ---- recording expenses --------------------------------------------------------------
@pytest.mark.parametrize("q, amount, category, method", [
    ("Paid ₹2,000 electricity bill", "2000.00", "Electricity & utilities", "cash"),
    ("Rent 15000 diya", "15000.00", "Rent", "cash"),
    ("Spent 450 on chai for staff", "450.00", "Tea, food & staff", "cash"),
    ("Paid ₹1,200 tempo bhada by UPI", "1200.00", "Transport & delivery", "upi"),
    ("Helper salary ₹9,000 paid by bank transfer", "9000.00", "Salaries & wages", "bank"),
    ("Spent ₹300 on packing bags", "300.00", "Shop supplies & packing", "cash"),
])
def test_expenses_make_an_expense_slip(book, q, amount, category, method):
    r, p = ask(book, q)
    assert p is not None and p.action == "expense", r.text
    assert p.data["amount"] == amount and p.data["category"] == category and p.data["paid_from"] == method


def test_supplier_payment_is_still_a_payment_not_an_expense(book):
    _, p = ask(book, "Paid Patel Traders ₹12,000")
    assert p.action == "payment_out"


def test_stock_spending_still_asks_which_items(book):
    r, p = ask(book, "Spent ₹12,000 on stock")
    assert p is None and "Which items" in r.text


# ---- recording counter sales ---------------------------------------------------------
def test_counter_total_without_items(book):
    _, p = ask(book, "Today's cash sales ₹8,500")
    assert p.action == "cash_sale" and p.data["amount"] == "8500.00" and p.data["method"] == "cash"
    assert "sku" not in p.data


def test_hinglish_counter_total_by_upi(book):
    _, p = ask(book, "aaj 8500 ki bikri hui UPI se")
    assert p.action == "cash_sale" and p.data["amount"] == "8500.00" and p.data["method"] == "upi"


def test_item_sale_paid_now_lowers_stock_and_records_money(book):
    r, p = ask(book, "Sold 2 bags of sugar at ₹2,100 each by UPI")
    assert p.action == "cash_sale" and p.data["sku"] == "SUGAR" and p.data["qty"] == "2"
    assert p.data["amount"] == "4200.00" and p.data["method"] == "upi"            # 2 × 2,100
    assert "14 → 12 bags" in r.text


def test_item_sale_with_total_for_walk_in(book):
    _, p = ask(book, "Sold 2 bags of sugar for ₹4,200")
    assert p.action == "cash_sale" and p.data["amount"] == "4200.00"


def test_sale_to_customer_at_rate_stays_on_credit(book):
    _, p = ask(book, "Sold 5 tins of oil to Sharma Stores for ₹2,300 each")
    assert p.action == "sell_goods" and p.data["rate"] == "2300.00"


def test_sale_to_customer_paid_by_upi_is_a_cash_sale(book):
    _, p = ask(book, "Sold 5 tins of oil to Sharma Stores for ₹2,300 each, paid by UPI")
    assert p.action == "cash_sale" and p.data["customer"] == "Sharma Stores" and p.data["amount"] == "11500.00"


def test_cash_sale_cannot_exceed_stock(book):
    with pytest.raises(L.LedgerError, match="Only 14 bags"):
        L.prepare_cash_sale(book, item="sugar", qty=20, rate=2100)


def test_cash_sale_with_item_needs_a_price(book):
    with pytest.raises(L.LedgerError, match="How much did you get"):
        L.prepare_cash_sale(book, item="sugar", qty=2)


@pytest.mark.parametrize("q", ["Can I afford to spend ₹15,000 on rent?", "Should I pay ₹2,000 electricity now?",
                               "What if I sell ₹8,500 today?"])
def test_hypotheticals_never_make_these_slips(book, q):
    _, p = ask(book, q)
    assert p is None


# ---- committing and reading back -----------------------------------------------------
def _save(book, p, n):
    from datetime import datetime, timezone
    return L.commit(book, p, now=datetime.now(timezone.utc) + timedelta(minutes=20 * n))[0]


def test_commit_and_period_totals(book):
    today = date.today()
    b = _save(book, L.prepare_cash_sale(book, item="sugar", qty=2, rate=2100, method="upi"), 1)
    b = _save(b, L.prepare_cash_sale(b, amount=3500), 2)
    b = _save(b, L.prepare_expense(b, 2000, "electricity"), 3)
    b = _save(b, L.prepare_expense(b, 450, "chai"), 4)
    assert L.stock_of(b, "SUGAR") == 12                                      # 14 - 2
    out = L.sales_and_expenses(b, "today", today=today)
    assert out["sales_paid_now"]["value"] == "7700.00"                       # 4,200 + 3,500
    assert out["paid_by_method"] == {"cash": {"value": "3500.00", "display": "₹3,500.00"},
                                     "upi": {"value": "4200.00", "display": "₹4,200.00"}}
    assert out["expenses_total"]["value"] == "2450.00"                       # 2,000 + 450
    assert [r["category"] for r in out["expenses_by_category"]] == ["Electricity & utilities", "Tea, food & staff"]
    assert L.sales_and_expenses(b, "yesterday", today=today)["sales_total"]["value"] == "0.00"
    assert [e.action for e in b.log] == ["cash_sale", "cash_sale", "expense", "expense"]


def test_duplicate_expense_within_ten_minutes_is_refused(book):
    from datetime import datetime, timezone
    p1 = L.prepare_expense(book, 2000, "electricity")
    b, _ = L.commit(book, p1)
    p2 = L.prepare_expense(b, 2000, "electricity")
    with pytest.raises(L.LedgerError, match="duplicate"):
        L.commit(b, p2, now=datetime.now(timezone.utc) + timedelta(minutes=2))


def test_sales_question_answers_from_the_book(book):
    b = _save(book, L.prepare_cash_sale(book, amount=3500, method="upi"), 1)
    b = _save(b, L.prepare_expense(b, 2000, "electricity"), 2)
    r, p = ask(b, "How much did I sell today?")
    assert p is None and "₹3,500.00" in r.text and "UPI ₹3,500.00" in r.text
    r, _ = ask(b, "What were my expenses today?")
    assert "₹2,000.00" in r.text and "Electricity & utilities" in r.text


def test_sales_question_with_nothing_recorded(book):
    r, _ = ask(book, "How much did I sell today?")
    assert "Nothing recorded today" in r.text


def test_ai_tool_prepares_expense_and_cash_sale(book):
    runner = ToolRunner(TransactionStore(book=book))
    out = runner.prepare_entry("expense", amount=1200, category="tempo bhada", method="upi")
    assert out["status"] == "waiting_for_confirmation" and runner.pending.data["category"] == "Transport & delivery"
    out = runner.prepare_entry("cash_sale", item="Sugar", quantity=2, rate=2100, method="cash")
    assert runner.pending.data["amount"] == "4200.00"
    assert book.log == [] and book.expenses == [] and book.cash_sales == []          # nothing saved
    names = [t["name"] for t in runner.schemas]
    assert "get_sales_and_expenses" in names
    enum = next(t for t in runner.schemas if t["name"] == "prepare_entry")["input_schema"]["properties"]["action"]["enum"]
    assert {"cash_sale", "expense"} <= set(enum)
