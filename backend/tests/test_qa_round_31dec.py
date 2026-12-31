"""The 31 Dec 2026 test round: messages that prepared a wrong slip, or none, and must not again.

Every line here was reproduced twice against the app before it was fixed. The rule behind them:
an entry slip is prepared only when the whole message is accounted for; otherwise the app asks.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.chat.reading import event_kind, expand_numbers, find_date
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.clock import IST, today
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.store import TransactionStore


def ask(q, book=None):
    runner = ToolRunner(TransactionStore(book=book or sample_book()))
    return RulesProvider(runner).respond([{"role": "user", "content": q}]).text, runner.pending


def day(n):
    return (today() - timedelta(days=n)).isoformat()


# ---- slips that must be right ------------------------------------------------------------------
@pytest.mark.parametrize("q, action, data", [
    # amounts in k, lakh, hazaar and words
    ("sharma ne 1.5k diye", "payment_in", {"amount": "1500.00"}),
    ("Patel ko 1.5k diya", "payment_out", {"amount": "1500.00"}),
    ("paid rent 15k", "expense", {"amount": "15000.00"}),
    ("sales 2.5 lakh today", "cash_sale", {"amount": "250000.00"}),
    ("ramesh owes me 8k", "opening_due", {"amount": "8000.00"}),
    ("sharma paid 2 thousand", "payment_in", {"amount": "2000.00"}),
    ("Sharma ne do hazaar paanch sau diye", "payment_in", {"amount": "2500.00"}),
    ("शर्मा ने पांच हजार दिए", "payment_in", {"amount": "5000.00", "party": "Sharma Stores"}),
    ("Received 5k from sharma", "payment_in", {"amount": "5000.00"}),
    # a price is never dropped
    ("sold 5 bags sugar to sharma @2100", "sell_goods", {"rate": "2100.00"}),
    ("sold 5 bags sugar to sharma at 2100", "sell_goods", {"rate": "2100.00"}),
    ("sold 3 tins of oil to Gupta at 1650 on credit", "sell_goods", {"rate": "1650.00", "party": "Gupta Kirana"}),
    ("Sold 5 bags sugar to Sharma 2100 per bag", "sell_goods", {"rate": "2100.00"}),
    ("sold 5 bags sugar to sharma for ₹10,500 on credit", "sell_goods", {"rate": "2100.00"}),
    ("sold 3 bags sugar to Sharma for 10000", "sell_goods", {"total": "10000.00"}),
    ("Sharma ko 5 bori cheeni 10500 ki di", "sell_goods", {"rate": "2100.00"}),
    ("bought 10 bags sugar from Shree Sugar Co for ₹18000", "receive_goods", {"rate": "1800.00"}),
    ("sold 2 bags sugar to sharma rs 2100 each paid cash", "cash_sale", {"amount": "4200.00"}),
    # the item next to the quantity, not one inside a name
    ("Received 10 bags atta from Shree Sugar Co at 400 each", "receive_goods", {"sku": "ATTA"}),
    ("Received 5 cartons tea from Shree Sugar Co", "receive_goods", {"sku": "TEA"}),
    # who paid whom, who took the goods
    ("Sharma ne 5000 diye, baki 31000", "payment_in", {"amount": "5000.00"}),
    ("received ₹5000 from Sharma old balance", "payment_in", {"amount": "5000.00"}),
    ("paid ₹5000 to Patel old dues", "payment_out", {"party": "Patel Traders"}),
    ("5000 paid by sharma", "payment_in", {"party": "Sharma Stores"}),
    ("Sharma paid ₹5000", "payment_in", {"party": "Sharma Stores"}),
    ("patel received 5000", "payment_out", {"party": "Patel Traders"}),
    ("sharma bought 5 bags sugar at 2100 each", "sell_goods", {"party": "Sharma Stores"}),
    ("sharma ne 5 bori cheeni li", "sell_goods", {"party": "Sharma Stores", "qty": "5"}),
    # the day that was named
    ("kal Sharma ne 5000 diye", "payment_in", {"date": day(1)}),
    ("kal rent 15000 diya", "expense", {"date": day(1)}),
    ("parso ki bikri 8200", "cash_sale", {"date": day(2)}),
    ("received ₹5000 from Sharma 2 days ago", "payment_in", {"date": day(2)}),
    ("received ₹5000 from Sharma day before yesterday", "payment_in", {"date": day(2)}),
    ("received ₹5000 from Sharma on 03/12/2025", "payment_in", {"date": "2025-12-03"}),
    # how it was paid, wherever it is said
    ("Sharma ne UPI se 5000 diye", "payment_in", {"amount": "5000.00", "method": "upi"}),
    ("Patel ko cash 5000 diye", "payment_out", {"method": "cash"}),
    ("Received ₹5000 from Sharma cheque no 123456", "payment_in", {"method": "bank"}),
    # the invoice that was named
    ("received ₹5000 from Sharma for INV-104", "payment_in", {"allocations": [{"invoice": "INV-104", "amount": "5000.00"}]}),
    # everyday short forms
    ("petrol 500", "expense", {"amount": "500.00"}), ("chai 50", "expense", {"amount": "50.00"}),
    ("recived 20 bags suger from shree sugar co", "receive_goods", {"qty": "20", "sku": "SUGAR"}),
    ("sold 1 dozen tins oil to sharma", "sell_goods", {"qty": "12"}),
])
def test_right_slip(q, action, data):
    text, p = ask(q)
    assert p is not None, (q, text)
    assert p.action == action and {k: p.data.get(k) for k in data} == data, (q, p.data)


# ---- messages that must never become an entry -------------------------------------------------
@pytest.mark.parametrize("q, says", [
    ("kya Sharma ne 5000 diye?", "question"), ("has sharma paid 5000", "question"), ("sold 5 bags sugar to sharma?", "question"),
    ("did i sell 5 bags sugar to sharma", "question"), ("Sharma ne 5000 diye kya", "question"),
    ("sharma has not paid 5000", "hasn't happened"), ("patel ko 5000 nahi diye", "hasn't happened"),
    ("I will pay ₹5000 to Patel tomorrow", "still to come"), ("remind me to pay ₹5000 to Patel", "still to come"),
    ("I need to pay ₹15000 rent", "still to come"), ("Sharma promised to pay ₹5000", "still to come"),
    ("electricity bill 3000 due hai", "isn't paid yet"), ("bijli ka bill 3000 aaya hai", "isn't paid yet"),
    ("sharma payment was wrong, it was 4000", "Cancel E0003"),
    ("received ₹2000 from Gupta Traders", "couldn't find"), ("gupta traders ne 2000 diye", "couldn't find"),
    ("paid ₹2000 to Patel Electricals", "couldn't find"), ("sold 2 tins oil to ramesh at 2000 each", "couldn't find"),
    ("ramesh ko 2 tin tel 2000 wala diya udhaar", "couldn't find"),
    ("sold 5 bags sugar to shrama at 2100 each", "Did you mean Sharma Stores"),
    ("sold 2 tins mustard oil to Sharma at 2500 each", "mustard oil"),
    ("sold 3 bags atta and 2 bags sugar to Sharma", "one item at a time"),
    ("Sharma ne 5000 aur Gupta ne 3000 diye", "one entry at a time"),
    ("received ₹5000 from Sharma and ₹3000 from Gupta", "one entry at a time"),
    ("Sharma paid 5000 to Patel", "one entry at a time"),
    ("sold 3 bags sugar to Sharma at 2100 each, received 3000 cash", "part payment"),
    ("aaj cash 5000 aur upi 3500 ki bikri", "more than one amount"),
    ("Sharma ko 5 bori cheeni di 2100", "price for each, or the total"),
    ("paid 5000 to Sharma", "is a customer, not a supplier"),
    ("sold 1,000 bags sugar to Sharma", "Only 14 bags"),
    ("Received ₹12,000 from Gupta for INV-104", "belongs to Sharma Stores"),
    ("took 2000 from galla", "for home, or for the shop"), ("sale return 2000", "Did you give the money back"),
    ("Sharma se 5000 lene hain", "haven't changed anything"), ("i owe patel 12000", "haven't changed anything"),
    ("Received ₹5000 from Sharma on 31 Feb", "date doesn't exist"),
    ("naya customer jodna hai", "name?"),
])
def test_asks_instead_of_guessing(q, says):
    text, p = ask(q)
    assert p is None, (q, p and p.lines)
    assert says in text, (q, text)


@pytest.mark.parametrize("q, says", [
    ("who owes me", "₹95,500.00"), ("What does Sharma Stores owe?", "₹36,000.00"), ("patel ko kitna dena hai", "₹34,000.00"),
    ("how much does Gupta Traders owe me", "couldn't find anyone called"), ("What were my expenses today?", "Nothing recorded today"),
    ("What can you do?", "I can help with your stock"), ("sales today", "Nothing recorded today"),
])
def test_questions(q, says):
    text, p = ask(q)
    assert p is None and says in text, (q, text)


# ---- two shops that share a name -----------------------------------------------------------------
def _with(book, *pendings):
    now = datetime.now(timezone.utc)
    for n, make in enumerate(pendings):
        book, _ = L.commit(book, make(book), now=now + timedelta(minutes=20 * n))
    return book


def test_same_first_name_is_told_apart():
    b = _with(sample_book(), lambda b: L.prepare_opening_due(b, "Sharma Sweets", 9000))
    assert ask("Received ₹5000 from Sharma Sweets", b)[1].data["party"] == "Sharma Sweets"
    assert ask("Sharma Sweets ne 500 diye", b)[1].data["party"] == "Sharma Sweets"
    text, p = ask("Received ₹5000 from Sharma", b)
    assert p is None and "Sharma Stores or Sharma Sweets" in text
    assert "Namaste Sharma Sweets ji" in ask("Draft a reminder for Sharma Sweets", b)[0]


def test_a_new_item_is_not_sold_as_a_similar_old_one():
    b = _with(sample_book(), lambda b: L.prepare_add_item(b, "Mustard oil", "tins", 20))
    p = ask("sold 2 tins mustard oil to Sharma at 2500 each", b)[1]
    assert L.find_item(b, "Mustard oil").sku == p.data["sku"]
    text, p = ask("sold 2 tins oil to Sharma at 2500 each", b)
    assert p is None and "Sunflower oil or Mustard oil" in text


# ---- saving ----------------------------------------------------------------------------------------
def test_total_that_does_not_divide_is_kept_exactly():
    p = ask("sold 3 bags sugar to Sharma for 10000")[1]
    b, e = L.commit(sample_book(), p)
    assert next(i for i in b.invoices if i.id == f"INV-{e.id}").amount == Decimal("10000.00")


def test_corrected_entry_can_be_recorded_again():
    now = datetime.now(timezone.utc)
    b = sample_book()
    sale = lambda b: L.prepare_sale(b, "sugar", 4, "Sharma Stores", rate=2100)  # noqa: E731
    b, e = L.commit(b, sale(b), now=now)
    with pytest.raises(L.LedgerError, match="duplicate"):
        L.commit(b, sale(b), now=now + timedelta(minutes=1))
    b, _ = L.commit(b, L.prepare_correction(b, e.id), now=now + timedelta(minutes=2))
    b, again = L.commit(b, sale(b), now=now + timedelta(minutes=3))
    assert again.id == "E0003" and L.stock_of(L.effective(b), "SUGAR") == 10


def test_summary_is_protected_too():
    p = L.prepare_sale(sample_book(), "sugar", 4, "Sharma Stores", rate=2100)
    with pytest.raises(L.LedgerError, match="changed after"):
        L.commit(sample_book(), p.model_copy(update={"summary": "Goods sold: 400 bags"}))


def test_payment_keeps_how_it_was_paid():
    p = ask("Sharma ne UPI se 5000 diye")[1]
    assert "Paid by: UPI" in p.lines
    b, _ = L.commit(sample_book(), p)
    assert b.payments[-1].note == "By UPI"


# ---- the reading helpers ------------------------------------------------------------------------------
@pytest.mark.parametrize("said, figure", [
    ("1.5k", "₹1500"), ("2 hazaar", "2000"), ("paanch sau", "500"), ("dedh lakh", "₹150000"), ("saadhe teen hazaar", "3500"),
    ("5 kg", "5 kg"), ("2 bags", "2 bags"), ("do bori", "2 bori"), ("₹2k", "₹2000"), ("INV-104", "INV-104"),
])
def test_expand_numbers(said, figure):
    assert expand_numbers(said) == figure


def test_dates_without_a_year_are_the_latest_past_one():
    d, rest = find_date("sold 2 bags on 1 Jan")
    assert d <= today() and "2 bags" in rest and "Jan" not in rest


def test_today_is_indias_day(monkeypatch):
    import app.clock as clock

    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 30, 20, 30, tzinfo=timezone.utc).astimezone(tz)      # 2 am on 31 Dec in India
    monkeypatch.setattr(clock, "datetime", Fixed)
    assert clock.today().isoformat() == "2026-12-31" and clock.IST is IST


def test_event_kind():
    assert event_kind("Record ₹15,000 received from Sharma Stores", "") == "happened"
    assert event_kind("Sharma ne 5000 diye", "received ₹5000 from Sharma") == "happened"


def test_correction_slip_is_in_hinglish_too():
    from app.chat.hinglish_out import to_hinglish
    b = _with(sample_book(), lambda b: L.prepare_cash_sale(b, item="sugar", qty=2, rate=2100))
    p = ask("last entry cancel karo", b)[1]
    out = [to_hinglish(x) for x in p.lines]
    assert p.action == "correction" and all(a != b for a, b in zip(out, p.lines)), out


def test_already_low_stock_is_said_as_it_is():
    p = ask("Sold 3 tins of oil to Gupta at 1650 each")[1]
    assert "⚠ Sunflower oil is already below its reorder level of 20" in p.lines


def test_pack_size_is_not_the_stock():
    for q in ("new item besan 10 kg 5 bags", "Add item Besan, 10 kg bags, 5 in stock"):
        p = ask(q)[1]
        assert (p.data["unit"], Decimal(p.data["qty"]), p.data["unit_note"]) == ("bags", 5, "10 kg each"), q
