"""Where the shop keeps its books: one book only (copilot or mirror), balance refresh,
the one-time move of old balances, and Tally / Zoho Books exports."""
import base64
import csv
import io
import zipfile
from datetime import date
from decimal import Decimal
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from app import exporters
from app.api.main import create_app
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import sample_book

PARTY_FILE = b"Name,Type,Phone,Old dues\nSharma Stores,customer,,40000\nGupta Kirana,customer,,20000\n" \
             b"Reddy Supermart,customer,,27000\nNew Bharat Stores,customer,,5000\n"


@pytest.fixture()
def client():
    return TestClient(create_app(provider_factory=lambda store: RulesProvider(ToolRunner(store)), hybrid=True))


def _mirror(book=None, software="khatabook"):
    b = book or sample_book()
    return b.model_copy(update={"setup": L.BookSetup(software=software, mode="mirror")})


def _owed(book, name):
    v = L.effective(book)
    return L._owed(v, L._known(v, name))


def _preview(client, book, data=PARTY_FILE, name="khatabook.csv", move=False):
    return client.post("/api/import/preview", json={"filename": name, "content_b64": base64.b64encode(data).decode(),
                                                    "book": book.model_dump(mode="json"), "move": move})


def _confirm(client, book, pending):
    r = client.post("/api/ledger/confirm", json={"book": book.model_dump(mode="json"), "pending": pending})
    assert r.status_code == 200, r.text
    return L.Book.model_validate(r.json()["book"])


# ---- one book only ------------------------------------------------------------------------
def test_mirror_mode_never_offers_a_slip_for_a_sale(client):
    b = _mirror()
    r = client.post("/api/chat", json={"message": "Sold 2 bags of sugar to Sharma Stores on credit at 2100",
                                       "book": b.model_dump(mode="json"), "free_only": True}).json()
    assert r["pending"] is None
    assert "Khatabook" in r["reply"] and "second book" in r["reply"]
    # the same message in copilot mode does prepare a slip
    r = client.post("/api/chat", json={"message": "Sold 2 bags of sugar to Sharma Stores on credit at 2100",
                                       "book": sample_book().model_dump(mode="json"), "free_only": True}).json()
    assert r["pending"] and r["pending"]["action"] == "sell_goods"


def test_mirror_mode_refuses_to_save_even_a_signed_slip():
    b = sample_book()
    p = L.prepare_payment(b, "Sharma Stores", 1000, "in")
    with pytest.raises(L.LedgerError, match="main book is in Khatabook"):
        L.commit(_mirror(b), p)


def test_questions_still_work_in_mirror_mode(client):
    r = client.post("/api/chat", json={"message": "How much does Sharma Stores owe?",
                                       "book": _mirror().model_dump(mode="json"), "free_only": True}).json()
    assert r["pending"] is None and "36,000" in r["reply"]


# ---- balance refresh (mirror) -----------------------------------------------------------------
def test_mirror_reimport_updates_balances_up_and_down_and_undo_restores(client):
    b = _mirror()
    r = _preview(client, b).json()
    st = {x["name"]: x["status"] for x in r["rows"]}
    assert st == {"Sharma Stores": "update", "Gupta Kirana": "update", "Reddy Supermart": "skip",
                  "New Bharat Stores": "new"}
    assert r["counts"] == {"new": 1, "update": 2, "skip": 1, "error": 0}
    assert "₹36,000.00 → ₹40,000.00" in next(x["detail"] for x in r["rows"] if x["name"] == "Sharma Stores")
    after = _confirm(client, b, r["pending"])
    assert _owed(after, "Sharma Stores") == Decimal("40000")       # went up: a balance invoice
    assert _owed(after, "Gupta Kirana") == Decimal("20000")        # went down: a balance payment
    assert _owed(after, "Reddy Supermart") == Decimal("27000")
    assert _owed(after, "New Bharat Stores") == Decimal("5000")
    # the same file again: nothing to change
    again = _preview(client, after).json()
    assert again["pending"] is None and again["counts"]["update"] == 0
    # undo the whole refresh as one correction
    entry = after.log[-1].id
    fixed = L.commit(after, L.prepare_correction(after, entry))[0]
    assert _owed(fixed, "Sharma Stores") == Decimal("36000") and _owed(fixed, "Gupta Kirana") == Decimal("32500")


def test_copilot_mode_never_overwrites_its_own_balances(client):
    r = _preview(client, sample_book()).json()
    assert "update" not in r["counts"]
    assert {x["name"]: x["status"] for x in r["rows"]}["Sharma Stores"] == "skip"
    assert [x["name"] for x in r["new"]] == ["New Bharat Stores"]


def test_refresh_rejects_a_stale_slip():
    b = _mirror()
    from app.importers.sheet import check_rows
    res = check_rows(L.effective(b), "k.csv", PARTY_FILE, refresh=True)
    p = L.prepare_import(L.effective(b), "parties", res["new"], "k.csv", updates=res["updates"])
    moved = L.commit(sample_book(), L.prepare_payment(sample_book(), "Sharma Stores", 1000, "in"))[0]
    with pytest.raises(L.LedgerError, match="balance changed"):
        L.commit(_mirror(moved), p)


# ---- one-time move of balances ----------------------------------------------------------------
def test_move_balances_once_then_refused_until_undone(client):
    empty = L.Book(business="New shop", setup=L.BookSetup(software="khatabook", mode="copilot"))
    r = _preview(client, empty, move=True).json()
    assert r["pending"]["summary"].startswith("Moved balances from Khatabook: 4 customers and suppliers")
    after = _confirm(client, empty, r["pending"])
    assert L.balances_moved(after).id == "E0001"
    assert _owed(after, "Sharma Stores") == Decimal("40000")
    again = _preview(client, after, move=True)
    assert again.status_code == 409 and "already moved here (entry E0001)" in again.json()["detail"]
    undone = L.commit(after, L.prepare_correction(after, "E0001"))[0]
    assert L.balances_moved(undone) is None
    assert _preview(client, undone, move=True).status_code == 200


def test_move_needs_a_party_report(client):
    r = _preview(client, L.Book(), data=b"Item,Unit,Stock,Reorder level\nSugar,bags,5,2\n", name="stock.csv", move=True)
    assert r.status_code == 400 and "party report" in r.json()["detail"]


def test_setup_endpoint_guest(client):
    r = client.post("/api/books/setup", json={"software": "tally", "mode": "copilot",
                                              "book": sample_book().model_dump(mode="json")}).json()
    assert r["book"]["setup"] == {"software": "tally", "mode": "copilot", "upi_id": None}


# ---- exports ------------------------------------------------------------------------------------
def _book_with_entries():
    b = sample_book()
    for p in (L.prepare_sale(b, "Sugar", 2, "Sharma Stores", rate=2100),
              L.prepare_payment(b, "Gupta Kirana", 5000, "in"),
              L.prepare_cash_sale(b, 450, method="upi"),
              L.prepare_expense(b, 300, "electricity bill")):
        b = L.commit(b, p)[0]
    return b


def _unzip(data: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n).decode() for n in z.namelist()}


def test_tally_export_is_valid_xml_and_every_voucher_balances():
    b = _book_with_entries()
    name, data = exporters.tally(b)
    files = _unzip(data)
    assert name.startswith("tally-export-") and set(files) == {"masters.xml", "vouchers.xml", "README.txt"}
    vouchers = ET.fromstring(files["vouchers.xml"]).findall(".//VOUCHER")
    assert len(vouchers) == len(L.effective(b).invoices) - sum(1 for i in b.invoices if i.id.startswith("OB")) \
        + len(b.payments) + len(b.cash_sales) + len(b.expenses)
    for v in vouchers:
        amounts = [Decimal(a.text) for a in v.findall(".//AMOUNT")]
        assert sum(amounts) == 0 and len(amounts) == 2
        assert v.find("DATE").text.isdigit() and len(v.find("DATE").text) == 8
    kinds = [v.get("VCHTYPE") for v in vouchers]
    assert {"Sales", "Receipt", "Payment"} <= set(kinds)
    masters = ET.fromstring(files["masters.xml"]).findall(".//LEDGER")
    names = {m.get("NAME") for m in masters}
    assert {"Sharma Stores", "Patel Traders", "Sales Account", "Electricity & Utilities Expenses"} <= names
    assert "Sundry Creditors" in {m.find("PARENT").text for m in masters if m.get("NAME") == "Patel Traders"}


def test_cancelled_entries_are_not_exported():
    b = _book_with_entries()
    sale = next(e.id for e in b.log if e.action == "sell_goods")
    b = L.commit(b, L.prepare_correction(b, sale))[0]
    v = ET.fromstring(_unzip(exporters.tally(b)[1])["vouchers.xml"]).findall(".//VOUCHER")
    assert not any(x.find("VOUCHERNUMBER").text == f"INV-{sale}" for x in v)
    inv = list(csv.DictReader(io.StringIO(_unzip(exporters.zoho(b)[1])["invoices.csv"])))
    assert not any(r["Invoice Number"] == f"INV-{sale}" for r in inv)


def test_zoho_export_files_and_counter_sale_is_invoice_plus_payment():
    b = _book_with_entries()
    files = _unzip(exporters.zoho(b)[1])
    assert set(files) == {"invoices.csv", "payments_received.csv", "bills.csv", "vendor_payments.csv",
                          "expenses.csv", "credit_notes.csv", "vendor_credits.csv", "journals.csv", "README.txt"}
    inv = list(csv.DictReader(io.StringIO(files["invoices.csv"])))
    pay = list(csv.DictReader(io.StringIO(files["payments_received.csv"])))
    cs = next(c for c in b.cash_sales)
    assert any(r["Invoice Number"] == f"CS-{cs.id}" and r["Customer Name"] == exporters.WALK_IN for r in inv)
    assert any(r["Invoice Number"] == f"CS-{cs.id}" and r["Payment Mode"] == "Bank Transfer" for r in pay)
    sale = next(e.id for e in b.log if e.action == "sell_goods")
    credit = next(r for r in inv if r["Invoice Number"] == f"INV-{sale}")
    assert credit["Item Name"] == "Sugar" and Decimal(credit["Quantity"]) * Decimal(credit["Item Price"]) == Decimal("4200.00")
    exp = list(csv.DictReader(io.StringIO(files["expenses.csv"])))
    assert exp and exp[0]["Amount"] == "300.00"


def test_export_date_range_and_mirror_refused(client):
    b = _book_with_entries()
    files = _unzip(exporters.zoho(b, start=date(2000, 1, 1), end=date(2000, 1, 31))[1])
    assert len(list(csv.DictReader(io.StringIO(files["invoices.csv"])))) == 0
    r = client.post("/api/export", json={"app": "zoho", "book": b.model_dump(mode="json")}).json()
    assert r["filename"].endswith(".zip") and base64.b64decode(r["content_b64"])[:2] == b"PK"
    r = client.post("/api/export", json={"app": "tally", "book": _mirror(b).model_dump(mode="json")})
    assert r.status_code == 409
