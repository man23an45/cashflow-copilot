"""Everyday ways of saying things that the demo shop's random days found the app didn't know (1 Jan 2027)."""
import importlib.util
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app

DEMO = Path(__file__).resolve().parents[2] / "demo" / "general-store"


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setenv("LEDGER_SECRET", "test-only-test-only-test-only-test")
    items = [("Sugar (loose)", "kg"), ("Salt 1 kg", "packs"), ("Butter 100 g", "packs"), ("Potato chips Rs 10", "packs")]
    people = [("Sharma ji", "customer"), ("Flat 302", "customer"), ("Yusuf Salon", "customer"), ("Patel Traders", "supplier")]
    book = {"business": "t", "items": [{"sku": f"I{n}", "name": a, "unit": u, "reorder_level": 0} for n, (a, u) in enumerate(items)],
            "parties": [{"name": a, "kind": k} for a, k in people],
            "movements": [{"id": f"O{n}", "date": "2026-01-01", "type": "opening", "sku": f"I{n}", "qty": 100} for n in range(len(items))],
            "invoices": [{"id": "INV-1", "kind": "sale", "party": "Sharma ji", "date": "2026-01-01", "due": "2026-01-16", "amount": 9000},
                         {"id": "INV-2", "kind": "sale", "party": "Flat 302", "date": "2026-01-01", "due": "2026-01-16", "amount": 900},
                         {"id": "BILL-1", "kind": "purchase", "party": "Patel Traders", "date": "2026-01-01", "due": "2026-01-16", "amount": 9000}],
            "payments": [], "log": []}
    api = TestClient(create_app())
    return lambda m: api.post("/api/chat", json={"message": m, "book": book, "history": []}).json()


@pytest.mark.parametrize("message, action, says", [
    ("Sharma ji ne 150 gpay kiya", "payment_in", ["₹150.00", "UPI"]),
    ("Patel Traders ko 2200 rupaye cash diye", "payment_out", ["₹2,200.00", "Patel Traders"]),
    ("Received 2235 from Sharma ji in cash", "payment_in", ["₹2,235.00"]),
    ("4 packs Butter 100 g bika 61 wala cash mein", "cash_sale", ["4 packs", "₹244.00"]),
    ("Sharma ji 3 packs Butter 100 g le gaya udhaar pe 61 wala", "sell_goods", ["3 packs", "₹183.00", "Sharma ji"]),
    ("2 packs Butter 100 g Flat 302 ko udhaar diya 60 wala", "sell_goods", ["2 packs", "₹120.00", "Flat 302"]),
    ("Flat 302 ko 6 packs Butter 100 g 60 wala udhaar", "sell_goods", ["6 packs", "₹360.00", "Flat 302"]),
    ("Patel Traders delivered 12 packs of Butter 100 g at 50 each", "receive_goods", ["12 packs", "₹600.00", "Patel Traders"]),
    ("Patel Traders se 12 packs Butter 100 g kharida 50 wala", "receive_goods", ["12 packs", "₹600.00"]),
    ("Patel Traders ne 12 packs Butter 100 g bheja 50 ke hisaab se", "receive_goods", ["12 packs", "₹600.00"]),
    ("2 packs Butter 100 g chuhe kha gaye", "stock_loss", ["2 packs"]),
    ("2 packs of Butter 100 g got damaged", "stock_loss", ["2 packs"]),
    ("bulb badalwaya 450", "expense", ["₹450.00", "Repairs & maintenance"]),
    ("Naya customer Mohan Madam jodo", "add_party", ["Mohan Madam"]),
])
def test_said_like_a_shopkeeper(ask, message, action, says):
    r = ask(message)
    assert r["pending"] and r["pending"]["action"] == action, r["reply"]
    lines = "\n".join(r["pending"]["lines"])
    assert all(s in lines for s in says), lines


@pytest.mark.parametrize("message, name", [
    ("New customer Yusuf ji", "Yusuf ji"), ("Naya grahak Geeta Bhai", "Geeta Bhai"), ("Add customer verma ji", "Verma Ji"),
    ("Add item Rock salt 1 kg, packs, 22 in stock, reorder at 2", "Rock salt 1 kg"),
    ("Naya item Tissue roll, pieces, 36 stock mein, reorder at 4", "Tissue roll"),
    ("Naya item Aluminium foil 9 m, pieces, 36 stock mein, reorder at 6", "Aluminium foil 9 m"),
    ("Add item Paper plates (large), packs, 29 in stock", "Paper plates (large)"),
    ("new item vinegar 500 ml, bottles, 6 in stock", "Vinegar 500 ml"),
])
def test_a_new_name_is_kept_as_typed(ask, message, name):
    """"Yusuf ji" used to be saved as "Yusuf", and his next udhaar offered to "Yusuf Salon"."""
    r = ask(message)
    assert r["pending"] and r["pending"]["data"]["name"] == name, r


def test_two_entries_with_equal_figures_are_not_one(ask):
    r = ask("Flat 302 paid 10 and sold 1 pack of Potato chips Rs 10 for cash at 10")
    assert r["pending"] is None and "two entries" in r["reply"]


def test_too_much_stock_is_refused_wholly_in_hinglish():
    from app.chat.hinglish_out import to_hinglish
    out = to_hinglish("Only 5 kg of Poha in stock, so I can't record a sale of 8. Record the goods received first if stock arrived.")
    assert "Record" not in out and "8" in out


def test_simulated_days_do_not_repeat():
    spec = importlib.util.spec_from_file_location("simulate_day", DEMO / "simulate_day.py")
    sim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sim)
    import csv
    main = (DEMO / "simulate_day.py").read_text().split('if __name__ == "__main__":')[1]
    assert not re.search(r"\bone = ", main)                             # it hid one(), so catching up on two days stopped halfway
    items = list(csv.DictReader(open(DEMO / "items.csv", encoding="utf-8-sig")))
    people = list(csv.DictReader(open(DEMO / "people.csv", encoding="utf-8-sig")))
    state = {"stock": {r["Item"]: r["Stock"] for r in items}, "units": {r["Item"]: [r["Unit"], r["Reorder level"] or 0] for r in items},
             "due": {r["Name"]: r["Old dues"] or 0 for r in people}, "kind": {r["Name"]: r["Type"] for r in people}}
    twice = [sim.Day(sim.FIRST, state, [], seed).play([])["messages"] for seed in (1, 2)]
    assert json.dumps(twice[0]) != json.dumps(twice[1])                 # the same date can be any day
    before = []
    for n in range(12):
        day = sim.Day(sim.FIRST + timedelta(days=n), state, before, 100 + n)
        before.append(day.play(before))
        state = day.after()
    for n in range(6, 12):
        assert before[n]["kind"] not in [d["kind"] for d in before[n - 6:n]]
    said = [m["say"].split(" on ")[0] for d in before for m in d["messages"] if m["expect"].get("action") not in (None, "correction")]
    assert len(set(said)) / len(said) > 0.97
    assert isinstance(sim.NOW, date)


@pytest.mark.parametrize("message", ["opening cash in galla 2000", "subah galle mein 2000 chutta rakha", "galle mein 8450 bacha hai", "Put 3000 change in the till"])
def test_cash_kept_in_the_till_is_not_a_sale(ask, message):
    """These used to be offered as the day's sales."""
    r = ask(message)
    assert r["pending"] is None and "isn't a sale" in r["reply"]


@pytest.mark.parametrize("message,action,amount", [("galla 4320 ka hua cash mein", "cash_sale", "4320.00"), ("Total cash sales 4320", "cash_sale", "4320.00"),
                                                   ("galle se 1500 ghar ke liye liye", "own_use", "1500.00")])
def test_the_till_still_counts_when_it_is_a_sale_or_money_taken(ask, message, action, amount):
    r = ask(message)
    assert r["pending"]["action"] == action and r["pending"]["data"]["amount"] == amount


@pytest.mark.parametrize("message,says", [
    ("Sharma ji ne poora hisaab clear kar diya", "Sharma ji paid ₹9,000.00"), ("Flat 302 paid in full", "Flat 302 paid ₹900.00"),
    ("Paid Patel Traders in full", "Paid ₹9,000.00 to Patel Traders"), ("Yusuf Salon cleared all dues by UPI", "nothing due from **Yusuf Salon**")])
def test_all_of_it_was_paid_shows_the_books_figure(ask, message, says):
    r = ask(message)
    assert r["pending"] is None and says in r["reply"]


def test_half_or_not_paid_is_not_all_of_it(ask):
    for m in ("Sharma ji ne aadha paisa de diya", "Sharma ji ne poora paisa nahi diya", "Did Sharma ji pay in full?"):
        r = ask(m)
        assert r["pending"] is None and "If all of it" not in r["reply"]


def test_a_bounced_cheque_points_to_the_saved_payment(ask):
    r = ask("Sharma ji ka 5000 ka cheque bounce ho gaya")
    assert r["pending"] is None and "cancel that payment" in r["reply"]


@pytest.mark.parametrize("message,action,item,qty", [
    ("Sharma ji ke khate mein 2 kg Sugar (loose) likh do 45 wala", "sell_goods", "I0", "2"), ("Put 2 packs of Salt 1 kg on Flat 302's account at 45 each", "sell_goods", "I1", "2"),
    ("20 packs of Salt 1 kg came from Patel Traders at 18 each", "receive_goods", "I1", "20"), ("2 kg Sugar (loose) mein keede lag gaye", "stock_loss", "I0", "2")])
def test_the_khata_in_everyday_words(ask, message, action, item, qty):
    p = ask(message)["pending"]
    assert (p["action"], p["data"]["sku"], p["data"]["qty"]) == (action, item, qty)


def test_a_khata_request_for_later_is_not_a_sale(ask):
    assert ask("kal Sharma ji ke khate mein 2 kg Sugar (loose) likh dena")["pending"] is None


def test_hindi_words_do_not_become_names():
    """"महीना" (month) was read as Meena and "पूरा" (whole) as Priya."""
    from app.chat.phrases import latin
    from app.ledger.book import Book
    book = Book.model_validate({"business": "t", "items": [], "movements": [], "invoices": [], "payments": [], "log": [],
                                "parties": [{"name": n, "kind": "customer"} for n in ("Meena", "Priya Beauty Parlour", "Sharma ji")]})
    for word in ("महीना", "पूरा", "पूरी", "पार", "मान"):
        assert not {"meena", "priya"} & set(latin(word, book).lower().split()), word
    assert latin("मीना ने", book).lower().startswith("meena") and latin("प्रिया ने", book).lower().startswith("priya") and latin("शर्मा ने", book).lower().startswith("sharma")


def test_the_new_replies_are_wholly_in_hinglish():
    from app.chat.hinglish_out import to_hinglish
    from app.chat.phrases import BOUNCED, TILL_CASH
    for t in (TILL_CASH, BOUNCED, "Your book shows **Sharma ji** owes you **₹9,000.00**. If all of it was paid, say **Sharma ji paid ₹9,000.00**. Nothing has been recorded yet.",
              "Your book shows you owe **Patel Traders** **₹9,000.00**. If you paid all of it, say **Paid ₹9,000.00 to Patel Traders**. Nothing has been recorded yet.",
              "Your book shows nothing due from **Yusuf Salon**. Nothing has been recorded yet."):
        out = to_hinglish(t)
        assert out != t and not {"the", "your", "paid", "nothing", "haven't"} & set(out.lower().split()), out


def test_one_day_is_not_one_days():
    from app.chat.hinglish_out import to_hinglish
    assert "overdue" not in to_hinglish("- **Poha Point**: ₹256.00 on INV-E0023 (1 day overdue)")
    for f in ("ledger_rules.py", "asks.py"):
        assert "['days_overdue']} days overdue" not in (Path(__file__).parents[1] / "app" / "chat" / f).read_text()


def test_an_item_named_partly_in_hindi_keeps_its_name(monkeypatch):
    """Every sale of "Hing (हींग) 10 g" was refused: its 10 was read as money."""
    monkeypatch.setenv("LEDGER_SECRET", "test-only-test-only-test-only-test")
    book = {"business": "t", "items": [{"sku": "HING", "name": "Hing (हींग) 10 g", "unit": "pieces", "reorder_level": 0}], "parties": [{"name": "Meena", "kind": "customer"}],
            "movements": [{"id": "O1", "date": "2026-01-01", "type": "opening", "sku": "HING", "qty": 10}], "invoices": [], "payments": [], "log": []}
    api = TestClient(create_app())
    for m, action, amount in (("1 piece Hing (हींग) 10 g bika 58 wala cash mein", "cash_sale", "58.00"), ("1 piece Hing (हींग) 10 g toot gaya", "stock_loss", None),
                              ("Meena ko 2 pieces Hing (हींग) 10 g udhaar diya 58 wala", "sell_goods", None), ("मीना को 2 pieces Hing (हींग) 10 g उधार दिया 58 वाला", "sell_goods", None)):
        p = api.post("/api/chat", json={"message": m, "book": book, "history": []}).json()["pending"]
        assert p and p["action"] == action and p["data"]["sku"] == "HING" and (amount is None or p["data"]["amount"] == amount), m


# ---- daily run of 2 Jan 2027
@pytest.mark.parametrize("message, action, says", [
    ("sava kg Sugar (loose) becha cash mein 44 wala", "cash_sale", ["1.25 kg", "₹55.00"]),                 # 1.25 × 44
    ("paun kilo Sugar (loose) becha cash mein 44 wala", "cash_sale", ["0.75 kg", "₹33.00"]),               # 0.75 × 44
    ("sava sau rupaye ka petrol", "expense", ["₹125.00"]),
    ("2 packs Butter 100 g Flat 302 ko udhaar 60 wala", "sell_goods", ["2 packs", "₹120.00", "Flat 302"]),
    ("Flat 302 ko udhaar diya 2 packs Butter 100 g 60 wala", "sell_goods", ["2 packs", "₹120.00", "Flat 302"]),
    ("Sold six Butter 100 g at 60 each cash", "cash_sale", ["6 packs", "₹360.00"]),
    ("Patel Traders ko 5000 ka cheque diya", "payment_out", ["₹5,000.00", "bank transfer"]),
    ("3 packs Salt 1 kg gir gaye", "stock_loss", ["3 packs"]), ("3 packs Salt 1 kg gir ke toot gaya", "stock_loss", ["3 packs"]),
])
def test_more_ways_to_say_it(ask, message, action, says):
    r = ask(message)
    assert r["pending"] and r["pending"]["action"] == action, r["reply"]
    lines = "\n".join(r["pending"]["lines"])
    assert all(s in lines for s in says), lines


@pytest.mark.parametrize("message, says", [
    ("bikri 2000 gir gayi", "went up or down"), ("aaj bikri 2000 kam ho gayi", "went up or down"), ("Sales are down 2000", "went up or down"),
    ("sales went up 3000 this week", "went up or down"),
    ("Sharma ji ka 235 maaf kar diya", "can't write off"), ("Waived 235 for Sharma ji", "can't write off"),
    ("Sharma ji ka 235 maaf nahi kiya", "hasn't happened"), ("Patel Traders ko 5000 ka cheque dena hai", "still to come"),
])
def test_what_is_not_an_entry_says_why(ask, message, says):
    r = ask(message)
    assert not r["pending"] and says in r["reply"], r["reply"]


@pytest.mark.parametrize("message", ["aaj 8500 ki bikri hui", "bikri 8500 hui cash mein", "Total sales 8500 cash", "Sales were 8500 cash"])
def test_a_counter_total_is_still_a_sale(ask, message):
    p = ask(message)["pending"]
    assert p and p["action"] == "cash_sale" and "₹8,500.00" in p["summary"]


def test_dates_the_fruit_is_not_a_date_on_a_packet(ask):
    for message in ("Naya item Dates 500 g, packs, 22 stock mein, reorder at 2", "New item Dates 400 g, packs, 22 in stock, reorder at 2"):
        p = ask(message)["pending"]
        assert p and p["action"] == "add_item" and "22 packs" in p["summary"]
    for message in ("purane packs par naye dates lagane hai", "10 packs pe naye dates chipka do", "put new dates on 20 old packs"):
        r = ask(message)
        assert not r["pending"] and "can't help with that" in r["reply"], r["reply"]


@pytest.mark.parametrize("message, amount", [("light bill 2418 bhara", "₹2,418.00"), ("pani ka bill 300 bhara", "₹300.00")])
def test_a_bill_is_not_a_person(ask, message, amount):
    p = ask(message)["pending"]
    assert p and p["action"] == "expense" and amount in p["summary"] and "Electricity & utilities" in p["summary"]
