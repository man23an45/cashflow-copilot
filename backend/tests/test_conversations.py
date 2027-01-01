"""Entries told in pieces, changed after the slip, or followed by something else. The open slip is replaced only by its own correction."""
import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app

SALE = "Sold 3 bags sugar to Sharma at 2100 each"


@pytest.fixture(scope="module")
def talk():
    c = TestClient(create_app(hybrid=False))
    book = c.get("/api/ledger/sample").json()

    def go(*messages, lang="en"):
        history = []
        for m in messages:
            r = c.post("/api/chat", json={"message": m, "book": book, "history": history, "lang": lang}).json()
            history += [{"role": "user", "content": m}, {"role": "assistant", "content": r["reply"]}]
        return r
    return go


def data(r):
    assert r["pending"], r["reply"]
    return {"action": r["pending"]["action"], **r["pending"]["data"]}


@pytest.mark.parametrize("messages,want", [
    (("paid patel", "8000"), {"action": "payment_out", "party": "Patel Traders", "amount": "8000.00"}),
    (("paid patel", "8000", "yesterday actually", "no 9000"), {"amount": "9000.00"}),
    (("sold sugar to sharma", "3 bags", "2100 each"), {"qty": "3", "rate": "2100.00", "party": "Sharma Stores"}),
    ((SALE, "no wait make it 5"), {"qty": "5", "rate": "2100.00"}),
    (("Sold 3 sugar to Sharma at 2100 each", "no wait, make it 2"), {"qty": "2", "party": "Sharma Stores"}),
    ((SALE, "price was 1850"), {"qty": "3", "rate": "1850.00"}),
    ((SALE, "to Gupta"), {"party": "Gupta Kirana", "qty": "3"}),
    ((SALE, "Sharma nahi Gupta"), {"party": "Gupta Kirana"}),
    ((SALE, "गुप्ता को"), {"party": "Gupta Kirana"}),
    ((SALE, "it was atta not sugar"), {"sku": "ATTA", "qty": "3"}),
    (("गुप्ता ने 5000 दिए", "नहीं 4500 थे"), {"amount": "4500.00", "party": "Gupta Kirana"}),
    (("sold 700 cash", "no it was upi", "no 800"), {"amount": "800.00", "method": "upi"}),
    (("sharma ko kal 2 bori cheeni di 2100 ek", "nahi aaj di"), {"qty": "2", "rate": "2100.00"}),
])
def test_pieces_and_changes_make_the_slip_that_was_meant(talk, messages, want):
    r = talk(*messages)
    got = data(r)
    assert {k: got.get(k) for k in want} == want


@pytest.mark.parametrize("message", ["price was 1850", "to Gupta", "make it 4", "nahi 2 bori thi", "delivered day before yesterday"])
def test_a_correction_replaces_the_open_slip(talk, message):
    assert talk(SALE, message)["replaces"] is True


@pytest.mark.parametrize("message", ["he paid 6300 by UPI", "usne 6300 diye", "also he took 2 tins oil at 1900 each", "paid 500 auto fare", "Sharma paid 6300"])
def test_a_second_event_leaves_the_first_slip_waiting(talk, message):
    r = talk(SALE, message)
    assert r["pending"] and not r["replaces"]


@pytest.mark.parametrize("message", ["he didn't take it in the end", "usne nahi liya", "उसने नहीं लिया", "abhi nahi, kal dunga"])
def test_it_did_not_happen_leads_to_cancel(talk, message):
    r = talk(SALE, message)
    assert r["pending"] is None and "press **Cancel** on the slip above" in r["reply"]


@pytest.mark.parametrize("message", ["no it was for the shop rent", "blah blah", "500"])
def test_a_change_that_was_not_understood_says_the_slip_is_unchanged(talk, message):
    r = talk(SALE, message)
    assert r["pending"] is None and "still shows the old details" in r["reply"]
    assert "purani jaankari" in talk(SALE, message, lang="hinglish")["reply"]


@pytest.mark.parametrize("messages,want", [
    (("who owes me money?", "how much in total?"), "₹95,500.00"),
    (("aaj ki sale", "aur november me"), "November 2026"),
    (("what did sharma buy", "and gupta?"), "Gupta Kirana"),
    (("शर्मा का कितना बाकी है", "और गुप्ता का"), "₹32,500.00"),
])
def test_follow_up_questions_keep_the_thread(talk, messages, want):
    assert want in talk(*messages)["reply"]


@pytest.mark.parametrize("question", ["which party bought most in november", "price of sugar in market today", "will it rain tmrw", "who supplies tea", "any returns today", "biggest customer last month"])
def test_a_shop_question_is_never_answered_with_bank_totals(talk, question):
    r = talk(question)
    assert not {"get_cashflow_summary", "get_forecast", "get_largest_transactions"} & {t["name"] for t in r["tool_calls"]}


def test_a_date_that_does_not_exist_is_said_plainly(talk):
    assert "date doesn't exist" in talk("Sharma paid 5000 on 31 Feb")["reply"]


def test_a_saved_slip_is_not_corrected_as_if_it_were_open(talk):
    c = TestClient(create_app(hybrid=False))
    book = c.get("/api/ledger/sample").json()
    def after(state, message):
        return c.post("/api/chat", json={"message": message, "book": book, "history": [{"role": "user", "content": SALE}, {"role": "assistant", "content": state}]}).json()
    r = after("Saved as E0001.\n- Goods sold: 3 bags of Sugar\n- To: Sharma Stores", "no make it 5")
    assert r["pending"] is None and "Cancel E0001" in r["reply"]
    for message in ("yes", "blah blah", "no make it 5"):
        r = after("That slip was cancelled. Nothing was recorded.", message)
        assert r["pending"] is None and "slip above" not in r["reply"] and "on the slip" not in r["reply"]


def test_a_count_without_a_unit_can_be_changed_in_a_general_store():
    import json
    from pathlib import Path
    c = TestClient(create_app(hybrid=False))
    shop, history = json.loads((Path(__file__).parent / "general_store_book.json").read_text()), []
    for m, want in (("Sold 3 curd to Meena at 35 each", ("3", "Meena", "35.00")), ("no wait, make it 2", ("2", "Meena", "35.00")), ("to Farida Aunty", ("2", "Farida Aunty", "35.00")), ("36 each", ("2", "Farida Aunty", "36.00"))):
        r = c.post("/api/chat", json={"message": m, "book": shop, "history": history}).json()
        d = r["pending"]["data"]
        assert (d["qty"], d["party"], d["rate"]) == want
        history += [{"role": "user", "content": m}, {"role": "assistant", "content": r["reply"]}]


def test_one_of_something_is_worded_as_one():
    from decimal import Decimal
    from app.ledger.book import _many
    assert [_many(Decimal(1), u) for u in ("kg", "cups", "bags", "boxes", "litres", "pieces", "dozen")] == \
        ["1 kg", "1 cup", "1 bag", "1 box", "1 litre", "1 piece", "1 dozen"]
    assert _many(Decimal(2), "cups") == "2 cups"


def test_a_what_if_about_a_shared_name_asks_which_person():
    import json
    from pathlib import Path
    from app.chat import phrases
    from app.ledger import book as L
    data = json.loads((Path(__file__).parent / "general_store_book.json").read_text())
    book = L.load(data.get("book", data)) if hasattr(L, "load") else L.Book.model_validate(data.get("book", data))
    text = "if gupta pays 5000 how much is left"
    said = phrases.same_as(text, [{"role": "user", "content": text}], book)
    assert said == "How much does gupta owe me?"
