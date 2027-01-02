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
              "debit amount", "debit", "dr amount", "dr", "withdrawal dr", "money out", "amount out", "paid out", "cash out"],
    "credit": ["deposit amt", "deposit amount", "deposits", "deposit",
               "credit amount", "credit", "cr amount", "cr", "deposit cr", "money in", "amount in", "paid in", "cash in"],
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
    h = h.replace("_", " ")
    h = re.sub(r"[\s.]+$", "", h.strip())  # trailing dots/spaces
    h = re.sub(r"\s+(?:inr|rs|rupees)$", "", h)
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
    t = re.sub(r"(?<=\d)\s*/-$", "", t.replace("\u2212", "-").replace("\u2013", "-"))      # "4000/-", a typed minus sign
    if re.fullmatch(r"[^-]*\d[\d,]*(\.\d+)?\s*-", t):                                      # "4,000.00-" (SAP style)
        sign, t = -sign, t.rstrip("- ")
    if t.startswith("-(") or t.startswith("$(") or t.startswith("-$"):
        sign, t = -sign, t.lstrip("-$").strip("()")
    t = re.sub(r"(₹|inr|usd|us\$|\$|rs\.?|,|\s)", "", t, flags=re.IGNORECASE)
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return sign * d if d.is_finite() and -4 <= d.as_tuple().exponent <= 12 and abs(d) < 10 ** 12 else None   # no shop has ₹1 lakh crore


def _cell(row: list[str], cols: dict[str, int], role: str) -> str:
    idx = cols.get(role)
    return row[idx].strip() if idx is not None and idx < len(row) else ""


REGISTER_NOTE = ("This is your shop's own record of sales and expenses, not a bank statement. You can ask me about it, and I keep it out of your bank "
                 "balance, forecast and money totals, so nothing is counted twice.")
_KINDS = [(r"refund|sales? return|return", "refund"), (r"advance|deposit from", "advance"), (r"owner.*(?:contribution|added|in\b)|capital", "owner_in"),
          (r"owner.*(?:withdraw|draw)|drawings?", "owner_out"), (r"sales?\b|sold|bikri", "sale"), (r"purchases?|bought|stock in", "purchase"), (r"expenses?|kharch", "expense")]
_SHOP_COLS = {"type": ("transaction type", "type", "entry type", "voucher type", "txn type", "kind"), "item": ("item", "item name", "product", "product name", "fabric name"),
              "code": ("sku", "item code", "product code"), "qty": ("quantity", "qty", "quantity m", "qty m", "quantity sold", "units"),
              "party": ("party", "customer", "customer name", "party name", "supplier", "party customer or supplier", "customer/supplier", "customer or supplier"),
              "mode": ("payment mode", "mode", "payment method", "paid by", "mode of payment", "payment type"), "category": ("category", "expense category", "head")}


def _kind_of(said: str) -> str:
    return next((k for rx, k in _KINDS if re.search(rx, said, re.IGNORECASE)), "")


def _register_cols(headers: list[str], body: list[list[str]]) -> dict[str, int] | None:
    """A file with a column of Sale, Purchase, Expense… and how each was paid, or of what, is the shop's own record."""
    normed = [_norm(h) for h in headers]
    at = {k: next((i for i, h in enumerate(normed) if h in names), -1) for k, names in _SHOP_COLS.items()}
    at = {k: i for k, i in at.items() if i >= 0}
    if "type" not in at or not ({"item", "code", "qty", "mode"} & set(at)):
        return None
    said = [r[at["type"]].strip() for r in body if at["type"] < len(r) and r[at["type"]].strip()]
    kinds = [_kind_of(s) for s in said]
    return at if said and sum(map(bool, kinds)) >= 0.6 * len(said) and {"sale", "purchase", "expense"} & set(kinds) else None


def _detail(row: list[str], at: dict[str, int], description: str) -> dict:
    get = lambda k: row[at[k]].strip() if k in at and at[k] < len(row) else ""  # noqa: E731
    item = get("item") or (m[1] if (m := re.match(r"(?:sale|purchase|return) of (.+)$", description, re.IGNORECASE)) else "")
    qty = parse_amount(get("qty"))
    return {"kind": _kind_of(get("type")) or "other", "item": item, "code": get("code"), "qty": qty, "party": get("party"), "mode": get("mode"), "category": get("category")}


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
    rows = read_rows(text.lstrip("﻿"))
    header_at = next((i for i, r in enumerate(rows) if _is_header(r)), None)
    if header_at is None:
        cols = _headerless(rows)
        if cols is None:
            raise ValueError("I couldn't find the columns I need: date, description and amount (or debit and credit). "
                             "Download the statement again as CSV or Excel, and keep its heading row.")
        header_at, headers = -1, ["(no header) date" if j == cols["date"] else "(no header) amount"
                                  if j == cols["amount"] else "(no header) description" if j == cols["description"]
                                  else "" for j in range(max(cols.values()) + 1)]
    else:
        headers = rows[header_at]
        cols = map_columns(headers)
    body = rows[header_at + 1:]
    order = date_order([_cell(r, cols, "date") for r in body])
    shop = _register_cols(headers, body) if "balance" not in cols else None
    txs: list[Transaction] = []
    skipped = unread = 0
    bad: list[str] = []                                 # which lines were left out, and why, in the file's own words
    seen: set[tuple[str, ...]] = set()
    again = 0
    signed = "debit" in cols and "credit" in cols      # does the file itself say which way money went?
    for line, row in enumerate(body, start=header_at + 2):
        if not any(c.strip() for c in row):
            continue
        d = parse_date(_cell(row, cols, "date"), order)
        if d is None:
            skipped += 1
            if re.search(r"\d", _cell(row, cols, "date")) and any(re.search(r"\d", _cell(row, cols, k)) for k in ("amount", "debit", "credit")):
                bad.append(f"line {line} (date “{_cell(row, cols, 'date')[:20]}”)")
            continue
        if _cell(row, cols, "reference") and "balance" not in cols:      # the very same row with the very same number is a copy, not a second sale
            same = tuple(c.strip() for c in row)
            if same in seen:
                again += 1
                skipped += 1
                continue
            seen.add(same)
        if "debit" in cols and "credit" in cols:
            dr_text, cr_text = _cell(row, cols, "debit"), _cell(row, cols, "credit")
            dr_val, cr_val = parse_amount(dr_text), parse_amount(cr_text)
            if (dr_val is None and re.search(r"\d", dr_text)) or (cr_val is None and re.search(r"\d", cr_text)):
                skipped += 1
                unread += 1
                bad.append(f"line {line} (amount “{(dr_text if dr_val is None and dr_text else cr_text)[:20]}”)")
                continue
            dr, cr = dr_val or Decimal("0"), cr_val or Decimal("0")
            amount = abs(cr) - abs(dr)
        else:
            amount = parse_amount(_cell(row, cols, "amount"))
            if amount is None:
                skipped += 1
                unread += bool(_cell(row, cols, "amount") or _cell(row, cols, "description"))
                continue
            flag = _cell(row, cols, "drcr").lower()
            if re.fullmatch(r"d|dr\.?|debit(ed)?|withdrawal|withdrawn|paid|sent|payment", flag):
                amount = -abs(amount)
            elif re.fullmatch(r"c|cr\.?|credit(ed)?|deposit(ed)?|received", flag):
                amount = abs(amount)
            signed = signed or bool(flag and re.fullmatch(r"d|dr\.?|debit(ed)?|withdrawal|withdrawn|c|cr\.?|credit(ed)?|deposit(ed)?|"
                                                          r"paid|sent|payment|received", flag))
        if amount == 0:
            skipped += 1
            if "debit" in cols and "credit" in cols and (odd := next((x for x in (dr_text, cr_text) if re.search(r"[A-Za-z]{2}", x) and not re.fullmatch(r"(?i)nil|n/?a|dr\.?|cr\.?|none|null", x)), "")):
                bad.append(f"line {line} (amount “{odd[:20]}”)")
            continue
        txs.append(Transaction(
            date=d,
            description=re.sub(r"\s+", " ", _cell(row, cols, "description")),
            amount=amount,
            balance=parse_amount(_cell(row, cols, "balance")),
            reference=_cell(row, cols, "reference"),
            source=source,
            detail=_detail(row, shop, _cell(row, cols, "description")) if shop else None,
        ))

    # a plain UPI list: every amount is positive and only the wording says which way it went
    if txs and not signed and all(t.amount > 0 for t in txs):
        out_rx = re.compile(r"^\s*(paid to|money sent|sent to|payment to|transfer(red)? to)\b", re.IGNORECASE)
        in_rx = re.compile(r"^\s*(received from|money received|refund from|credited)\b", re.IGNORECASE)
        if all(out_rx.search(t.description) or in_rx.search(t.description) for t in txs):
            for t in txs:
                if out_rx.search(t.description):
                    t.amount, t.direction = -t.amount, "outflow"

    warnings = _check_order_and_balances(txs)
    if unread:
        warnings.insert(0, f"{unread} row{'s' if unread > 1 else ''} could not be read (the amount isn't a plain number), so "
                           f"{'they are' if unread > 1 else 'it is'} missing from the totals. Please check the file.")
    if bad:
        warnings.insert(0, f"Left out because I couldn't read {'them' if len(bad) > 1 else 'it'}: {', '.join(bad[:5])}" + (f" and {len(bad) - 5} more" if len(bad) > 5 else "")
                        + ". Please fix the file and add it again, or the totals will be short.")
    if again:
        warnings.insert(0, f"{again} row{'s are exact copies of others' if again > 1 else ' is an exact copy of another'}, with the same reference number, so {'they were' if again > 1 else 'it was'} counted once.")
    if shop:
        warnings.insert(0, REGISTER_NOTE)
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
        register=bool(shop),
    )


def _adds_up(txs: list[Transaction]) -> bool:
    return all(t.balance is not None for t in txs) and all(
        a.balance + b.amount == b.balance for a, b in zip(txs, txs[1:]))


def _check_order_and_balances(txs: list[Transaction]) -> list[str]:
    """Sort oldest-first and verify running balances where the file has them."""
    warnings: list[str] = []
    if len(txs) > 1 and (txs[0].date > txs[-1].date or (
            txs[0].date == txs[-1].date and not _adds_up(txs) and _adds_up(txs[::-1]))):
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


def decode(raw: bytes) -> str:
    """Text of a CSV file as Excel, banks and apps save it (UTF-8, UTF-16 "Unicode Text", Windows-1252)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if raw[:200].count(b"\x00") > 20:                       # UTF-16 without its marker
        return raw.decode("utf-16-le" if raw[1:2] == b"\x00" else "utf-16-be", errors="replace")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def read_rows(text: str) -> list[list[str]]:
    """Every row of a CSV file, whichever line ends it was saved with. Anything that isn't one is said so plainly."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    try:
        return list(csv.reader(io.StringIO(text), delimiter=delimiter(text)))
    except csv.Error as exc:
        raise ValueError("I couldn't read that file. Please save it again as CSV or Excel and try again.") from exc


def delimiter(text: str) -> str:
    """Comma unless the first lines are clearly split by semicolons or tabs."""
    head = "\n".join(text.splitlines()[:15])
    best = max((";", "\t", "|"), key=head.count)
    return best if head.count(best) > head.count(",") else ","


def import_csv(path: str | Path) -> ImportResult:
    p = Path(path)
    return import_csv_text(decode(p.read_bytes()), source=p.name)
