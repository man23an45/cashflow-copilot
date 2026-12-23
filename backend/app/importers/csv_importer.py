"""Import bank-statement CSVs (HDFC, ICICI, SBI, Axis and similar layouts).

Indian bank exports usually start with account-detail lines, then a header
row, then transactions, then footer lines. We find the header by looking for
known column names, map columns to roles, and parse each row.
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
    "date": ["txn date", "transaction date", "tran date", "date", "value date", "value dt"],
    "description": ["narration", "transaction remarks", "description", "particulars",
                    "remarks", "details", "transaction details"],
    "debit": ["withdrawal amt", "withdrawal amount", "withdrawals", "withdrawal",
              "debit amount", "debit", "dr amount", "dr"],
    "credit": ["deposit amt", "deposit amount", "deposits", "deposit",
               "credit amount", "credit", "cr amount", "cr"],
    "amount": ["transaction amount", "amount"],
    "drcr": ["dr/cr", "cr/dr", "dr / cr", "debit/credit", "type"],
    "balance": ["closing balance", "balance", "closing bal", "available balance", "bal", "running balance"],
    "reference": ["chq./ref.no", "chq/ref no", "chq / ref no", "ref no./cheque no", "upi ref no", "utr no", "chqno", "cheque number",
                  "cheque no", "ref no", "reference", "utr"],
}

DATE_FORMATS = ["%d/%m/%y", "%d/%m/%Y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y",
                "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d %b %y", "%Y-%m-%d",
                "%d %B %Y", "%d-%B-%Y", "%b %d, %Y", "%d %b, %Y"]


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


def parse_date(text: str) -> date | None:
    text = text.strip()
    if not text:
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
    m = re.search(r"(cr|dr)\.?$", t, re.IGNORECASE)
    if m:
        if m.group(1).lower() == "dr":
            sign = -sign
        t = t[: m.start()]
    t = re.sub(r"(₹|inr|rs\.?|,|\s)", "", t, flags=re.IGNORECASE)
    try:
        return sign * Decimal(t)
    except InvalidOperation:
        return None


def _cell(row: list[str], cols: dict[str, int], role: str) -> str:
    idx = cols.get(role)
    return row[idx].strip() if idx is not None and idx < len(row) else ""


def import_csv_text(text: str, source: str = "") -> ImportResult:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    header_at = next((i for i, r in enumerate(rows) if _is_header(r)), None)
    if header_at is None:
        raise ValueError("Could not find a header row with date, description and amount columns.")
    headers = rows[header_at]
    cols = map_columns(headers)
    txs: list[Transaction] = []
    skipped = 0
    for row in rows[header_at + 1:]:
        if not any(c.strip() for c in row):
            continue
        d = parse_date(_cell(row, cols, "date"))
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
