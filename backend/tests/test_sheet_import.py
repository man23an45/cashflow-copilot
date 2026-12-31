"""Spreadsheet import (Notion #43): preview with per-row status, one slip, undo."""
import base64
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.importers.sheet import SheetError, check_rows
from app.ledger import book as L
from app.ledger.sample import sample_book

ITEMS = b"Item,Unit,Stock,Reorder level\nJaggery,bags,14,10\nMaggi noodles,cartons,20,5\nSugar,bags,5,2\n" \
        b"Jaggery,bags,3,1\nRin soap,,10,2\nParle-G,boxes,-3,0\n"
PEOPLE = b"Name,Type,Phone,Old dues\nRamesh Kumar,customer,98765 43210,\"8,000\"\nShree Ganesh,supplier,,12000\n" \
         b"Sharma Stores,customer,,0\nAnita,wholesaler,,0\nVijay,customer,12345,0\n"


def test_items_preview_statuses():
    r = check_rows(sample_book(), "items.csv", ITEMS)
    assert r["kind"] == "items" and r["counts"] == {"new": 2, "skip": 2, "error": 2}
    st = {x["row"]: (x["status"], x["reason"]) for x in r["rows"]}
    assert st[4] == ("skip", "already in your book") and st[5] == ("skip", "repeated in this file")
    assert st[6][0] == "error" and "unit is missing" in st[6][1]
    assert st[7] == ("error", "Stock can't be negative")


def test_people_preview_statuses():
    r = check_rows(sample_book(), "people.csv", PEOPLE)
    assert r["kind"] == "parties" and r["counts"] == {"new": 3, "skip": 1, "error": 1}
    # an unclear phone number no longer loses the person and their dues
    assert r["new"][2]["name"] == "Vijay" and r["new"][2]["phone"] == ""
    assert r["new"][0] == {"name": "Ramesh Kumar", "kind": "customer", "phone": "9876543210", "dues": "8000"}


def test_excel_file_reads_the_same():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for row in [["Item", "Unit", "Stock", "Reorder level"], ["Jaggery", "bags", 14, 10], ["Maggi noodles", "cartons", 20, None]]:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    r = check_rows(L.Book(), "items.xlsx", buf.getvalue())
    assert r["counts"]["new"] == 2 and r["new"][1]["reorder"] == "0"


@pytest.mark.parametrize("name, data, msg", [
    ("x.docx", b"a", "csv, .xlsx or .pdf"),
    ("x.pdf", b"a", "couldn.t read that PDF"),
    ("x.csv", b"Item,Unit\n", "at least one row"),
    ("x.csv", b"Foo,Bar\n1,2\n", "couldn't tell what this file holds"),
    ("x.csv", b"Item,Unit\n" + b"a,bags\n" * 501, "at most 500"),
])
def test_bad_files(name, data, msg):
    with pytest.raises(SheetError, match=msg):
        check_rows(L.Book(), name, data)


def test_import_saves_once_and_undo_restores():
    b = sample_book()
    r = check_rows(b, "items.csv", ITEMS)
    b2, e = L.commit(b, L.prepare_import(b, r["kind"], r["new"], "items.csv"))
    assert L.stock_of(b2, L.find_item(b2, "jaggery").sku) == 14 and len(b2.log) == 1
    with pytest.raises(L.LedgerError, match="Already in your book now"):          # importing the same file again
        L.commit(b2, L.prepare_import(b, r["kind"], r["new"], "items.csv"),
                 now=datetime.now(timezone.utc) + timedelta(minutes=30))
    undo = L.prepare_correction(b2, e.id)
    assert "Removes from your items: Jaggery, Maggi noodles" in undo.lines
    b3, _ = L.commit(b2, undo, now=datetime.now(timezone.utc) + timedelta(minutes=20))
    assert len(L.effective(b3).items) == len(b.items)


def test_people_import_adds_dues_and_blocks_undo_once_used():
    b = sample_book()
    r = check_rows(b, "people.csv", PEOPLE)
    b2, e = L.commit(b, L.prepare_import(b, r["kind"], r["new"], "people.csv"))
    assert L.balances_summary(b2)["customers_owe_you"]["value"] == "103500.00"    # 95,500 + 8,000
    assert L.balances_summary(b2)["you_owe_suppliers"]["value"] == "46000.00"     # 34,000 + 12,000
    b3, _ = L.commit(b2, L.prepare_payment(b2, "Ramesh Kumar", 3000, "in"), now=datetime.now(timezone.utc) + timedelta(minutes=20))
    with pytest.raises(L.LedgerError, match="Cancel that payment first|already has other entries"):
        L.prepare_correction(b3, e.id)


def test_api_preview_guest_then_confirm():
    from app.chat.rules import RulesProvider as RP
    c = TestClient(create_app(provider_factory=lambda s: RP(ToolRunner(s)), hybrid=False))
    book = c.get("/api/ledger/sample").json()
    r = c.post("/api/import/preview", json={"filename": "items.csv", "content_b64": base64.b64encode(ITEMS).decode(),
                                            "book": book})
    assert r.status_code == 200
    j = r.json()
    assert j["counts"]["new"] == 2 and j["pending"]["action"] == "import_rows" and "Nothing is saved" in j["reply"]
    saved = c.post("/api/ledger/confirm", json={"book": book, "pending": j["pending"]}).json()
    assert len(saved["book"]["items"]) == len(book["items"]) + 2
    bad = c.post("/api/import/preview", json={"filename": "x.docx", "content_b64": "YQ==", "book": book})
    assert bad.status_code == 400 and "csv, .xlsx or .pdf" in bad.json()["detail"]
    assert c.post("/api/import/preview", json={"filename": "x.csv", "content_b64": "%%%", "book": book}).status_code == 400


def test_chat_can_undo_an_import():
    b = sample_book()
    r = check_rows(b, "items.csv", ITEMS)
    b2, e = L.commit(b, L.prepare_import(b, r["kind"], r["new"], "items.csv"))
    runner = ToolRunner(__import__("app.store", fromlist=["TransactionStore"]).TransactionStore(book=b2))
    RulesProvider(runner).respond([{"role": "user", "content": f"undo {e.id}"}])
    assert runner.pending.action == "correction" and runner.pending.data["reverses"] == e.id
