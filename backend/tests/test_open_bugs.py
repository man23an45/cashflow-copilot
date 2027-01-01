"""The bugs left open after setting up the demo general store, and stock refresh for shops whose main book is elsewhere."""
import base64
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.engine.forecast import payee_name
from app.ledger import book as L

NOW = date(2027, 1, 1)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("LEDGER_SECRET", "test-only-test-only-test-only-test")
    for where in ("app.clock.today", "app.chat.reading._today", "app.ledger.book._today", "app.chat.rules._today"):
        monkeypatch.setattr(where, lambda: NOW)
    return TestClient(create_app())


def _book(mode="copilot"):
    sold = [("2026-12-07", "S", 15), ("2026-12-20", "S", 10), ("2026-12-21", "M", 30), ("2026-11-03", "M", 90)]
    return L.Book.model_validate({
        "business": "t", "setup": {"software": "vyapar" if mode == "mirror" else "none", "mode": mode},
        "items": [{"sku": "S", "name": "Sugar (loose)", "unit": "kg", "reorder_level": 5}, {"sku": "M", "name": "Milk 500 ml", "unit": "packs", "reorder_level": 5},
                  {"sku": "R", "name": "Rice", "unit": "bags", "reorder_level": 0}],
        "parties": [{"name": "Khan", "kind": "customer"}],
        "movements": [*({"id": f"O{s}", "date": "2026-11-01", "type": "opening", "sku": s, "qty": 200} for s in "SMR"),
                      *({"id": f"E{n}", "date": d, "type": "sold", "sku": s, "qty": q, "party": "Khan"} for n, (d, s, q) in enumerate(sold, 1))]})


def _ask(api, m, lang="en"):
    r = api.post("/api/chat", json={"message": m, "book": _book().model_dump(mode="json"), "history": [], "lang": lang}).json()
    assert r["pending"] is None
    return r["reply"]


@pytest.mark.parametrize("m", ["What sells most?", "what are my best selling items", "top sellers", "sabse zyada kya bikta hai?", "kaunsa item sabse zyada bikta hai"])
def test_what_sells_most(api, m):
    """Last 30 days (3 Dec to 1 Jan): milk 30, sugar 15 + 10 = 25; November's 90 doesn't count."""
    text = _ask(api, m)
    assert text.index("Milk 500 ml: **30 packs**") < text.index("Sugar (loose): **25 kg**") and "Rice" not in text


def test_what_sold_most_in_a_month(api):
    text = _ask(api, "What sold most in November?")
    assert "in November 2026" in text and "**90 packs** sold, 80 left" in text and "Sugar" not in text
    hi = _ask(api, "What sold most in November?", "hinglish")
    assert "sabse zyada bika" in hi and "sold" not in hi and "left" not in hi


def test_a_quantity_in_a_question_is_not_a_bank_summary(api):
    assert _ask(api, "Sold 20 bags in December?").startswith("Which item?")
    assert "25 kg sold in December 2026" in _ask(api, "Sold 20 kg of sugar in December?")


def test_short_forms_keep_their_capitals():
    assert [payee_name(x) for x in ("CITY FMCG DISTRIBUTORS", "TERM LOAN EMI", "SHOP RENT SHUTTER", "HDFC CREDIT CARD", "JIO PREPAID")] == \
        ["City FMCG Distributors", "Term Loan EMI", "Shop Rent Shutter", "HDFC Credit Card", "Jio Prepaid"]


# ---- the other app is the main book: its stock report brings the stock here in line
CSV = "Item,Unit,Stock,Reorder level\nSugar (loose),kg,160.5,5\nMilk 500 ml,packs,100,5\nRice,bags,200,0\nNew dal,kg,7,2\n"


def _preview(api, book, csv=CSV, lang="en"):
    return api.post("/api/import/preview", json={"book": book.model_dump(mode="json"), "filename": "stock.csv", "lang": lang,
                                                 "content_b64": base64.b64encode(csv.encode()).decode()}).json()


def test_stock_goes_up_and_down_to_match_the_report(api):
    """Sugar 200 - 25 = 175 → 160.5; milk 200 - 120 = 80 → 100; rice unchanged; dal is new."""
    book = _book("mirror")
    p = _preview(api, book)
    assert p["counts"] == {"new": 1, "update": 2, "skip": 1, "error": 0} and "2 stock counts to update" in p["reply"]
    assert [r["detail"] for r in p["rows"] if r["status"] == "update"] == ["175 → 160.5 kg", "80 → 100 packs"]
    assert "Sugar (loose): 175 → 160.5 kg" in p["pending"]["lines"] and "Stock counts updated: 2" in p["pending"]["lines"]
    new, entry = L.commit(book, L.Pending.model_validate(p["pending"]))
    assert [L.stock_of(new, s) for s in "SMR"] == [Decimal("160.5"), 100, 200]
    assert all(m.qty > 0 for m in new.movements)                         # what the database requires
    assert L.top_sellers(new, date(2026, 12, 1), NOW) == L.top_sellers(book, date(2026, 12, 1), NOW)        # a count is not a sale
    assert L.stock_report(new, new.items[0])["last_movement"]["type"] == "taken off by a stock update"
    assert _preview(api, new)["counts"] == {"new": 0, "update": 0, "skip": 4, "error": 0}
    undone, _ = L.commit(new, L.prepare_correction(new, entry.id))
    assert [L.stock_of(L.effective(undone), s) for s in "SMR"] == [175, 80, 200]


def test_stock_that_changed_since_the_check_is_not_overwritten(api):
    book = _book("mirror")
    p = L.Pending.model_validate(_preview(api, book)["pending"])
    book.movements.append(L.Movement(id="X", date=NOW, type="received", sku="S", qty=5))
    with pytest.raises(L.LedgerError, match="stock changed since"):
        L.commit(book, p)


def test_rows_that_cannot_be_compared_are_problems_not_guesses(api):
    p = _preview(api, _book("mirror"), "Item,Unit,Stock\nRice,cartons,5\nMilk 500 ml,packs,-3\nSugar (loose),kg,\n")
    assert [r["status"] for r in p["rows"]] == ["error", "error", "skip"] and p["pending"] is None
    assert "counted in bags in your book but cartons in the file" in p["rows"][0]["reason"]


def test_a_shop_that_keeps_its_book_here_is_never_overwritten(api):
    p = _preview(api, _book())
    assert p["counts"] == {"new": 1, "skip": 3, "error": 0}


def test_stock_update_in_hinglish(api):
    p = _preview(api, _book("mirror"), lang="hinglish")
    assert "2 items ka stock badlega" in p["reply"] and "Stock badla: 2" in p["pending"]["lines"]


def test_the_records_check_says_yes_or_no_only(monkeypatch):
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://u:topsecret@127.0.0.1:1/x")
    monkeypatch.setattr("app.config.storage_enabled", lambda: True)
    r = TestClient(create_app()).get("/api/health/records")
    assert r.status_code == 503 and "topsecret" not in r.text and "127" not in r.text


def test_the_app_never_uses_the_servers_own_date():
    """On a server in UTC, date.today() is yesterday until 5:30 am in India. app/clock.py is the only clock."""
    from pathlib import Path
    app = Path(__file__).resolve().parents[1] / "app"
    used = [str(f.relative_to(app)) for f in app.rglob("*.py") if "date.today()" in f.read_text() or "datetime.now()" in f.read_text()]
    assert used == []
