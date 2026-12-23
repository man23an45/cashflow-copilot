"""Regression tests for the free-mode failures found in the 18 Dec 2026 test round.

Each case was a wrong or unhelpful answer before; none of them may create an entry slip
the owner didn't mean, and none may use a look-alike party or a guessed item.
"""
import pytest

from app.chat.rules import RulesProvider, is_simple
from app.chat.tools import ToolRunner
from app.ledger.sample import sample_book
from app.store import TransactionStore


@pytest.fixture
def book():
    return sample_book()


def ask(book, q):
    runner = ToolRunner(TransactionStore(book=book))
    reply = RulesProvider(runner).respond([{"role": "user", "content": q}])
    return reply, runner.pending


# Test 14: a hypothetical about goods must not become an entry
@pytest.mark.parametrize("q", ["Can I afford to receive 20 bags of sugar?",
                               "Should I buy 20 bags of sugar?",
                               "If I order 10 tins of oil, what happens?"])
def test_hypothetical_goods_never_make_a_slip(book, q):
    r, pending = ask(book, q)
    assert pending is None
    assert "Nothing is saved until you press Confirm" not in r.text


def test_hypothetical_goods_shows_stock_and_asks_cost(book):
    r, pending = ask(book, "Can I afford to receive 20 bags of sugar?")
    assert pending is None and "haven't made an entry" in r.text and "14 bags" in r.text


def test_hypothetical_payment_goes_to_what_if(book):
    r, pending = ask(book, "Can I afford to pay Patel Traders ₹50,000?")
    assert pending is None


# Test 6: a bare number from a customer: rupees or goods? Ask.
def test_bare_number_from_customer_asks_payment_or_goods(book):
    r, pending = ask(book, "Received 5,000 from Sharma Stores")
    assert pending is None
    assert "payment or goods" in r.text and "Received ₹5,000 from Sharma Stores" in r.text


def test_rupee_amount_from_customer_still_makes_payment_slip(book):
    r, pending = ask(book, "Received ₹5,000 from Sharma Stores")
    assert pending is not None and pending.action == "payment_in"


def test_supplier_with_one_item_still_inferred(book):
    r, pending = ask(book, "Received 20 bags from Shree Sugar Co")
    assert pending is not None and pending.action == "receive_goods" and pending.data["sku"] == "SUGAR"


# Test 15: goods with a rate are goods, and an unknown supplier isn't swapped for a look-alike
def test_goods_with_rate_are_not_a_payment(book):
    r, pending = ask(book, "Received 20 bags of sugar from Shree Sugar Co at ₹1,800 each")
    assert pending is not None and pending.action == "receive_goods"
    assert pending.data["party"] == "Shree Sugar Co" and pending.data["rate"] == "1800.00"


def test_unknown_supplier_is_not_replaced_by_lookalike(book):
    r, pending = ask(book, "Received 20 bags of sugar from Gupta Traders at ₹1,800 each")
    assert pending is None
    assert "Gupta Traders" in r.text and "Gupta Kirana" not in r.text


# Test 16: "X owes me N" is a claim to check, not "who owes me?"
def test_owes_claim_unknown_party_becomes_old_dues_slip(book):
    r, pending = ask(book, "Ramesh owes me 8,000")
    assert pending is not None and pending.action == "opening_due"          # (#38: was 'can't add yet')
    assert pending.data == {**pending.data, "party": "Ramesh", "amount": "8000.00", "kind": "customer", "new_party": True}
    assert "Reddy Supermart: ₹27,000" not in r.text


def test_owes_claim_known_party_compares_with_book(book):
    r, _ = ask(book, "Sharma owes me 8000")
    assert "₹36,000.00" in r.text and "not ₹8,000.00" in r.text and "haven't changed anything" in r.text
    r, _ = ask(book, "Sharma Stores owes me 36,000")
    assert "matches" in r.text


def test_who_owes_me_still_lists_everyone(book):
    r, _ = ask(book, "Who owes me money?")
    assert "₹95,500.00" in r.text


# Test 17: stock bought with only a total: ask which items (owner decision, Stage A)
def test_stock_total_without_items_asks_which_items(book):
    r, pending = ask(book, "Bought ₹12,000 of stock")
    assert pending is None
    assert "Which items did you buy for ₹12,000.00" in r.text


# Test 13: loan advice is redirected in free mode too
def test_loan_advice_redirected(book):
    r, pending = ask(book, "Should I take a loan to expand?")
    assert pending is None and "outside what I can help with" in r.text
    assert not is_simple("Should I take a loan to expand?")      # hybrid still sends it to the AI


# Routine "should" questions are unaffected by the hypothetical guard
def test_routine_should_unaffected(book):
    r, _ = ask(book, "Who should I follow up with today?")
    assert "Follow up with these customers" in r.text


# Hinglish, first slice (#37)
@pytest.mark.parametrize("q", ["Sharma ne 5000 diye", "Sharma Stores ne ₹5,000 de diye", "sharma ne 5000 bheje"])
def test_hinglish_payment_in(book, q):
    _, p = ask(book, q)
    assert p is not None and p.action == "payment_in"
    assert p.data["party"] == "Sharma Stores" and p.data["amount"] == "5000.00"


def test_hinglish_unknown_payer_is_not_guessed(book):
    r, p = ask(book, "Ramesh ne 500 diye")
    assert p is None and "Ramesh" in r.text and "Add customer Ramesh" in r.text


@pytest.mark.parametrize("q", ["kitna sugar bacha hai", "sugar kitna bacha hai?", "basmati kitne cartons bache hain"])
def test_hinglish_stock_question(book, q):
    r, p = ask(book, q)
    assert p is None and ("14 bags" in r.text or "32 cartons" in r.text)


def test_hinglish_hypothetical_payment_is_not_an_entry(book):
    _, p = ask(book, "agar Sharma ne 5000 diye to kya hoga, should I wait?")
    assert p is None


def test_free_only_demo_never_uses_the_ai():
    from fastapi.testclient import TestClient
    from app.api.main import create_app

    def boom(store):
        raise AssertionError("the paid AI must not be called in demo mode")
    c = TestClient(create_app(provider_factory=boom, hybrid=True))
    book = c.get("/api/ledger/sample").json()
    r = c.post("/api/chat", json={"message": "Why did my sales drop, and what should I do?", "book": book,
                                   "free_only": True})
    assert r.status_code == 200 and r.json()["mode"] == "free"
