"""Spreadsheet import (Notion #43): items or customers/suppliers from a CSV, Excel or PDF file:
our own templates, and exports from Khatabook, Vyapar, myBillBook, Zoho Books and TallyPrime.

Reading only: this turns a file into checked rows. Every row gets a status the owner
sees before anything happens: "new" (will be added), "skip" (already in the book or
repeated in the file) or "error" (with the reason). Only the new rows go into one
import slip, which is saved through Confirm like any other entry and can be undone
as one correction.
"""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal, InvalidOperation

MAX_ROWS = 500
MAX_BYTES = 2_000_000

ITEM_HEADERS = {
    "name": ("item", "item name", "name", "product", "product name", "particulars", "description", "saman",
             "stock item", "stock item name", "item description"),
    "unit": ("unit", "units", "uom", "unit of measure", "pack", "usage unit", "primary unit", "base unit"),
    "stock": ("stock", "qty", "quantity", "opening stock", "stock in hand", "in stock", "closing stock", "balance qty",
              "stock qty", "stock quantity", "current stock", "closing qty", "available qty", "stock on hand",
              "quantity on hand", "available stock", "closing quantity", "closing balance quantity",
              "closing balance qty"),
    "reorder": ("reorder", "reorder level", "reorder at", "min", "minimum", "min stock", "reorder point",
                "min stock qty", "minimum stock qty", "low stock level"),
    "note": ("note", "size", "unit note", "pack size", "weight"),
}
PARTY_HEADERS = {
    "name": ("name", "party", "party name", "customer", "customer name", "supplier", "supplier name", "ledger",
             "display name", "contact name", "vendor name", "ledger name", "account name", "particulars"),
    "kind": ("type", "kind", "customer/supplier", "party type", "category", "contact type", "party category"),
    "phone": ("phone", "mobile", "mobile no", "phone no", "phone number", "contact", "contact no", "whatsapp", "number",
              "mobile phone", "mobilephone", "mobile number", "contact number"),
    "dues": ("dues", "old dues", "balance", "opening balance", "amount due", "outstanding", "due", "baki", "udhaar",
             "closing balance", "current balance"),
    # khata-app exports keep two columns: what customers owe you, and what you owe suppliers
    # (TallyPrime's two-row "Closing Balance / Debit | Credit" header is merged into one name)
    "get": ("you ll get", "you will get", "receivable balance", "receivable", "receivables", "to receive",
            "to collect", "lena", "outstanding receivables", "closing balance debit", "debit", "dr balance"),
    "give": ("you ll give", "you will give", "payable balance", "payable", "payables", "to pay", "dena",
             "outstanding payables", "closing balance credit", "credit", "cr balance"),
}


class SheetError(ValueError):
    pass


def _norm(h: str) -> str:
    return re.sub(r"[^a-z/ ]+", " ", (h or "").lower()).strip().replace("  ", " ")


def read_table(filename: str, content: bytes) -> list[list[str]]:
    if len(content) > MAX_BYTES:
        raise SheetError("That file is bigger than 2 MB. Please split it or remove extra sheets.")
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001
            raise SheetError("I couldn't open that Excel file. Save it again as .xlsx or .csv and try again.") from exc
        ws = wb.worksheets[0]
        rows = [["" if c is None else str(c).strip() for c in r] for r in ws.iter_rows(values_only=True)]
    elif name.endswith((".csv", ".txt")):
        text = content.decode("utf-8-sig", errors="replace")
        rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text))]
    elif name.endswith(".pdf"):
        from app.importers.statement_files import StatementFileError, _open_pdf
        try:
            with _open_pdf(content) as pdf:
                rows = [[re.sub(r"\s+", " ", str(c or "")).strip() for c in r]
                        for page in pdf.pages for t in page.extract_tables() for r in t]
        except StatementFileError as exc:
            raise SheetError(str(exc)) from exc
        if not rows:
            raise SheetError("I couldn't find a table in that PDF. Use the app's Excel export if it has one.")
    else:
        raise SheetError("Please use a .csv, .xlsx or .pdf file.")
    rows = [r for r in rows if any(c for c in r)]
    # exports often start with a title or notes: start at the first row that looks like a header.
    # Tally puts a heading over sub-columns ("Closing Balance" over "Quantity | Rate | Value"), so
    # also try each row merged with the one under it.
    from app.importers.csv_importer import _is_header
    if any(_is_header(r) for r in rows[:15]):
        raise SheetError("This looks like a bank statement. Add it under Bank statements instead.")
    for i, r in enumerate(rows[:15]):
        nxt = rows[i + 1] if i + 1 < len(rows) else []
        sub_header = bool(nxt) and not nxt[0] and not any(re.search(r"\d", c) for c in nxt)
        try:
            if sub_header:
                raise SheetError("sub-header below")
            detect(r)
        except SheetError:
            merged = _merge_header(r, nxt)
            try:
                detect(merged)
            except SheetError:
                continue
            rows = [merged, *rows[i + 2:]]
            break
        rows = rows[i:]
        break
    if len(rows) < 2:
        raise SheetError("The file needs a header row and at least one row of data.")
    if len(rows) - 1 > MAX_ROWS:
        raise SheetError(f"That file has {len(rows) - 1} rows. Please import at most {MAX_ROWS} at a time.")
    return rows


def _merge_header(top: list[str], sub: list[str]) -> list[str]:
    """'Closing Balance' spanning three columns over 'Quantity | Rate | Value' becomes
    'Closing Balance Quantity | Closing Balance Rate | Closing Balance Value'."""
    out, carry = [], ""
    for j in range(max(len(top), len(sub))):
        t = top[j] if j < len(top) else ""
        b = sub[j] if j < len(sub) else ""
        if t:
            carry = t
        out.append(f"{carry} {b}".strip() if b else t)
    return out


def _map(header: list[str], wanted: dict[str, tuple[str, ...]]) -> dict[str, int]:
    cols: dict[str, int] = {}
    normed = [_norm(h) for h in header]
    for key, names in wanted.items():
        for i, h in enumerate(normed):
            if h in names and i not in cols.values():
                cols[key] = i
                break
    return cols


def detect(header: list[str]) -> tuple[str, dict[str, int]]:
    from app.importers.csv_importer import _is_header
    if _is_header(header):
        raise SheetError("This looks like a bank statement. Add it under Bank statements instead.")
    items, parties = _map(header, ITEM_HEADERS), _map(header, PARTY_HEADERS)
    item_score = len(items) + (2 if "unit" in items else 0) + (1 if "stock" in items else 0)
    party_score = len(parties) + (2 if "kind" in parties or "phone" in parties else 0) + \
        (1 if any(k in parties for k in ("dues", "get", "give")) else 0)
    if item_score > party_score and "name" in items and ("unit" in items or "stock" in items):
        return "items", items
    if "name" in parties and any(k in parties for k in ("kind", "phone", "dues", "get", "give")):
        return "parties", parties
    raise SheetError("I couldn't tell what this file holds. Use the template: for items the columns are "
                     "Item, Unit, Stock, Reorder level; for people they are Name, Type, Phone, Old dues.")


def _dec(v: str, what: str) -> Decimal:
    v = (v or "").replace(",", "").replace("₹", "").replace("Rs", "").strip()
    if not v:
        return Decimal("0")
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise SheetError(f"{what} “{v}” isn't a number")
    if d < 0:
        raise SheetError(f"{what} can't be negative")
    return d


def check_rows(book, filename: str, content: bytes, refresh: bool = False) -> dict:
    """Read and check a file against the book. Returns kind, per-row results, and the new rows.
    refresh=True (the shop's other app is its main book): a customer or supplier already in the book
    whose balance in the file differs is returned in `updates` (status "update") instead of skipped."""
    from app.ledger import book as L
    rows = read_table(filename, content)
    kind, cols = detect(rows[0])
    get = lambda r, k: (r[cols[k]] if k in cols and cols[k] < len(r) else "").strip()  # noqa: E731
    have = {i.name.lower() for i in book.items} | {a.lower() for i in book.items for a in i.aliases} \
        if kind == "items" else {p.name.lower() for p in book.parties}
    def party(r):
        note = ""
        raw = get(r, "kind").lower()
        k = ("supplier" if re.search(r"supp|vendor|seller|creditor", raw) else
             "customer" if (not raw or re.search(r"cust|buyer|client|debtor|grahak", raw)) else None)
        if k is None:
            raise SheetError(f"type “{get(r, 'kind')}” should be customer or supplier")
        phone = L._phone(get(r, "phone"))
        dues_cell = get(r, "dues")
        side = re.search(r"\b(dr|cr)\.?$", dues_cell, re.IGNORECASE)
        if side:                                   # Tally: "18,200.00 Dr" = they owe you
            dues_cell = dues_cell[:side.start()]
            if "kind" not in cols:
                k = "customer" if side[1].lower() == "dr" else "supplier"
        dues = _dec(dues_cell, "Old dues")
        gets, gives = _dec(get(r, "get"), "Amount to get"), _dec(get(r, "give"), "Amount to give")
        if gets and gives:
            raise SheetError("has amounts in both get and give columns")
        if gets:
            k, dues = "customer", gets
        elif gives:
            k, dues = "supplier", gives
        elif ("get" in cols or "give" in cols) and "kind" not in cols:
            note = " (no balance and no type in the file, so added as a customer)"
        return k, phone, dues, note

    seen: set[str] = set()
    results, new, updates = [], [], []
    for n, r in enumerate(rows[1:], start=2):
        name = get(r, "name")
        res = {"row": n, "name": name, "status": "new", "reason": ""}
        try:
            if not name:
                raise SheetError("no name")
            if re.fullmatch(r"(grand )?totals?|sub ?total", name.strip().lower()):
                res.update(status="skip", reason="total row")
                results.append(res)
                continue
            nm = L._clean_name(name)
            res["name"] = nm
            if nm.lower() in have and refresh and kind == "parties" and nm.lower() not in seen:
                k, _phone, dues, _note = party(r)
                p = L._known(book, nm)
                if p.kind != k:
                    raise SheetError(f"is a {p.kind} in your book but a {k} in the file")
                before = L._owed(book, p)
                if before == dues:
                    res.update(status="skip", reason="balance already matches")
                else:
                    updates.append({"name": p.name, "kind": p.kind, "before": str(before), "after": str(dues)})
                    res.update(status="update", detail=f"{'owes you' if k == 'customer' else 'you owe'} "
                                                       f"{L.inr(before)} → {L.inr(dues)}")
            elif nm.lower() in have:
                res.update(status="skip", reason="already in your book")
            elif nm.lower() in seen:
                res.update(status="skip", reason="repeated in this file")
            elif kind == "items":
                qty_cell = get(r, "stock")
                m = re.fullmatch(r"([\d,]+(?:\.\d+)?)\s*([A-Za-z.]+)", qty_cell)
                if m:                                      # Tally: "310 kg", "22 bags"
                    qty_cell = m[1]
                if "unit" not in cols and m:
                    unit, note = L._unit(m[2].rstrip(".")), ""
                elif "unit" not in cols:
                    unit, note = "units", " (no unit column in the file, so counted in units)"
                elif not get(r, "unit"):
                    raise SheetError("unit is missing (bags, cartons, kg…)")
                else:
                    unit, note = L._unit(get(r, "unit")), ""
                stock, reorder = _dec(qty_cell, "Stock"), _dec(get(r, "reorder"), "Reorder level")
                new.append({"name": nm, "unit": unit, "qty": str(stock), "reorder": str(reorder),
                            "unit_note": get(r, "note")[:40]})
                res["detail"] = f"{L._num(stock)} {unit}" + (f", reorder at {L._num(reorder)}" if reorder else "") + note
            else:
                k, phone, dues, note = party(r)
                new.append({"name": nm, "kind": k, "phone": phone, "dues": str(dues)})
                res["detail"] = k + (f", owes you {L.inr(dues)}" if dues and k == "customer" else
                                     f", you owe {L.inr(dues)}" if dues else "") + note
            seen.add(nm.lower())
        except (SheetError, L.LedgerError) as exc:
            res.update(status="error", reason=str(exc).rstrip("."))
        results.append(res)
    return {"kind": kind, "rows": results, "new": new, "updates": updates,
            "counts": {s: sum(1 for x in results if x["status"] == s)
                       for s in (("new", "update", "skip", "error") if refresh else ("new", "skip", "error"))}}
