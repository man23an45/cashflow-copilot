"""Everyday ways of saying things that the demo shop's random days found the app didn't know (1 Jan 2027)."""
import importlib.util
import json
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
