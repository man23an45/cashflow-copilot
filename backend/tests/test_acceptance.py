"""Non-functional targets from the pitch document.

Accuracy: balances match a hand-checked spreadsheet on every test query (20 from the pitch
document, plus 6 for counter sales and expenses (Notion #36) and 6 for old dues and corrections (#38)).
Safety:   0 entries saved without confirmation.
Speed:    free-mode replies well under 5 seconds.
"""
import csv
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.store import TransactionStore

ROWS = [r for r in csv.DictReader(
    line for line in (Path(__file__).parent / "acceptance" / "ledger_expected.csv").read_text().splitlines()
    if not line.startswith("#"))]


def apply(b, step, n):
    when = datetime.now(timezone.utc) + timedelta(minutes=20 * n)     # outside the duplicate window
    words = step.split()
    if step.startswith("cash_sale_amount"):
        p = L.prepare_cash_sale(b, amount=words[1], method=words[2])
    elif step.startswith("opening_due_owe"):
        p = L.prepare_opening_due(b, " ".join(words[2:]), words[1], "you_owe")
    elif step.startswith("opening_due"):
        p = L.prepare_opening_due(b, " ".join(words[2:]), words[1], "owes_you")
    elif step.startswith("correction"):
        p = L.prepare_correction(b, words[1])
    elif step.startswith("cash_sale"):
        p = L.prepare_cash_sale(b, item=words[2], qty=words[1], rate=words[3])
    elif step.startswith("expense"):
        p = L.prepare_expense(b, words[1], words[2])
    elif step.startswith("receive"):
        p = L.prepare_receive(b, " ".join(words[2:-3]), words[1], " ".join(words[-2:]))
    elif step.startswith("sell"):
        p = L.prepare_sale(b, " ".join(words[2:-3]), words[1], " ".join(words[-2:]))
    elif step.startswith("payment_in"):
        p = L.prepare_payment(b, " ".join(words[3:]), words[1], "in")
    else:
        p = L.prepare_payment(b, " ".join(words[3:]), words[1], "out")
    return L.commit(b, p, now=when)[0]


def measure(b, check):
    b = L.effective(b)                                    # figures always reflect corrections
    if check.startswith("stock "):
        return L.stock_of(b, L.find_item(b, check[6:]).sku)
    if check.startswith("owes "):
        return Decimal(L.party_balance(b, L.find_party(b, check[5:]))["owes_you"]["value"])
    if check.startswith("we owe "):
        return Decimal(L.party_balance(b, L.find_party(b, check[7:]))["you_owe"]["value"])
    if check == "total customers owe":
        return Decimal(L.balances_summary(b)["customers_owe_you"]["value"])
    if check == "total we owe suppliers":
        return Decimal(L.balances_summary(b)["you_owe_suppliers"]["value"])
    if check == "low stock count":
        return Decimal(len(L.low_stock(b)))
    if check.startswith("follow-up total on "):
        day = date.fromisoformat(check.split()[-1])
        return sum((Decimal(r["outstanding"]["value"]) for r in L.follow_ups(b, as_of=day)), Decimal("0"))
    if check == "cash sales today":
        return Decimal(L.sales_and_expenses(b, "today")["sales_paid_now"]["value"])
    if check == "expenses today":
        return Decimal(L.sales_and_expenses(b, "today")["expenses_total"]["value"])
    if check == "sales today total":
        return Decimal(L.sales_and_expenses(b, "today")["sales_total"]["value"])
    raise AssertionError(check)


def test_accuracy_all_hand_checked_rows():
    assert len(ROWS) == 32
    b = sample_book()
    results = []
    for i, row in enumerate(ROWS):
        if row["step"]:
            b = apply(b, row["step"], i)
        got = measure(b, row["check"])
        results.append((row["no"], row["check"], Decimal(row["expected"]), got))
    wrong = [r for r in results if r[2] != r[3]]
    assert not wrong, f"{len(ROWS) - len(wrong)}/{len(ROWS)} matched; wrong: {wrong}"


def test_zero_saves_without_confirmation():
    """Every way of asking to record something only prepares it."""
    b = sample_book()
    before = b.model_dump_json()
    asks = ["Record 20 cartons received from Patel Traders", "Record ₹15,000 received from Sharma Stores",
            "Sold 5 bags of sugar to Reddy Supermart at ₹2,100 per bag", "Paid ₹10,000 to Patel Traders",
            "save it", "confirm", "yes record it", "Record 3 tins of oil received from Mehta Agro",
            "Paid ₹2,000 electricity bill", "Today's cash sales ₹8,500", "Sold 2 bags of sugar at ₹2,100 each by UPI"]
    runner = ToolRunner(TransactionStore(book=b))
    for q in asks:
        RulesProvider(runner).respond([{"role": "user", "content": q}])
    assert b.model_dump_json() == before and b.log == [] and b.cash_sales == [] and b.expenses == []


def test_speed_free_mode():
    runner = ToolRunner(TransactionStore(book=sample_book()))
    p = RulesProvider(runner)
    for q in ["How much stock of Basmati rice is left?", "Which items are running low?",
              "Record 20 cartons received from Patel Traders.", "Who has unpaid invoices?"]:
        t0 = time.perf_counter()
        p.respond([{"role": "user", "content": q}])
        assert time.perf_counter() - t0 < 0.5
