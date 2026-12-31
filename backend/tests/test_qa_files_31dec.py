"""Files in and out: what the 31 Dec 2026 test round found (statements, spreadsheets, exports)."""
import csv
import io
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from app.brief import morning_brief
from app.chat.tools import ToolRunner
from app.exporters import tally, zoho
from app.importers.csv_importer import decode, import_csv_text, parse_amount
from app.importers.sheet import SheetError, check_rows, detect
from app.importers.statement_files import to_statement_csv
from app.ledger import book as L
from app.ledger.sample import sample_book
from app.overview import build_overview, build_records
from app.store import TransactionStore

NOBAL = "Date,Description,Amount\n01/12/2026,Opening sale,1000\n02/12/2026,Rent,-4000\n05/12/2026,Sale,1500.50\n"
A = "Date,Description,Amount,Balance\n01/12/2026,In A,500,100500\n10/12/2026,Out A,-500,100000\n20/12/2026,In A2,500,100500\n"
B = "Date,Description,Amount,Balance\n05/12/2026,In B,1000,6000\n15/12/2026,Out B,-1000,5000\n28/12/2026,In B2,100,5100\n"


def store(*texts, book=None):
    s = TransactionStore(book=book)
    for n, t in enumerate(texts):
        s.add_csv_text(t, source=f"s{n}.csv")
    return s


def test_no_balance_is_never_invented():
    s = store(NOBAL, book=sample_book())
    assert build_overview(s.book, s.transactions)["cash"] is None
    assert "Bank balance" not in morning_brief(s.book, s.transactions)["text"]
    run = ToolRunner(s)
    for out in (run.get_cash_position(), run.get_forecast(), run.run_what_if([{"kind": "one_off", "name": "x", "amount": -500, "date": "2026-12-20"}])):
        assert "doesn't show a balance" in out["error"]
    cash = build_records(s.book, s)["cash"]
    assert "error" in cash["position"] and cash["summary"]["money_out"]["value"] == "4000.00"


def test_two_bank_accounts_are_added_up():
    run = ToolRunner(store(A, B))
    assert run.get_cash_position() == {"balance": {"value": "105600.00", "display": "₹1,05,600.00"}, "as_of": "2026-12-28", "accounts": 2}
    assert run.get_forecast()["start_balance"]["value"] == "105600.00"


def test_one_account_over_two_months_is_not_added_up():
    nov = "Date,Description,Amount,Balance\n01/11/2026,x,100,1100\n30/11/2026,y,100,1200\n"
    dec = "Date,Description,Amount,Balance\n01/12/2026,z,100,1300\n28/12/2026,w,100,1400\n"
    both = "Date,Description,Amount,Balance\n30/11/2026,y,100,1200\n01/12/2026,z,100,1300\n"
    for texts in ((nov, dec), (dec, nov), (nov, dec, both), (nov, nov)):
        assert ToolRunner(store(*texts)).get_cash_position()["balance"]["value"] in ("1400.00", "1200.00")
    assert ToolRunner(store(nov, dec, both)).get_cash_position()["balance"]["value"] == "1400.00"


def test_type_column_words():
    t = import_csv_text("Date,Description,Type,Amount\n01/12/2026,a,Deposit,2500\n02/12/2026,b,Withdrawal,4000\n03/12/2026,c,Cash,-50\n"
                        "04/12/2026,d,DR,10\n05/12/2026,e,Cr.,20\n", source="x").transactions
    assert [x.amount for x in t] == [Decimal(2500), Decimal(-4000), Decimal(-50), Decimal(-10), Decimal(20)]


def test_upi_wording_decides_the_side_when_the_file_does_not():
    t = import_csv_text("Date,Description,Amount\n01/12/2026,Paid to Ravi,1000\n02/12/2026,Received from Sita,500\n", source="x").transactions
    assert [(x.amount, x.direction) for x in t] == [(Decimal(-1000), "outflow"), (Decimal(500), "inflow")]


@pytest.mark.parametrize("text, value", [("4000/-", 4000), ("4,000.00-", -4000), ("−250", -250), ("(200.00)", -200), ("1500.00 Cr", 1500)])
def test_amounts_as_people_write_them(text, value):
    assert parse_amount(text) == Decimal(value)


def test_unreadable_amount_is_reported():
    r = import_csv_text("Date,Description,Amount\n01/12/2026,a,100\n02/12/2026,b,abc4000\n", source="x")
    assert len(r.transactions) == 1 and "1 row could not be read" in r.warnings[0]


@pytest.mark.parametrize("raw", [NOBAL.encode("utf-16"), NOBAL.encode("utf-16-le"), NOBAL.replace(",", ";").encode(), NOBAL.replace(",", "\t").encode()])
def test_encodings_and_separators(raw):
    assert len(import_csv_text(decode(raw), source="x").transactions) == 3


def test_one_day_newest_first():
    r = import_csv_text("Date,Description,Amount,Balance\n13/12/2026,c,-500,8500.50\n13/12/2026,b,-2000,9000.50\n13/12/2026,a,500.50,11000.50\n", source="x")
    assert r.transactions[-1].balance == Decimal("8500.50") and not r.warnings


def test_pdf_with_only_a_print_limit_opens():
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for n, ln in enumerate(["Opening Balance 1,000.00", "01/12/2026 Sale 500.00 1,500.00", "02/12/2026 Rent 200.00 1,300.00"]):
        c.drawString(50, 780 - 20 * n, ln)
    c.save()
    def lock(user):
        w = PdfWriter(clone_from=PdfReader(io.BytesIO(buf.getvalue())))
        w.encrypt(user, "owner-only", algorithm="RC4-128")
        out = io.BytesIO()
        w.write(out)
        return out.getvalue()
    text, _ = to_statement_csv("x.pdf", lock(""))
    assert "1300.00" in text
    with pytest.raises(ValueError, match="locked with a password"):
        to_statement_csv("x.pdf", lock("secret"))


def test_statement_on_the_second_sheet():
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["My bank", "Cover page"])
    ws = wb.create_sheet()
    for r in (["Date", "Description", "Amount"], ["01/12/2026", "Sale", 100]):
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    text, _ = to_statement_csv("x.xlsx", buf.getvalue())
    assert len(import_csv_text(text, source="x").transactions) == 1


def test_empty_statement_is_refused_plainly():
    from fastapi import HTTPException
    from app.api.main import _parse_text
    with pytest.raises(HTTPException) as e:
        _parse_text("h.csv", "Date,Description,Amount\n")
    assert "couldn't read any transactions" in e.value.detail


# ---- spreadsheets of people and items ---------------------------------------------------------------
def people(text):
    return check_rows(sample_book(), "p.csv", text.encode() if isinstance(text, str) else text)


def test_advance_is_not_imported_as_a_due():
    r = people("Name,Type,Phone,Old dues\nAsha,customer,,500 Cr\nBharat,supplier,,700 Dr\nChitra,customer,,300 Dr\n")
    assert [x["status"] for x in r["rows"]] == ["error", "error", "new"] and "advance" in r["rows"][0]["reason"]


@pytest.mark.parametrize("phone, saved", [("098765 43210", "9876543210"), ("0091 98765 43210", "9876543210"), ("9876543210.0", "9876543210"), ("022 1234", "")])
def test_phone_never_loses_the_dues(phone, saved):
    new = people(f"Name,Type,Phone,Old dues\nAsha,customer,{phone},500\n")["new"][0]
    assert (new["phone"], new["dues"]) == (saved, "500")


def test_nan_is_one_bad_row_not_a_crash():
    r = people("Name,Type,Phone,Old dues\nAsha,customer,,nan\nBela,customer,,100\nCharu,customer,,Infinity\n")
    assert [x["status"] for x in r["rows"]] == ["error", "new", "error"]


def test_category_beside_stock_means_items():
    assert detect(["Name", "Category", "Stock"])[0] == "items"
    assert detect(["Name", "Category", "Phone"])[0] == "parties"


def test_row_numbers_match_the_file_and_old_excel_letters():
    r = people("My shop\n\nName,Type,Old dues\nCafé José,customer,100\n\nX,nonsense,5\n".encode("cp1252"))
    assert r["rows"][0]["name"] == "Café José" and [x["row"] for x in r["rows"]] == [4, 6]


# ---- exports -------------------------------------------------------------------------------------------
def saved(*makes):
    b, now = sample_book(), datetime.now(timezone.utc)
    for n, make in enumerate(makes):
        b, _ = L.commit(b, make(b), now=now + timedelta(minutes=20 * n))
    return b


def rows(z, name):
    return list(csv.DictReader(io.StringIO(zipfile.ZipFile(io.BytesIO(z)).read(name).decode("utf-8-sig"))))


def test_zoho_lines_multiply_back_to_the_amount():
    b = saved(lambda b: L.prepare_cash_sale(b, amount=100, item="oil", qty=3), lambda b: L.prepare_sale(b, "sugar", 3, "Sharma Stores", total=10000))
    for r in rows(zoho(b)[1], "invoices.csv"):
        if "E000" in r["Invoice Number"]:
            assert Decimal(r["Quantity"]) * Decimal(r["Item Price"]) in (Decimal(100), Decimal(10000)) and "Quantity 3" in r["Notes"]


def test_names_cannot_run_as_formulas():
    b = saved(lambda b: L.prepare_opening_due(b, "=CMD()|x", 500))
    assert any(r["Customer Name"] == "'=CMD()|x" for r in rows(zoho(b)[1], "invoices.csv"))


def test_tally_file_is_always_valid_xml():
    b = saved(lambda b: L.prepare_opening_due(b, "Anil\x01 Stores", 500))
    b.parties.append(L.Party(name="Old\x02 name", kind="customer"))
    z = zipfile.ZipFile(io.BytesIO(tally(b)[1]))
    for n in z.namelist():
        if n.endswith(".xml"):
            ElementTree.fromstring(z.read(n))


def test_forecast_says_how_old_the_statement_is():
    from app.chat.rules import RulesProvider
    old = f"Date,Description,Amount,Balance\n01/01/2020,a,100,1100\n{date(2020, 2, 1):%d/%m/%Y},b,100,1200\n"
    t = RulesProvider(ToolRunner(store(old))).respond([{"role": "user", "content": "forecast 30 days"}]).text
    assert "counts from 01 Feb 2020, the last date in your statement" in t
    assert SheetError


def test_huge_numbers_are_refused_at_once():
    import time
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    c = TestClient(create_app())
    for bad in ("1E+999999", "1E-999999", "NaN"):
        t0 = time.time()
        r = c.post("/api/overview", json={"min_balance": bad, "statements": [{"name": "a", "text": A}]})
        assert r.status_code == 422 and time.time() - t0 < 2
    assert c.post("/api/overview", json={"min_balance": 50000, "statements": []}).status_code == 200


def test_import_numbers_the_book_cannot_hold():
    r = people("Name,Type,Phone,Old dues\nA,customer,,9999999999999\nB,customer,,0.001\nC,customer,,1e400\nD,customer,,12.505\n")
    assert [x["status"] for x in r["rows"]] == ["error", "error", "error", "new"] and r["new"][0]["dues"] == "12.51"


def test_one_bag_is_a_bag():
    p = L.prepare_sale(sample_book(), "sugar", 1, "Sharma Stores", rate=2100)
    assert p.lines[0].startswith("Goods sold: 1 bag of Sugar")


def test_what_if_picks_the_named_item():
    from app.chat.rules import RulesProvider
    run = ToolRunner(store("Date,Description,Amount,Balance\n" + "".join(
        f"05/{m:02d}/2026,BANK CHARGES CONSOLIDATED,-100,{10000 - 100 * m}\n20/{m:02d}/2026,BANK INTEREST CREDIT,50,{10050 - 100 * m}\n" for m in (9, 10, 11))))
    names = [i["name"] for i in run.get_recurring_items()["items"]]
    want = next((n for n in names if "nterest" in n), None)
    if want:
        assert want in RulesProvider(run).respond([{"role": "user", "content": f"What if I skip {want}?"}]).text
