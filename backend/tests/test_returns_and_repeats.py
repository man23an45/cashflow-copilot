"""Returns, damaged goods, home use, and saving the same entry twice on purpose (31 Dec 2026).

The sample shop: Sharma Stores owes ₹36,000 (INV-104), Patel Traders is owed ₹34,000 (BILL-201 first),
14 bags of Sugar (50 kg each), 32 cartons of Basmati rice, 13 tins of Sunflower oil.
"""
import csv
import io
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app import exporters
from app.api.main import create_app
from app.chat.hinglish import normalise
from app.chat.hinglish_out import to_hinglish
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.overview import build_insights, build_overview, build_records
from app.store import TransactionStore


@pytest.fixture
def book():
    return sample_book()


def ask(book, q):
    run = ToolRunner(TransactionStore(book=book))
    return RulesProvider(run).respond([{"role": "user", "content": normalise(q)}]).text, run.pending


def save(book, q):
    text, p = ask(book, q)
    assert p is not None, text
    return L.commit(book, p)[0]


def owed(book, name):
    return L._owed(L.effective(book), L.find_party(book, name))


# ---- a customer brings goods back ------------------------------------------------------------
@pytest.mark.parametrize("q", ["Sharma returned 2 bags of sugar at 2100 each", "Sharma ne 2 bori cheeni wapas ki 2100 ke rate se",
                               "शर्मा ने 2 बोरी चीनी वापस की 2100 के रेट से"])
def test_a_return_comes_off_the_dues_and_goes_back_in_stock(book, q):
    b = save(book, q)
    assert owed(b, "Sharma Stores") == D("31800.00")            # 36,000 − 2 × 2,100
    assert L.stock_of(b, L.find_item(b, "Sugar").sku) == 16       # 14 + 2
    assert b.payments == book.payments                            # nobody paid anything
    inv = next(r for r in L.open_invoices(b, party="Sharma Stores") if r["invoice"] == "INV-104")
    was = next(r for r in L.open_invoices(book, party="Sharma Stores") if r["invoice"] == "INV-104")
    assert inv["paid"] == was["paid"] and inv["returned"]["value"] == "4200.00"


@pytest.mark.parametrize("q", ["Sharma returned 2 bags of sugar, refund 4200 cash", "Sharma ne 2 bori cheeni wapas ki, 4200 cash wapas diye"])
def test_a_refund_leaves_the_dues_alone(book, q):
    b = save(book, q)
    a = b.adjustments[-1]
    assert (a.amount, a.method, a.allocations) == (D("4200.00"), "cash", []) and owed(b, "Sharma Stores") == D("36000.00")
    assert L.stock_of(b, a.sku) == 16


def test_damaged_returns_do_not_go_back_in_stock(book):
    b = save(book, "Sharma returned 2 damaged bags of sugar at 2100 each")
    assert L.stock_of(b, b.adjustments[-1].sku) == 14 and owed(b, "Sharma Stores") == D("31800.00")


def test_a_return_with_no_money(book):
    b = save(book, "Sharma returned 2 bags of sugar, no money")
    assert b.adjustments[-1].amount is None and L.stock_of(b, b.adjustments[-1].sku) == 16


def test_the_last_price_is_offered_never_assumed(book):
    b = save(book, "Sold 5 bags of sugar to Gupta Kirana at 2100 each")
    text, p = ask(b, "Gupta Kirana returned 1 bag of sugar")
    assert p is None and "₹2,100.00 each" in text


@pytest.mark.parametrize("q, says", [
    ("Sharma returned 2 bags sugar 4200", "price for each, or the total"),
    ("Sharma returned 90 bags of sugar at 2100 each", "less than the ₹1,89,000.00"),
    ("Customer returned 1 bag of sugar for 2000", "Did you give the money back"),
    ("Returned 2 bags of sugar", "Who returned it"),
    ("Returned 3 bags of sugar to Sharma at 1800 each", "is a customer, not a supplier"),
    ("Returned 200 bags of sugar to Patel Traders at 1800 each", "Only 14 bags"),
    ("Gupta Traders returned 2 bags of sugar at 2100 each", "couldn't find a customer"),
    ("Sharma returned 2 bags of sugar and 3 tins of oil at 500", "one item at a time"),
    ("Sharma returned 5000", "money or goods"),
    ("Sharma will return 2 bags of sugar tomorrow", "still to come"),
    ("Sharma did not return 2 bags of sugar", "hasn't happened"),
    ("Received 20 bags sugar from Patel Traders, 2 damaged", "in two steps"),
    ("3 tins of mustard oil damaged", "called “mustard oil”"), ("sold mustard oil 2 tins at 500 each", "called “mustard oil”"),
    ("took 2000 from the counter", "for home, or for the shop"), ("Bought 2 bags sugar for home", "out of your stock"),
])
def test_asks_when_it_is_not_clear(book, q, says):
    text, p = ask(book, q)
    assert p is None and says in text, text
    assert to_hinglish(text) != text                              # and can ask in Hinglish


def test_money_given_back_by_a_customer_is_not_a_refund_to_them(book):
    _, p = ask(book, "Sharma ne 5000 wapas kiye")
    assert p.action == "payment_in"
    _, p = ask(book, "Sharma ko 500 wapas diye")
    assert p.action == "sales_return" and p.data["method"] == "cash"


# ---- goods sent back to a supplier --------------------------------------------------------------
def test_goods_sent_back_reduce_what_you_owe(book):
    b = save(book, "Patel Traders ko 3 cartons basmati wapas bheje 2400 ke rate se")
    assert owed(b, "Patel Traders") == D("26800.00")               # 34,000 − 3 × 2,400
    assert L.stock_of(b, L.find_item(b, "Basmati rice").sku) == 29


# ---- damaged goods, and things taken home --------------------------------------------------------
def test_loss_moves_stock_only(book):
    b = save(book, "2 bori cheeni kharab ho gayi")
    before, after = (L.sales_and_expenses(x, "today") for x in (book, b))
    assert L.stock_of(b, b.adjustments[-1].sku) == 12 and before == after


def test_a_few_kilos_from_a_big_bag(book):
    b = save(book, "ghar ke liye 2 kg cheeni nikali")
    assert b.adjustments[-1].qty == D("0.04") and b.adjustments[-1].kind == "own_use"     # 2 of 50 kg


def test_money_for_home_is_not_an_expense(book):
    b = save(book, "galle se 2000 ghar ke liye nikale")
    day = L.sales_and_expenses(b, "today")
    assert day["expenses_total"]["value"] == "0.00" and day["taken_home"]["value"] == "2000.00"
    assert "Taken for home, not counted as an expense: ₹2,000.00" in ask(b, "What were my expenses today?")[0]


# ---- figures, corrections, exports ------------------------------------------------------------------
def test_returns_are_shown_beside_sales(book):
    b = save(save(book, "Sold 5 bags of sugar to Gupta Kirana at 2100 each"), "Gupta Kirana returned 1 bag of sugar at 2100 each")
    day = build_overview(b, [])["today"]
    assert (day["sales_total"]["value"], day["returned_total"]["value"], day["sales_after_returns"]["value"]) == \
        ("10500.00", "2100.00", "8400.00")
    top = next(i for i in build_insights(b, [])["top_items"] if i["item"] == "Sugar")
    assert D(top["sold_30d"]) == next((D(i["sold_30d"]) for i in build_insights(book, [])["top_items"] if i["item"] == "Sugar"), D(0)) + 4
    sugar = next(s for s in build_records(b, TransactionStore(book=b))["stock"] if s["item"] == "Sugar")
    assert sugar["quantity"] == "10" and sugar["last_movement"]["type"] == "returned by"


def test_a_return_can_be_cancelled_and_protects_its_sale(book):
    b = save(book, "Sold 5 bags of sugar to Gupta Kirana at 2100 each")
    sale, was = b.log[-1].id, owed(book, "Gupta Kirana")
    p = L.prepare_return(L.effective(b), "sales_return", "Gupta Kirana", "Sugar", 1, "bag", 2100)
    # dues are settled oldest first, so aim at the new sale on purpose
    p.data["allocations"] = [{"invoice": f"INV-{sale}", "amount": "2100.00"}]
    p.signature = L._sign(p)
    b, e = L.commit(b, p)
    with pytest.raises(L.LedgerError, match="Cancel that return first"):
        L.prepare_correction(b, sale)
    b = L.commit(b, L.prepare_correction(b, e.id))[0]
    assert owed(b, "Gupta Kirana") == was + D("10500.00") and L.stock_of(L.effective(b), p.data["sku"]) == 9
    L.prepare_correction(b, sale)                                    # free to cancel now


def test_undo_the_last_return(book):
    b = save(book, "Sharma returned 2 bags of sugar at 2100 each")
    _, p = ask(b, "undo the last return")
    assert p.action == "correction" and p.data["reverses"] == b.log[-1].id


def test_exports_carry_returns_and_home_money(book):
    b = book
    for q in ("Sharma returned 2 bags of sugar at 2100 each", "Customer returned 1 bag of sugar, refund 2000 by UPI",
              "Returned 3 cartons of basmati to Patel Traders at 2400 each", "Took 2000 from galla for home", "2 bags sugar damaged"):
        b = save(b, q)
    z = lambda x: {n: zipfile.ZipFile(io.BytesIO(x[1])).read(n).decode() for n in zipfile.ZipFile(io.BytesIO(x[1])).namelist()}  # noqa: E731
    today = date.fromisoformat(b.adjustments[-1].date.isoformat())
    t = z(exporters.tally(b, today, today))
    assert all(f'VCHTYPE="{k}"' in t["vouchers.xml"] for k in ("Credit Note", "Debit Note")) and "Drawings" in t["masters.xml"]
    assert "Stock-only entries left out: 1" in t["README.txt"]
    for v in t["vouchers.xml"].split("<VOUCHER ")[1:]:                  # every voucher balances
        amounts = [D(a.split("</AMOUNT>")[0]) for a in v.split("<AMOUNT>")[1:]]
        assert sum(amounts) == 0
    f = z(exporters.zoho(b, today, today))
    rows = lambda n: list(csv.DictReader(io.StringIO(f[n])))  # noqa: E731
    assert [D(r["Quantity"]) * D(r["Item Price"]) for r in rows("credit_notes.csv")] == [D("4200"), D("2000")]
    assert rows("credit_notes.csv")[0]["Invoice Number"] == "INV-104" and len(rows("vendor_credits.csv")) == 1
    j = rows("journals.csv")
    assert sum(D(r["Debit"] or 0) for r in j) == sum(D(r["Credit"] or 0) for r in j) == D("2000")


def test_old_guest_books_without_adjustments_still_open(book):
    raw = book.model_dump(mode="json")
    del raw["adjustments"]
    assert L.Book.model_validate(raw).adjustments == []


# ---- the same sale twice within ten minutes ------------------------------------------------------------
def _twice(book, q="Sold 2 bags of sugar at 2100 each cash"):
    now = datetime.now(timezone.utc)
    b, first = L.commit(book, ask(book, q)[1], now=now)
    return b, first, ask(b, q)[1], now + timedelta(minutes=3)


def test_an_identical_sale_is_saved_only_after_a_second_yes(book):
    b, first, p, now = _twice(book)
    with pytest.raises(L.DuplicateEntry) as e:
        L.commit(b, p, now=now)
    assert e.value.entry_id == first.id and "Not saved yet" in str(e.value)
    b2, second = L.commit(b, p, now=now, again=first.id)
    assert len(b2.cash_sales) == 2 and L.stock_of(b2, p.data["sku"]) == 10
    with pytest.raises(L.LedgerError, match="Already saved"):            # the same slip still saves once only
        L.commit(b2, p, now=now, again=first.id)
    third = ask(b2, "Sold 2 bags of sugar at 2100 each cash")[1]
    with pytest.raises(L.DuplicateEntry) as e:                            # a third one asks again
        L.commit(b2, third, now=now, again=first.id)
    assert e.value.entry_id == second.id


def test_the_second_yes_still_checks_the_stock(book):
    b = L.commit(book, ask(book, "Sold 8 bags of sugar at 2100 each cash")[1])[0]
    slip = L.prepare_cash_sale(book, None, "Sugar", 8, "bags", 2100)       # prepared before the first was saved
    with pytest.raises(L.LedgerError, match="Not enough stock"):
        L.commit(b, slip, again=b.log[-1].id)


def test_the_app_is_told_which_entry_matched():
    c = TestClient(create_app())
    book = sample_book().model_dump(mode="json")
    say = lambda b: c.post("/api/chat", json={"message": "Sold ₹4,500 cash", "book": b, "statements": []}).json()["pending"]  # noqa: E731
    one = c.post("/api/ledger/confirm", json={"book": book, "pending": say(book)}).json()
    p = say(one["book"])
    r = c.post("/api/ledger/confirm", json={"book": one["book"], "pending": p, "lang": "hinglish"})
    assert r.status_code == 409 and r.json()["duplicate_of"] == one["entry"]["id"] and "sach mein do baar" in r.json()["detail"]
    r = c.post("/api/ledger/confirm", json={"book": one["book"], "pending": p, "again": one["entry"]["id"]})
    assert r.status_code == 200 and len(r.json()["book"]["cash_sales"]) == 2


def test_a_plan_in_a_new_shop_is_not_answered_with_todays_sales():
    text, p = ask(L.Book(business="New"), "Should I sell 10 bags of sugar tomorrow?")
    assert p is None and "Nothing recorded today" not in text
