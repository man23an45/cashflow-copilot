"""Realistic synthetic statements and khata-app reports (tests/fixtures/realistic, made by
scripts/make_realistic_samples.py) go through the importers with exactly the totals the
generator computed on its own."""
import io
import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.importers.csv_importer import import_csv_text
from app.importers.sheet import check_rows
from app.importers.statement_files import StatementFileError, to_statement_csv
from app.ledger.book import Book

F = Path(__file__).parent / "fixtures" / "realistic"
E = json.loads((F / "expected.json").read_text())
client = TestClient(app)


def totals(name):
    text, _ = to_statement_csv(name, (F / name).read_bytes())
    txs = import_csv_text(text, name).transactions
    return (len(txs), sum(t.amount for t in txs if t.amount > 0), -sum(t.amount for t in txs if t.amount < 0), txs)


@pytest.mark.parametrize("name", ["bank_sbi_style.xlsx", "bank_axis_style.csv", "bank_kotak_style.csv",
                                  "bank_statement_table.pdf", "bank_statement_textonly.pdf"])
def test_bank_statements_match_generator(name):
    n, tin, tout, txs = totals(name)
    assert n == E["bank"]["rows"]
    assert tin == Decimal(E["bank"]["money_in"]) and tout == Decimal(E["bank"]["money_out"])
    assert txs[0].date.isoformat() == E["bank"]["first"] and txs[-1].date.isoformat() == E["bank"]["last"]
    assert txs[-1].balance == Decimal(E["bank"]["closing"])


@pytest.mark.parametrize("name", ["upi_phonepe_style.pdf", "upi_gpay_style.pdf", "upi_paytm_style.xlsx"])
def test_upi_statements_match_generator(name):
    n, tin, tout, _ = totals(name)
    assert (n, tin, tout) == (E["upi"]["rows"], Decimal(E["upi"]["money_in"]), Decimal(E["upi"]["money_out"]))


@pytest.mark.parametrize("name", ["khata_khatabook_style_customers.pdf", "khata_vyapar_style_all_parties.xlsx"])
def test_khata_party_reports(name):
    r = check_rows(Book(), name, (F / name).read_bytes())
    assert r["kind"] == "parties" and r["counts"]["new"] == E["khata"]["people"] and r["counts"]["error"] == 0
    owed = sum(Decimal(n["dues"]) for n in r["new"] if n["kind"] == "customer")
    owe = sum(Decimal(n["dues"]) for n in r["new"] if n["kind"] == "supplier")
    assert owed == Decimal(E["khata"]["owed_to_you"]) and owe == Decimal(E["khata"]["you_owe"])
    assert any(x["status"] == "skip" and x["reason"] == "total row" for x in r["rows"])


def test_vyapar_stock_summary():
    r = check_rows(Book(), "s.xlsx", (F / "khata_vyapar_style_stock_summary.xlsx").read_bytes())
    assert r["kind"] == "items" and r["counts"]["new"] == E["khata"]["items"]
    assert "no unit column" in r["rows"][0]["detail"]


def test_parse_endpoint_accepts_excel_and_pdf_and_warns_on_upi():
    for name in ["bank_sbi_style.xlsx", "bank_statement_table.pdf"]:
        r = client.post("/api/statements/parse", files={"file": (name, (F / name).read_bytes())})
        assert r.status_code == 200 and r.json()["imported"] == E["bank"]["rows"]
        assert not any("UPI app" in w for w in r.json()["warnings"])
    r = client.post("/api/statements/parse", files={"file": ("p.pdf", (F / "upi_phonepe_style.pdf").read_bytes())})
    assert r.status_code == 200 and "counted twice" in r.json()["warnings"][0]


def _pdf(encrypt=False, text=True):
    from pypdf import PdfWriter
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    if text:
        c.drawString(50, 800, "Nothing here looks like a statement")
    c.save()
    if not encrypt:
        return buf.getvalue()
    w = PdfWriter(clone_from=io.BytesIO(buf.getvalue()))
    w.encrypt("1234")
    out = io.BytesIO(); w.write(out)
    return out.getvalue()


def test_plain_errors():
    with pytest.raises(StatementFileError, match="password"):
        to_statement_csv("s.pdf", _pdf(encrypt=True))
    with pytest.raises(StatementFileError, match="scanned"):
        to_statement_csv("s.pdf", _pdf(text=False))
    with pytest.raises(StatementFileError, match="couldn't find transactions"):
        to_statement_csv("s.pdf", _pdf())
    with pytest.raises(StatementFileError, match=".xls files"):
        to_statement_csv("s.xls", b"x")
    r = client.post("/api/statements/parse", files={"file": ("s.docx", b"x")})
    assert r.status_code == 415


def test_text_pdf_sign_comes_from_balance_not_wording():
    # "Paid" wording but the balance went UP: it is money in
    lines = ["01-10-2026 Opening Balance 1,000.00", "02-10-2026 PAID TO SELF REVERSAL 200.00 1,200.00",
             "03-10-2026 CREDIT INTEREST 50.00 1,150.00"]
    from app.importers.statement_files import _text_bank_rows
    rows, notes = _text_bank_rows(lines)
    assert rows[0][3] == "200.00" and rows[1][2] == "50.00" and not notes


# ---- more banks (India + US) and shop software ---------------------------------------------------
INDIAN = ["bank_hdfc_style.csv", "bank_icici_style.xlsx", "bank_pnb_style.csv", "bank_bob_style.xlsx",
          "bank_canara_style.csv", "bank_union_style.csv", "bank_idfc_style.csv"]


@pytest.mark.parametrize("name", INDIAN)
def test_more_indian_banks(name):
    test_bank_statements_match_generator(name)


@pytest.mark.parametrize("name", ["us_chase_style.csv", "us_bofa_style.csv", "us_wellsfargo_style.csv",
                                  "us_citi_style.csv", "us_capitalone_style.csv"])
def test_us_banks_month_first_dates(name):
    n, tin, tout, txs = totals(name)
    assert (n, tin, tout) == (E["us"]["rows"], Decimal(E["us"]["money_in"]), Decimal(E["us"]["money_out"]))
    assert txs[0].date.isoformat() == "2026-10-01" and txs[-1].date.isoformat() == "2026-12-31"


def test_us_statement_is_flagged_as_not_rupees():
    text, _ = to_statement_csv("c.csv", (F / "us_chase_style.csv").read_bytes())
    assert "US bank statement" in import_csv_text(text, "c.csv").warnings[0]
    text, _ = to_statement_csv("h.csv", (F / "bank_hdfc_style.csv").read_bytes())
    assert not import_csv_text(text, "h.csv").warnings


def test_date_order_is_decided_per_file():
    from app.importers.csv_importer import date_order
    assert date_order(["03/04/2026", "13/04/2026"]) == "dmy"        # 13 can only be a day
    assert date_order(["03/04/2026", "03/14/2026"]) == "mdy"        # 14 can only be a day: month first
    assert date_order(["01/02/2026", "02/02/2026", "03/02/2026"]) == "dmy"   # in order either way: India
    assert date_order(["01/02/2026", "02/01/2026", "03/01/2026"]) == "mdy"   # only in order month first


@pytest.mark.parametrize("name", ["soft_tally_style_outstandings.xlsx", "soft_zohobooks_style_contacts.csv",
                                  "soft_mybillbook_style_parties.xlsx"])
def test_accounting_software_people(name):
    r = check_rows(Book(), name, (F / name).read_bytes())
    assert r["kind"] == "parties" and r["counts"]["new"] == E["software"]["people"] and r["counts"]["error"] == 0
    owed = sum(Decimal(n["dues"]) for n in r["new"] if n["kind"] == "customer")
    owe = sum(Decimal(n["dues"]) for n in r["new"] if n["kind"] == "supplier")
    assert (owed, owe) == (Decimal(E["software"]["owed_to_you"]), Decimal(E["software"]["you_owe"]))


@pytest.mark.parametrize("name", ["soft_tally_style_stock_summary.xlsx", "soft_zohobooks_style_items.csv"])
def test_accounting_software_stock(name):
    r = check_rows(Book(), name, (F / name).read_bytes())
    assert r["kind"] == "items" and r["counts"]["new"] == E["software"]["items"] and r["counts"]["error"] == 0
    got = {n["name"]: n for n in r["new"]}
    assert got["Sugar"]["qty"] == "310" and got["Sugar"]["unit"] == "kg"
    assert got["Wheat Atta 10kg"]["unit"] == "bags"


def test_bank_statement_in_people_import_is_redirected():
    from app.importers.sheet import SheetError
    with pytest.raises(SheetError, match="Bank statements instead"):
        check_rows(Book(), "b.csv", (F / "bank_hdfc_style.csv").read_bytes())
