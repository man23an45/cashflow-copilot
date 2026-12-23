"""Spreadsheet import (Notion #43): items or customers/suppliers from a CSV or Excel file.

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
    "name": ("item", "item name", "name", "product", "product name", "particulars", "description", "saman"),
    "unit": ("unit", "units", "uom", "unit of measure", "pack"),
    "stock": ("stock", "qty", "quantity", "opening stock", "stock in hand", "in stock", "closing stock", "balance qty",
              "stock qty", "stock quantity", "current stock", "closing qty", "available qty"),
    "reorder": ("reorder", "reorder level", "reorder at", "min", "minimum", "min stock", "reorder point",
                "min stock qty", "minimum stock qty", "low stock level"),
    "note": ("note", "size", "unit note", "pack size", "weight"),
}
PARTY_HEADERS = {
    "name": ("name", "party", "party name", "customer", "customer name", "supplier", "supplier name", "ledger"),
    "kind": ("type", "kind", "customer/supplier", "party type", "category"),
    "phone": ("phone", "mobile", "mobile no", "phone no", "phone number", "contact", "contact no", "whatsapp", "number"),
    "dues": ("dues", "old dues", "balance", "opening balance", "amount due", "outstanding", "due", "baki", "udhaar"),
    # khata-app exports keep two columns: what customers owe you, and what you owe suppliers
    "get": ("you ll get", "you will get", "receivable balance", "receivable", "to receive", "to collect", "lena"),
    "give": ("you ll give", "you will give", "payable balance", "payable", "to pay", "dena"),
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
    # exports often start with a title or notes: start at the first row that looks like a header
    for i, r in enumerate(rows[:15]):
        try:
            detect(r)
        except SheetError:
            continue
        rows = rows[i:]
        break
    if len(rows) < 2:
        raise SheetError("The file needs a header row and at least one row of data.")
    if len(rows) - 1 > MAX_ROWS:
        raise SheetError(f"That file has {len(rows) - 1} rows. Please import at most {MAX_ROWS} at a time.")
    return rows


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


def check_rows(book, filename: str, content: bytes) -> dict:
    """Read and check a file against the book. Returns kind, per-row results, and the new rows."""
    from app.ledger import book as L
    rows = read_table(filename, content)
    kind, cols = detect(rows[0])
    get = lambda r, k: (r[cols[k]] if k in cols and cols[k] < len(r) else "").strip()  # noqa: E731
    have = {i.name.lower() for i in book.items} | {a.lower() for i in book.items for a in i.aliases} \
        if kind == "items" else {p.name.lower() for p in book.parties}
    seen: set[str] = set()
    results, new = [], []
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
            if nm.lower() in have:
                res.update(status="skip", reason="already in your book")
            elif nm.lower() in seen:
                res.update(status="skip", reason="repeated in this file")
            elif kind == "items":
                if "unit" not in cols:
                    unit, note = "units", " (no unit column in the file, so counted in units)"
                elif not get(r, "unit"):
                    raise SheetError("unit is missing (bags, cartons, kg…)")
                else:
                    unit, note = L._unit(get(r, "unit")), ""
                stock, reorder = _dec(get(r, "stock"), "Stock"), _dec(get(r, "reorder"), "Reorder level")
                new.append({"name": nm, "unit": unit, "qty": str(stock), "reorder": str(reorder),
                            "unit_note": get(r, "note")[:40]})
                res["detail"] = f"{L._num(stock)} {unit}" + (f", reorder at {L._num(reorder)}" if reorder else "") + note
            else:
                raw = get(r, "kind").lower()
                k = ("supplier" if re.search(r"supp|vendor|seller|creditor", raw) else
                     "customer" if (not raw or re.search(r"cust|buyer|client|debtor|grahak", raw)) else None)
                if k is None:
                    raise SheetError(f"type “{get(r, 'kind')}” should be customer or supplier")
                phone = L._phone(get(r, "phone"))
                dues = _dec(get(r, "dues"), "Old dues")
                gets, gives = _dec(get(r, "get"), "Amount to get"), _dec(get(r, "give"), "Amount to give")
                if gets and gives:
                    raise SheetError("has amounts in both get and give columns")
                if gets:
                    k, dues = "customer", gets
                elif gives:
                    k, dues = "supplier", gives
                elif ("get" in cols or "give" in cols) and "kind" not in cols:
                    res["note"] = " (no balance and no type in the file, so added as a customer)"
                new.append({"name": nm, "kind": k, "phone": phone, "dues": str(dues)})
                res["detail"] = k + (f", owes you {L.inr(dues)}" if dues and k == "customer" else
                                     f", you owe {L.inr(dues)}" if dues else "") + res.pop("note", "")
            seen.add(nm.lower())
        except (SheetError, L.LedgerError) as exc:
            res.update(status="error", reason=str(exc).rstrip("."))
        results.append(res)
    return {"kind": kind, "rows": results, "new": new,
            "counts": {s: sum(1 for x in results if x["status"] == s) for s in ("new", "skip", "error")}}
