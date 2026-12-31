"""Bank and UPI statements in the formats people actually download: CSV, Excel and PDF.

Everything is turned into plain statement CSV text (the format the app already stores
and the tested CSV importer reads), so the rest of the pipeline is unchanged:

- CSV  → as is.
- Excel (.xlsx) → its first sheet's rows, preamble lines and all (SBI-, Paytm-style).
- PDF with a table → the table rows (headers repeated on each page are dropped;
  narrations that wrap onto several lines are joined).
- PDF without a table (text only) → each line that starts with a date. When a line has
  one amount and a running balance, whether it was money in or out is worked out from
  the change in the balance, never guessed.
- UPI app PDFs (PhonePe- and Google Pay-style) → "Paid to …" / "Received from …" lines.

Password-protected PDFs are refused with a plain explanation.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal

from app.importers.csv_importer import _is_header, decode, parse_amount, parse_date

MAX_BYTES = 5_000_000
AMOUNT = r"[-+]?(?:₹|rs\.?|inr)?\s*\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})|[-+]?(?:₹|rs\.?|inr)?\s*\d+\.\d{1,2}"
UPI_DATE_FORMATS = ["%b %d, %Y", "%d %b, %Y", "%d %b %Y", "%b %d %Y", "%d/%m/%Y", "%d-%m-%Y"]


class StatementFileError(ValueError):
    pass


def _csv(rows: list[list]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    for r in rows:
        w.writerow(["" if c is None else str(c).replace("\n", " ").strip() for c in r])
    return buf.getvalue()


def _xlsx_rows(raw: bytes) -> list[list]:
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise StatementFileError("I couldn't open that Excel file. Download it again, or save it as .xlsx or .csv.") from exc
    sheets = [_sheet_rows(ws) for ws in wb.worksheets[:10]]
    for rows in sheets:                    # a cover sheet may come first: use the one with a heading row
        if any(_is_header(["" if c is None else str(c) for c in r]) for r in rows[:40]):
            return rows
    return sheets[0]


def _sheet_rows(ws) -> list[list]:
    out = []
    for r in ws.iter_rows(values_only=True):
        cells = []
        for c in r:
            if isinstance(c, datetime):
                c = c.strftime("%d/%m/%Y")
            elif isinstance(c, date):
                c = c.strftime("%d/%m/%Y")
            elif isinstance(c, float) and c.is_integer():
                c = int(c)
            cells.append(c)
        out.append(cells)
    return out


# ---- PDF ----------------------------------------------------------------------------------
def _open_pdf(raw: bytes):
    import pdfplumber
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted and not reader.decrypt(""):      # a print/copy limit alone opens without a password
            raise StatementFileError(
                "This PDF is locked with a password (banks often do this). Open it with your password and save or "
                "print it as a new PDF, or download the Excel/CSV version from net banking, then upload that.")
        return pdfplumber.open(io.BytesIO(raw))
    except StatementFileError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise StatementFileError("I couldn't read that PDF. Please download it again and try once more.") from exc


def _level(obj) -> bool:
    """Keep everything except rotated text. Diagonal watermarks ("COPY", "SYNTHETIC DATA", bank names)
    are drawn at an angle; their letters otherwise get mixed into the cells ("T A Rs. 2,177.93")."""
    if obj.get("object_type") != "char":
        return True
    m = obj.get("matrix") or (1, 0, 0, 1)
    return abs(m[1]) < 0.05 and abs(m[2]) < 0.05


def _pages(pdf):
    return [page.filter(_level) for page in pdf.pages]


def _pdf_tables(pdf) -> list[list[str]]:
    rows, header = [], None
    for page in _pages(pdf):
        for table in page.extract_tables():
            for r in table:
                r = [("" if c is None else re.sub(r"\s+", " ", str(c)).strip()) for c in r]
                if not any(r):
                    continue
                if header is None and _is_header(r):
                    header = r
                    rows.append(r)
                elif header is not None and r == header:
                    continue                       # header repeated on the next page
                elif header is not None:
                    rows.append(r)
    return rows if header else []


def _lines(pdf) -> list[str]:
    out = []
    for page in _pages(pdf):
        out += [re.sub(r"\s+", " ", ln).strip() for ln in (page.extract_text() or "").splitlines()]
    return [ln for ln in out if ln]


def _upi_rows(lines: list[str]) -> list[list[str]]:
    """PhonePe-/Google Pay-style: '<date> Paid to X [DEBIT] ₹amt' or 'Received from Y [CREDIT] ₹amt'."""
    rows = []
    rx = re.compile(r"^(?P<date>[A-Za-z]{3} \d{1,2},? \d{4}|\d{1,2} [A-Za-z]{3},? \d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4})\s+"
                    r"(?P<what>(?:Paid to|Received from|Money sent to|Money received from|Payment to|Refund from|Sent to)\s+.+?)"
                    r"(?:\s+(?P<type>DEBIT|CREDIT))?\s+(?P<amt>(?:₹|Rs\.?|INR)\s*[\d,]+(?:\.\d{1,2})?)\s*$", re.IGNORECASE)
    for i, ln in enumerate(lines):
        m = rx.match(ln)
        if not m:
            continue
        d = None
        for f in UPI_DATE_FORMATS:
            try:
                d = datetime.strptime(m["date"].replace(",", ", ").replace(",  ", ", "), f).date()
                break
            except ValueError:
                continue
        if d is None:
            d = parse_date(m["date"])
        if d is None:
            continue
        amt = parse_amount(re.sub(r"(?i)(₹|rs\.?|inr)", "", m["amt"]))
        what = m["what"].strip()
        out = (m["type"] or "").upper() == "DEBIT" or (not m["type"] and re.match(r"(?i)(paid to|money sent|payment to|sent to)", what))
        ref = ""
        for nxt in lines[i + 1:i + 4]:
            r = re.search(r"(?:UTR No\.?|UPI Transaction ID:?|UPI Ref No\.?:?)\s*(\d{9,})", nxt)
            if r:
                ref = r.group(1)
                break
        rows.append([d.strftime("%d/%m/%Y"), what, f"{amt:.2f}" if out else "", "" if out else f"{amt:.2f}", "", ref])
    return rows


def _text_bank_rows(lines: list[str]) -> tuple[list[list[str]], list[str]]:
    """Lines starting with a date and ending with amount(s). With a running balance, the sign of each
    amount comes from how the balance moved (credit if it went up, debit if it went down)."""
    rows, notes = [], []
    rx = re.compile(r"^(?P<date>\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[ -][A-Za-z]{3}[ -]\d{2,4})\s+(?P<rest>.+)$")
    prev_bal: Decimal | None = None
    for ln in lines:
        m = rx.match(ln)
        if not m:
            continue
        d = parse_date(m["date"].replace(".", "-"))
        if d is None:
            continue
        amts = list(re.finditer(rf"(?:(?<=\s)|^)({AMOUNT})(?:\s*(Cr|Dr)\.?)?(?=\s|$)", m["rest"], re.IGNORECASE))
        if not amts:
            continue
        desc = m["rest"][:amts[0].start()].strip()
        vals = [parse_amount(a.group(1)) for a in amts]
        if re.search(r"opening balance|balance b/?f|brought forward", desc, re.IGNORECASE):
            prev_bal = vals[-1]
            continue
        if len(vals) >= 2:
            amt, bal = abs(vals[-2]), vals[-1]
            if amts[-1].group(2) and amts[-1].group(2).lower() == "dr":
                bal = -abs(bal)
            if prev_bal is not None:
                diff = bal - prev_bal
                if abs(abs(diff) - amt) > Decimal("0.01"):
                    notes.append(f"{d:%d %b %Y}: amount {amt} doesn't match the change in balance; check this row.")
                signed = amt if diff > 0 else -amt
            else:
                signed = -amt if re.search(r"\b(dr|debit|withdrawal|paid|to)\b", desc, re.IGNORECASE) else amt
                notes.append(f"{d:%d %b %Y}: no opening balance, so in/out was read from the wording.")
            prev_bal = bal
            rows.append([d.strftime("%d/%m/%Y"), desc, f"{-signed:.2f}" if signed < 0 else "",
                         f"{signed:.2f}" if signed > 0 else "", f"{bal:.2f}", ""])
    return rows, notes


def to_statement_csv(filename: str, raw: bytes) -> tuple[str, list[str]]:
    """Return statement CSV text (and any notes) for a bank or UPI statement file."""
    if len(raw) > MAX_BYTES:
        raise StatementFileError("That file is bigger than 5 MB. If it is a scan or a photo of a statement, download the "
                                 "statement from net banking or the bank app instead; otherwise download a shorter period.")
    name = filename.lower()
    if name.endswith((".csv", ".txt")):
        return decode(raw), []
    if name.endswith((".xlsx", ".xlsm")):
        return _csv(_xlsx_rows(raw)), []
    if name.endswith(".xls"):
        raise StatementFileError("Old .xls files aren't supported. Open it and save as .xlsx or .csv, then upload that.")
    if name.endswith(".pdf"):
        with _open_pdf(raw) as pdf:
            table = _pdf_tables(pdf)
            if table:
                return _csv(table), []
            lines = _lines(pdf)
        if not lines:
            raise StatementFileError("This PDF has no readable text (it may be a scanned image). Please download the "
                                     "statement from net banking or the app instead of scanning it.")
        upi = _upi_rows(lines)
        if upi:
            return _csv([["Date", "Description", "Debit", "Credit", "Balance", "Reference"], *upi]), []
        rows, notes = _text_bank_rows(lines)
        if rows:
            return _csv([["Date", "Description", "Debit", "Credit", "Balance", "Reference"], *rows]), notes[:5]
        raise StatementFileError("I couldn't find transactions in this PDF. If it's from a bank or UPI app, try the "
                                 "Excel/CSV download instead, and tell us which bank or app it is.")
    raise StatementFileError("Please upload a statement as CSV, Excel (.xlsx) or PDF.")
