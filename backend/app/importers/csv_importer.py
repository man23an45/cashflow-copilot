"""Import bank-statement CSVs: Indian banks (SBI, HDFC, ICICI, Axis, Kotak, PNB, Bank of Baroda,
Canara, Union and similar) and US banks (Chase, Bank of America, Wells Fargo, Citi, Capital One).

Exports usually start with account-detail lines, then a header row, then transactions, then
footer lines. We find the header by looking for known column names, map columns to roles,
and parse each row. Files with no header row at all (Wells Fargo) are read by what each
column holds. Whether 03/04/2026 is 3 April (US) or 4 March (India) is decided once for the
whole file from its own dates, never row by row.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.models import ImportResult, Transaction

# Header synonyms per role, most specific first. Compared after normalising.
COLUMN_SYNONYMS: dict[str, list[str]] = {
    "date": ["txn date", "transaction date", "tran date", "trans date", "date", "posting date", "post date",
             "posted date", "value date", "value dt"],
    "description": ["narration", "transaction remarks", "description", "particulars",
                    "remarks", "details", "transaction details", "memo", "payee"],
    "debit": ["withdrawal amt", "withdrawal amount", "withdrawals", "withdrawal", "withdrawal",
              "debit amount", "debit", "dr amount", "dr", "withdrawal dr"],
    "credit": ["deposit amt", "deposit amount", "deposits", "deposit",
               "credit amount", "credit", "cr amount", "cr", "deposit cr"],
    "amount": ["transaction amount", "amount"],
    "drcr": ["dr/cr", "cr/dr", "dr / cr", "debit/credit", "type"],
    "balance": ["closing balance", "balance", "closing bal", "available balance", "bal", "running balance", "running bal"],
    "reference": ["chq./ref.no", "chq/ref no", "chq / ref no", "ref no./cheque no", "upi ref no", "utr no", "chqno", "cheque number",
                  "cheque no", "ref no", "reference", "utr", "check or slip #", "check number", "check #",
                  "tran id", "transaction id"],
}

DATE_FORMATS = ["%d/%m/%y", "%d/%m/%Y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y",
                "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d %b %y", "%Y-%m-%d", "%Y/%m/%d",
                "%d %B %Y", "%d-%B-%Y", "%b %d, %Y", "%d %b, %Y", "%b %d %Y", "%B %d, %Y"]
# the same numeric dates read month first (US banks)
US_DATE_FORMATS = ["%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y"]
NUMERIC_DATE = re.compile(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\s*$")


def _norm(header: str) -> str:
    h = header.lower().replace("﻿", "")
    h = re.sub(r"\(.*?\)", "", h)          # drop "(INR )" etc.
    h = re.sub(r"[\s.]+$", "", h.strip())  # trailing dots/spaces
    return re.sub(r"\s+", " ", h)


def map_columns(headers: list[str]) -> dict[str, int]:
    """Return role -> column index for the roles we can find."""
    normed = [_norm(h) for h in headers]
    found: dict[str, int] = {}
    used: set[int] = set()
    for role, names in COLUMN_SYNONYMS.items():
        for name in names:                      # exact match first
            idx = next((i for i, h in enumerate(normed) if h == name and i not in used), None)
            if idx is not None:
                found[role] = idx
                used.add(idx)
                break
    for role, names in COLUMN_SYNONYMS.items():  # then "contains" match
        if role in found or role in ("drcr", "amount"):
            continue
        for name in names:
            if len(name) < 4:
                continue
            idx = next((i for i, h in enumerate(normed) if name in h and i not in used), None)
            if idx is not None:
                found[role] = idx
                used.add(idx)
                break
    return found


def _is_header(row: list[str]) -> bool:
    roles = map_columns(row)
    has_money = ("debit" in roles and "credit" in roles) or "amount" in roles
    return "date" in roles and "description" in roles and has_money


def date_order(texts: list[str]) -> str:
    """'dmy' or 'mdy' for a whole file. A first number over 12 settles day-first, a second number
    over 12 settles month-first. If every date is ambiguous, pick the reading that keeps the dates
    in order (statements are sorted); if both do, day-first (India)."""
    pairs = [(int(m[1]), int(m[2])) for t in texts if (m := NUMERIC_DATE.match(t or ""))]
    if not pairs:
        return "dmy"
    if any(a > 12 for a, _ in pairs):
        return "dmy"
    if any(b > 12 for _, b in pairs):
        return "mdy"

    def ordered(order: str) -> bool:
        ds = [d for t in texts if (d := parse_date(t, order))]
        return ds == sorted(ds) or ds == sorted(ds, reverse=True)
    return "mdy" if ordered("mdy") and not ordered("dmy") else "dmy"


def parse_date(text: str, order: str = "dmy") -> date | None:
    text = re.sub(r"\s+(mon|tue|wed|thu|fri|sat|sun)\w*$", "", (text or "").strip(), flags=re.IGNORECASE)
    text = re.sub(r"[ T]\d{1,2}:\d{2}(:\d{2})?\s*(am|pm)?$", "", text, flags=re.IGNORECASE)
    if not text:
        return None
    if order == "mdy" and NUMERIC_DATE.match(text):
        for fmt in US_DATE_FORMATS:
            try:
                return datetime.strptime(text.replace(".", "/"), fmt).date()
            except ValueError:
                continue
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(text: str) -> Decimal | None:
    """Parse '1,23,456.78', '₹ 500', '(200.00)', '1500.00 Cr'. Empty -> None."""
    t = (text or "").strip()
    if t in ("", "-", "--", "0", "0.0", "0.00", "NA", "N/A"):
        return None if t not in ("0", "0.0", "0.00") else Decimal("0")
    sign = 1
    if t.startswith("(") and t.endswith(")"):
        sign, t = -1, t[1:-1]
    t = re.sub(r"\((cr|dr)\.?\)$", r" \1", t, flags=re.IGNORECASE)   # "1,500.00(Dr)"
    m = re.search(r"(cr|dr)\.?$", t, re.IGNORECASE)
    if m:
        if m.group(1).lower() == "dr":
            sign = -sign
        t = t[: m.start()]
    if t.startswith("-(") or t.startswith("$(") or t.startswith("-$"):
        sign, t = -sign, t.lstrip("-$").strip("()")
    t = re.sub(r"(₹|inr|usd|us\$|\$|rs\.?|,|\s)", "", t, flags=re.IGNORECASE)
    try:
        return sign * Decimal(t)
    except InvalidOperation:
        return None


def _cell(row: list[str], cols: dict[str, int], role: str) -> str:
    idx = cols.get(role)
    return row[idx].strip() if idx is not None and idx < len(row) else ""


def _headerless(rows: list[list[str]]) -> dict[str, int] | None:
    """Files with no header row (Wells Fargo: date, amount, *, blank, description). Find the
    columns by what they hold in the first rows: one of dates, one of signed amounts, one of text."""
    sample = [r for r in rows if any(c.strip() for c in r)][:20]
    if len(sample) < 2 or len({len(r) for r in sample}) != 1:
        return None
    n = len(sample[0])
    def all_(test, j):
        return all(test(r[j].strip()) for r in sample)
    dates = [j for j in range(n) if all_(lambda v: bool(NUMERIC_DATE.match(v)) or parse_date(v) is not None, j)]
    money = [j for j in range(n) if j not in dates and all_(lambda v: re.fullmatch(r"[-+(]?\$?[\d,]+\.\d{2}\)?", v) is not None, j)]
    text = [j for j in range(n) if j not in dates and j not in money and all_(lambda v: len(v) > 2, j)]
    if len(dates) != 1 or not money or not text:
        return None
    return {"date": dates[0], "amount": money[0], "description": text[0]}


def import_csv_text(text: str, source: str = "") -> ImportResult:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    header_at = next((i for i, r in enumerate(rows) if _is_header(r)), None)
    if header_at is None:
        cols = _headerless(rows)
        if cols is None:
            raise ValueError("Could not find a header row with date, description and amount columns.")
        header_at, headers = -1, ["(no header) date" if j == cols["date"] else "(no header) amount"
                                  if j == cols["amount"] else "(no header) description" if j == cols["description"]
                                  else "" for j in range(max(cols.values()) + 1)]
    else:
        headers = rows[header_at]
        cols = map_columns(headers)
    body = rows[header_at + 1:]
    order = date_order([_cell(r, cols, "date") for r in body])
    txs: list[Transaction] = []
    skipped = 0
    for row in body:
        if not any(c.strip() for c in row):
            continue
        d = parse_date(_cell(row, cols, "date"), order)
        if d is None:
            skipped += 1
            continue
        if "debit" in cols and "credit" in cols:
            dr = parse_amount(_cell(row, cols, "debit")) or Decimal("0")
            cr = parse_amount(_cell(row, cols, "credit")) or Decimal("0")
            amount = abs(cr) - abs(dr)
        else:
            amount = parse_amount(_cell(row, cols, "amount"))
            if amount is None:
                skipped += 1
                continue
            flag = _cell(row, cols, "drcr").lower()
            if flag.startswith("d"):
                amount = -abs(amount)
            elif flag.startswith("c"):
                amount = abs(amount)
        if amount == 0:
            skipped += 1
            continue
        txs.append(Transaction(
            date=d,
            description=re.sub(r"\s+", " ", _cell(row, cols, "description")),
            amount=amount,
            balance=parse_amount(_cell(row, cols, "balance")),
            reference=_cell(row, cols, "reference"),
            source=source,
        ))

    warnings = _check_order_and_balances(txs)
    if order == "mdy" or re.search(r"(\$|\busd\b)", text, re.IGNORECASE):
        warnings.insert(0, "This looks like a US bank statement (dates are month first"
                        + (", amounts in dollars" if "$" in text or "usd" in text.lower() else "") + "). "
                        "Cashflow Copilot shows every amount in rupees for now, so keep this separate from your "
                        "rupee statements.")
    return ImportResult(
        transactions=txs,
        columns={role: headers[i].strip() for role, i in cols.items()},
        skipped_rows=skipped,
        warnings=warnings,
    )


def _check_order_and_balances(txs: list[Transaction]) -> list[str]:
    """Sort oldest-first and verify running balances where the file has them."""
    warnings: list[str] = []
    if len(txs) > 1 and txs[0].date > txs[-1].date:
        txs.reverse()  # some banks export newest first
    with_bal = [t for t in txs if t.balance is not None]
    if len(with_bal) == len(txs) and len(txs) > 1:
        bad = 0
        for prev, cur in zip(txs, txs[1:]):
            if prev.balance + cur.amount != cur.balance:
                bad += 1
        if bad:
            warnings.append(f"{bad} row(s) where the running balance does not add up; "
                            "check for missing rows or a sign error.")
    return warnings


def import_csv(path: str | Path) -> ImportResult:
    p = Path(path)
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = p.read_text(encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    return import_csv_text(text, source=p.name)
