"""The counter routine: several items in one sentence, how it was paid, and the one-tap next words."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat import basket, taps
from app.ledger import book as L

SHOP = json.loads((Path(__file__).parent / "general_store_book.json").read_text())
BOOK = L.Book.model_validate(SHOP)
client = TestClient(create_app(hybrid=False))


def talk(*messages, lang="en"):
    past, out = [], None
    for m in messages:
        out = client.post("/api/chat", json={"message": m, "book": SHOP, "history": past, "free_only": True, "lang": lang}).json()
        past += [{"role": "user", "content": m}, {"role": "assistant", "content": out["reply"]}]
    return out


def say(text):
    return [p["say"] for p in basket.split(text, BOOK) or []]


@pytest.mark.parametrize("text, entries", [
    ("sold 2 curd and 1 bread to Farida Aunty", ["Sold 2 Curd 400 g to Farida Aunty", "Sold 1 Bread (large) to Farida Aunty"]),
    ("sold 2 curd at 36 and 1 bread at 45 to Farida Aunty by UPI", ["Sold 2 Curd 400 g to Farida Aunty at ₹36 each by UPI", "Sold 1 Bread (large) to Farida Aunty at ₹45 each by UPI"]),
    ("Farida Aunty ne 2 curd, 1 bread aur 1 phenyl liya", ["Sold 2 Curd 400 g to Farida Aunty", "Sold 1 Bread (large) to Farida Aunty", "Sold 1 Phenyl 1 L to Farida Aunty"]),
    ("curd 2 aur bread 1 Farida Aunty ko diya", ["Sold 2 Curd 400 g to Farida Aunty", "Sold 1 Bread (large) to Farida Aunty"]),
    ("received 3 dozen matchbox and 2 bread from City FMCG Distributors", ["Received 3 dozen of Matchbox from City FMCG Distributors", "Received 2 Bread (large) from City FMCG Distributors"]),
])
def test_one_entry_for_each_item(text, entries):
    assert say(text) == entries


@pytest.mark.parametrize("text", [
    "sold 2 curd and 1 bread for 90 to Farida Aunty",            # 90 for the bread, or for both?
    "Farida Aunty ne 2 curd aur 1 bread liya 36 ke bhav se",
    "sold 2 curd and 3 curd to Farida Aunty", "can i sell 2 curd and 1 bread to Farida Aunty?", "can i sell 2 curd and 1 bread to Farida Aunty",
    "didn't sell 2 curd and 1 bread", "bought 2 curd and 1 bread from Farida Aunty", "sold 2 curd and 1 bread and received 500 from Farida Aunty",
    "sold curd 36, bread 45", "sold 2 curd", "sold 2 curd and 1 bread on 31 Feb", "who bought curd and bread", "", "2 2 2",
])
def test_anything_uncertain_is_left_alone(text):
    assert say(text) == []


def test_the_first_item_gets_a_slip_and_the_rest_wait():
    out = talk("sold 2 curd and 1 bread to Farida Aunty")
    assert out["pending"]["data"]["qty"] == "2" and out["asked"] == "Sold 2 Curd 400 g to Farida Aunty" and not out["replaces"]
    assert out["then"] == [{"say": "Sold 1 Bread (large) to Farida Aunty", "label": "1 Bread (large)"}]


def test_corrections_reach_the_item_on_the_slip():
    out = talk("sold 2 curd and 1 bread to Farida Aunty", "at 36 each cash", "make it 3")
    assert out["replaces"] and out["pending"]["data"] | {"date": ""} == {"method": "cash", "date": "", "customer": "Farida Aunty", "sku": "CURD400G", "qty": "3", "amount": "108.00"}


def test_and_one_more_keeps_the_first_slip():
    out = talk("sold 2 curd to Farida Aunty at 36", "and 1 bread")
    assert out["pending"]["data"]["party"] == "Farida Aunty" and out["pending"]["data"]["qty"] == "1" and not out["replaces"]


@pytest.mark.parametrize("words, method", [("paid cash", "cash"), ("she paid by UPI", "upi"), ("cash diya", "cash"), ("it was UPI", "upi"), ("usne cash diya", "cash")])
def test_how_it_was_paid(words, method):
    out = talk("sold 2 curd to Farida Aunty at 36", words)
    assert out["replaces"] and out["pending"]["action"] == "cash_sale" and out["pending"]["data"]["method"] == method and out["pending"]["data"]["amount"] == "72.00"


def test_back_to_credit():
    out = talk("sold 2 curd to Farida Aunty at 36 cash", "on credit")
    assert out["replaces"] and out["pending"]["action"] == "sell_goods"
    assert "Who took it on credit" in talk("sold 2 curd at 36 cash", "on credit")["reply"]


def test_paid_without_a_price_asks_for_it():
    assert "How much did you get" in talk("sold 2 curd to Farida Aunty", "paid cash")["reply"]
    assert talk("sold 2 curd to Farida Aunty", "paid cash", "36 each")["pending"]["data"]["amount"] == "72.00"


def test_a_size_in_a_name_is_never_changed():
    out = talk("sold 2 Milk 500 ml to Farida Aunty at 29", "make it 3", "at 30 each")
    assert out["pending"]["data"]["sku"] == "MILK500ML" and out["pending"]["data"]["qty"] == "3" and "3 × ₹30.00 = ₹90.00" in " ".join(out["pending"]["lines"])


def test_every_button_leads_somewhere():
    """Each offered button, pressed, gives a slip or a plain answer: never "I didn't get that"."""
    starts = ["sold 2 curd to Farida Aunty at 36", "sold 2 Milk 500 ml to Farida Aunty", "sold 2 Milk 500 ml", "Farida Aunty paid 100", "2 Milk 500 ml", "2 curd",
              "if gupta pays 5000 how much is left", "sold 1 bread to gupta", "Farida Aunty cleared all her dues", "sold 2 Milk 500 ml and 1 bread to gupta",
              "sold 2 milk to Farida Aunty at 29", "sold 2 milk", "Farida Aunty ko 2 milk aur 1 bread diya", "received 5 milk"]
    for first in starts:
        for lang in ("en", "hinglish"):
            offered = talk(first, lang=lang)["taps"]
            assert offered, first
            for t in offered:
                out = talk(first, t["say"], lang=lang)
                assert out["reply"] != talk(first, lang=lang)["reply"], (first, t)             # never the same question again
                assert out["outcome"] != "not_understood" and not out["lost"], (first, t, out["reply"])


def test_last_price_comes_from_the_book():
    sku = next(i.sku for i in BOOK.items if i.name == "Milk 500 ml")
    assert taps.last_price(BOOK, sku) == "29" and taps.last_price(BOOK, "NOPE") is None
    assert [t["say"] for t in talk("sold 2 Milk 500 ml to Farida Aunty")["taps"]] == ["at ₹29 each", "at ₹29 each cash", "at ₹29 each by UPI"]


@pytest.mark.parametrize("answer, sku", [("Milk 500 ml", "MILK500ML"), ("500 ml", "MILK500ML"), ("1 litre wala", "MILK1L"), ("the 1 l one", "MILK1L")])
@pytest.mark.parametrize("lang", ["en", "hinglish"])
def test_which_size(answer, sku, lang):
    data = talk("sold 2 milk to Farida Aunty at 29", answer, lang=lang)["pending"]["data"]
    assert (data["sku"], data["qty"], data["party"]) == (sku, "2", "Farida Aunty")
