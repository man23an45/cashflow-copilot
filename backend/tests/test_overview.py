"""Today overview: every figure must equal what the ledger / engine functions return."""
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.engine.forecast import forecast
from app.ledger import book as ledger
from app.ledger.sample import SAMPLE_BOOK
from app.overview import build_overview
from app.store import TransactionStore

AS_OF = date(2026, 12, 8)
client = TestClient(create_app())


def _book():
    return ledger.Book.model_validate(SAMPLE_BOOK)


def _txs():
    st = client.get("/api/sample").json()
    store = TransactionStore()
    store.add_csv_text(st["text"], source=st["name"])
    return store.transactions


def test_attention_matches_ledger_functions():
    b = _book()
    o = build_overview(b, [], AS_OF)
    low = ledger.low_stock(b)
    assert o["attention"]["low_stock_count"] == len(low)
    assert [r["item"] for r in o["attention"]["low_stock"]] == [r["item"] for r in low][:5]
    assert all(r["usual_supplier"] == x["usual_supplier"] for r, x in zip(o["attention"]["low_stock"], low))
    bal = ledger.balances_summary(b, AS_OF)
    assert o["attention"]["dues"]["to_collect"] == bal["customers_owe_you"]
    assert o["attention"]["dues"]["to_pay"] == bal["you_owe_suppliers"]
    late = lambda rows: max((r["days_overdue"] for r in rows), default=0)
    assert o["attention"]["dues"]["to_pay_oldest_days"] == late(bal["unpaid_purchase_bills"]) > 0
    assert o["attention"]["dues"]["to_collect_oldest_days"] == late(bal["unpaid_sales_invoices"]) > 0
    assert o["attention"]["dues"]["to_collect"]["display"] == "₹95,500.00"   # hand-checked (acceptance)


def test_overdue_totals_are_sums_of_overdue_invoices():
    b = _book()
    dues = build_overview(b, [], AS_OF)["attention"]["dues"]
    rows = [r for r in ledger.open_invoices(b, "sale", as_of=AS_OF) if r["days_overdue"] > 0]
    assert Decimal(dues["to_collect_overdue"]["value"]) == sum(Decimal(r["outstanding"]["value"]) for r in rows)
    assert dues["to_collect_overdue_count"] == len(rows)


def test_follow_ups_group_by_party_and_keep_order():
    b = _book()
    o = build_overview(b, [], AS_OF)
    raw = ledger.follow_ups(b, AS_OF)
    assert {p["party"] for p in o["attention"]["follow_ups"]} == {r["party"] for r in raw}
    assert o["attention"]["follow_ups"][0]["days_overdue"] == max(r["days_overdue"] for r in raw)


def test_cash_only_with_statements_and_matches_forecast():
    b = _book()
    assert build_overview(b, [], AS_OF)["cash"] is None
    txs = _txs()
    cash = build_overview(b, txs, AS_OF)["cash"]
    f = forecast(txs, days=30)
    assert Decimal(cash["balance"]["value"]) == f.start_balance
    assert Decimal(cash["lowest_balance"]["value"]) == f.lowest_balance
    assert cash["min_balance_alert"] is None and cash["first_breach_on"] is None   # owner set no level


def test_min_balance_alert_is_the_owners_level():
    cash = build_overview(_book(), _txs(), AS_OF, Decimal("500000"))["cash"]
    assert cash["min_balance_alert"]["display"] == "₹5,00,000.00"
    assert cash["first_breach_on"] == "2026-12-14"


def test_guest_without_book_and_read_only():
    o = build_overview(None, [], AS_OF)
    assert o["attention"] is None and o["recent_entries"] == [] and o["cash"] is None
    b = _book()
    before = b.model_dump_json()
    build_overview(b, _txs(), AS_OF)
    assert b.model_dump_json() == before


def test_recent_entries_newest_first_without_internal_fields():
    b = _book()
    p = ledger.prepare_receive(b, "Basmati rice", 10, supplier="Patel Traders")
    b, e1 = ledger.commit(b, p)
    p = ledger.prepare_sale(b, "Sugar", 2, customer="Gupta Kirana")
    b, e2 = ledger.commit(b, p)
    rec = build_overview(b, [], AS_OF)["recent_entries"]
    assert [r["id"] for r in rec] == [e2.id, e1.id]
    assert "fingerprint" not in rec[0] and "pending_id" not in rec[0]


def test_endpoint():
    r = client.post("/api/overview", json={"book": SAMPLE_BOOK, "statements": [client.get("/api/sample").json()],
                                           "as_of": "2026-12-08", "min_balance": 500000})
    assert r.status_code == 200
    d = r.json()
    assert d["has_book"] and d["has_statements"] and d["cash"]["first_breach_on"] == "2026-12-14"
    assert client.post("/api/overview", json={}).json()["attention"] is None


# ---- Records ---------------------------------------------------------------------
from app.overview import build_records


def _store(with_statement=True):
    s = TransactionStore()
    if with_statement:
        st = client.get("/api/sample").json()
        s.add_csv_text(st["text"], source=st["name"])
    return s


def test_records_stock_and_parties_match_ledger():
    b = _book()
    r = build_records(b, _store(False), AS_OF)
    assert [s["item"] for s in r["stock"]] == [i.name for i in b.items]
    rice = next(s for s in r["stock"] if s["item"] == "Basmati rice")
    assert rice["quantity"] == "32" and rice["below_reorder_level"] is False
    for p in r["parties"]:
        party = next(x for x in b.parties if x.name == p["party"])
        bal = ledger.party_balance(b, party, AS_OF)
        assert p["balance"] == (bal.get("owes_you") or bal.get("you_owe"))
    owed = sum(Decimal(p["balance"]["value"]) for p in r["parties"] if p["kind"] == "customer")
    assert owed == Decimal("95500.00")     # same hand-checked figure as acceptance
    assert r["cash"] is None


def test_records_cash_reuses_chat_tools():
    r = build_records(_book(), _store(), AS_OF)
    assert r["cash"]["position"]["balance"]["display"] == "₹5,18,359.25"
    assert r["cash"]["forecast"]["lowest_balance"]["display"] == "₹4,91,154.02"
    assert r["cash"]["recurring"]["items"]


def test_records_entries_full_log_newest_first():
    b = _book()
    b, e1 = ledger.commit(b, ledger.prepare_receive(b, "Sugar", 5, supplier="Mehta Agro"))
    r = build_records(b, _store(False), AS_OF)
    assert r["entries"][0]["id"] == e1.id and "fingerprint" not in r["entries"][0]


def test_records_endpoint_guest():
    d = client.post("/api/records", json={}).json()
    assert d["stock"] == [] and d["cash"] is None


def test_overview_shows_today_sales_and_expenses():
    from datetime import datetime, timedelta, timezone
    from app.ledger import book as L
    from app.ledger.sample import sample_book
    from app.overview import build_overview
    b = sample_book()
    b = L.commit(b, L.prepare_cash_sale(b, amount=3500, method="upi"))[0]
    b = L.commit(b, L.prepare_expense(b, 2000, "electricity"), now=datetime.now(timezone.utc) + timedelta(minutes=20))[0]
    d = build_overview(b, [])["today"]
    assert d["sales_total"]["display"] == "₹3,500.00" and d["expenses_total"]["display"] == "₹2,000.00"
    assert d["counts"] == {"counter_sales": 1, "credit_invoices": 0, "expenses": 1, "returns": 0, "taken_home": 0}


def test_yesterdays_sales_sit_beside_todays_and_are_never_mixed_in():
    from datetime import timedelta
    from app.ledger.sample import sample_book
    b = sample_book()
    b = ledger.commit(b, ledger.prepare_cash_sale(b, amount=3500, method="upi"))[0]
    o = build_overview(b, [], b.cash_sales[-1].date + timedelta(days=1))
    assert o["yesterday"]["sales_total"]["display"] == "₹3,500.00"
    assert o["today"]["sales_total"]["display"] == "₹0.00"
