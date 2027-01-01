"""Questions about a day, a month or a stretch of time are answered for that time, never for today (found 1 Jan 2027 in the
demo general store). The expected figures are added up here by hand from demo/general-store/entries.json."""
import base64
import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat import reading
from app.chat.hinglish_out import to_hinglish

NOW = date(2027, 1, 1)


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setenv("LEDGER_SECRET", "test-only-test-only-test-only-test")
    for where in ("app.clock.today", "app.chat.reading._today", "app.ledger.book._today", "app.chat.rules._today"):
        monkeypatch.setattr(where, lambda: NOW)
    d = lambda day, n: {"id": n, "date": day}  # noqa: E731
    book = {"business": "t", "items": [{"sku": "S", "name": "Sugar (loose)", "unit": "kg", "reorder_level": 5}],
            "parties": [{"name": "Khan Caterers", "kind": "customer"}, {"name": "Mahavir Wholesale", "kind": "supplier"}],
            "movements": [{**d("2026-12-01", "O"), "type": "opening", "sku": "S", "qty": 100},
                          {**d("2026-12-07", "E1"), "type": "sold", "sku": "S", "qty": 15, "party": "Khan Caterers"},
                          {**d("2026-12-22", "E2"), "type": "sold", "sku": "S", "qty": 5},
                          {**d("2027-01-01", "E3"), "type": "sold", "sku": "S", "qty": 1}],
            "invoices": [{"id": "INV-E1", "kind": "sale", "party": "Khan Caterers", "date": "2026-12-07", "due": "2026-12-22", "amount": 900},
                         {"id": "OB1-E9", "kind": "sale", "party": "Khan Caterers", "date": "2026-12-01", "due": "2026-12-22", "amount": 7000}],
            "payments": [{**d("2026-12-12", "P1"), "direction": "out", "party": "Mahavir Wholesale", "amount": 2500, "allocations": []}],
            "cash_sales": [{**d("2026-12-22", "E2"), "amount": 300, "method": "cash", "sku": "S", "qty": 5},
                           {**d("2027-01-01", "E3"), "amount": 60, "method": "upi", "sku": "S", "qty": 1}],
            "expenses": [{**d("2026-12-02", "X1"), "amount": 14000, "category": "Rent", "paid_from": "cash"},
                         {**d("2027-01-01", "X2"), "amount": 40, "category": "Tea, food & staff", "paid_from": "cash"}], "log": []}
    api = TestClient(create_app())

    def go(message, statements=(), lang="en"):
        r = api.post("/api/chat", json={"message": message, "book": book, "history": [], "statements": list(statements), "lang": lang}).json()
        assert r["pending"] is None, r["reply"]
        return r["reply"]
    return go


@pytest.mark.parametrize("message, says", [
    ("How much did I sell in December?", "Sales in December 2026: **₹1,200.00**"),
    ("december mein kitni bikri hui", "Sales in December 2026: **₹1,200.00**"),
    ("22 dec 2026 ko kitni bikri hui", "Sales on 22 Dec 2026: **₹300.00**"),
    ("How much did I sell on 7 Dec?", "Sales on 7 Dec 2026: **₹900.00**"),
    ("sales in the last 30 days", "Sales in the last 30 days: **₹1,260.00**"),
    ("pichhle 30 din mein kitna becha", "Sales in the last 30 days: **₹1,260.00**"),
    ("total sales in 2026", "Sales in 2026: **₹1,200.00**"),
    ("total sales this year", "Sales this year: **₹60.00**"),
    ("How much did I sell today?", "Sales today: **₹60.00**"),
    ("How much sugar did I sell in December?", "20 kg sold in December 2026"),
    ("december mein kitni cheeni bechi", "20 kg sold in December 2026"),
    ("How much sugar did Khan Caterers buy in December?", "15 kg sold to **Khan Caterers** in December 2026"),
    ("How much did I sell to Khan Caterers in December?", "Sales to **Khan Caterers** in December 2026: **₹900.00**"),
    ("How much did I sell to Raju in December?", "couldn't find anyone called “Raju”"),
    ("How much did I pay suppliers last month?", "Paid to suppliers in December 2026: **₹2,500.00**"),
    ("How much did I spend on rent in December?", "Rent in December 2026: **₹14,000.00**"),
    ("What were my expenses in November?", "No sales or expenses are recorded in your book in November 2026."),
    ("How much did I sell in March 2027?", "still to come"),
    ("How much did I sell on 31 Feb?", "date doesn't exist"),
])
def test_the_period_asked_about_is_the_one_answered(ask, message, says):
    assert says in ask(message)


def test_a_month_before_the_book_began_comes_from_the_bank_statement(ask):
    csv = "Date,Narration,Withdrawal,Deposit,Balance\n02/11/2026,SHOP RENT,14000,,86000\n05/11/2026,NEFT MAHAVIR WHOLESALE,1000,,85000\n"
    text = ask("What were my expenses in November?", [{"name": "b.csv", "text": csv}])
    assert "November 2026" in text and "15,000" in text and "today" not in text


def test_a_figure_that_could_be_rupees_is_never_a_year():
    for text in ("sale return 2000", "sale 2026", "aaj 2026 ki bikri", "may I sell 5 bags", "march past"):
        found = reading.find_period(text)
        assert found is None or found[0].get("start_date", "")[5:] != "01-01" or found[0]["start_date"] == found[0]["end_date"], text


def test_counter_sales_are_not_sold_to_a_dash(ask):
    assert "1 kg sold at the counter on 01 Jan 2027" in ask("How much sugar is left?")


def test_hinglish_replies_are_whole(ask):
    for m in ("How much did I sell in December?", "sales in the last 30 days", "How much did I sell on 7 Dec?", "How much sugar did I sell in December?",
              "How much did I sell to Khan Caterers in December?", "How much did I pay suppliers last month?", "How much did I spend on rent in December?",
              "What were my expenses in November?", "How much sugar is left?", "total sales this year", "How much sugar did Khan Caterers buy in November?"):
        text = ask(m, lang="hinglish")
        for english in ("Sales", "sold", "Expenses", "recorded", "entries saved", "Paid to", "Last movement", "Returned"):
            assert english not in text, (m, text)
