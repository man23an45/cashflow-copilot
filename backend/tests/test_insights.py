"""Insights (Notion #45): figures checked by hand against the sample shop."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.overview import build_insights

DAY = date(2026, 12, 7)


def test_top_items_and_days_left():
    o = build_insights(sample_book(), [], as_of=DAY)
    top = {r["item"]: r for r in o["top_items"]}
    assert top["Sunflower oil"]["sold_30d"] == "27" and top["Sunflower oil"]["in_stock"] == "13"
    assert top["Sunflower oil"]["days_left"] == 14                 # 13 ÷ (27/30 a day) = 14.4
    assert o["top_items"][0]["item"] == "Basmati rice"             # most sold: 28 cartons


def test_week_and_runs_out_soon_after_today_sales():
    b = sample_book()
    now = datetime.now(timezone.utc)
    b = L.commit(b, L.prepare_cash_sale(b, item="sunflower oil", qty=10, rate=2300, on=DAY.isoformat()), now=now)[0]
    b = L.commit(b, L.prepare_expense(b, 2000, "electricity", on=DAY.isoformat()), now=now + timedelta(minutes=20))[0]
    o = build_insights(b, [], as_of=DAY)
    assert o["week"]["sales"]["value"] == "23000.00"                # 10 × 2,300
    assert o["days"][-1]["sales"]["value"] == "23000.00" and len(o["days"]) == 7
    oil = next(r for r in o["runs_out_soon"] if r["item"] == "Sunflower oil")
    assert oil["in_stock"] == "3" and oil["days_left"] == 2          # 3 ÷ (37/30) = 2.4
    assert o["expenses_month"] == [{"category": "Electricity & utilities", "amount": {"value": "2000.00", "display": "₹2,000.00"}}]


def test_slow_payers():
    o = build_insights(sample_book(), [], as_of=date(2026, 12, 20))
    reddy = next(x for x in o["slow_payers"] if x["party"] == "Reddy Supermart")
    assert reddy["amount"]["value"] == "27000.00" and reddy["oldest_days"] == 25     # due 25 Nov → 20 Dec


def test_no_book_and_api():
    assert build_insights(None, [])["has_book"] is False
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    r = c.post("/api/insights", json={"book": book, "statements": []})
    assert r.status_code == 200 and len(r.json()["days"]) == 7
