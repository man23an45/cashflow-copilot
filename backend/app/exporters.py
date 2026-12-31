"""Files for the accounting software a shop (or its CA) already uses, from the confirmed book.

Offered only when the shop chose TallyPrime or Zoho Books at setup and keeps its main book here
(mode "copilot"). Cancelled entries are left out (effective()). Nothing here changes the book.

- TallyPrime: XML in Tally's import format (Alt+O Import): masters.xml (party ledgers with their
  opening balances, and the sales/purchase/expense ledgers) and vouchers.xml (Sales, Purchase, Receipt,
  Payment vouchers). Accounting vouchers only: stock quantities are not posted.
- Zoho Books: CSV files for Zoho's own import screens (it asks you to match columns): invoices,
  payments received, bills, vendor payments, expenses. Counter (cash) sales go in as an invoice plus
  its payment, so customer balances stay right.

Each file covers the dates chosen; export each period once, or entries will be imported twice.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date
from decimal import Decimal
from xml.sax.saxutils import escape, quoteattr

from app.clock import today as _today
from app.ledger import book as L

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _plain(t: str) -> str:
    return _CONTROL.sub("", t)                 # characters XML doesn't allow


def _xml(t: str) -> str:
    return escape(_plain(t))


SALES, PURCHASE, CASH, BANK = "Sales Account", "Purchase Account", "Cash", "Bank Account"
WALK_IN = "Counter sales (walk-in)"


def _rs(x: Decimal) -> str:
    return f"{Decimal(x).quantize(Decimal('0.01'))}"


def _in(d: date, start: date | None, end: date | None) -> bool:
    return (start is None or d >= start) and (end is None or d <= end)


def _money_ledger(method: str) -> str:
    return CASH if method == "cash" else BANK


def _expense_ledger(category: str) -> str:
    name = category.strip().title() or "Shop Expenses"
    return name if "expense" in name.lower() else f"{name} Expenses"


def _line(book: L.Book, entry_id: str) -> tuple[str, Decimal | None]:
    """The item and quantity on a credit sale or purchase (same entry), if any."""
    m = next((m for m in book.movements if m.id == entry_id), None)
    if m is None:
        return "", None
    it = next((i for i in book.items if i.sku == m.sku), None)
    return (it.name if it else m.sku), m.qty


def _entry_of(obj_id: str) -> str:
    return obj_id.rsplit("-", 1)[-1] if "-" in obj_id else obj_id


def _is_opening(inv: L.Invoice) -> bool:
    return inv.id.startswith(("OB", "BAL"))


def _readme(app: str, book: L.Book, start, end, counts: dict[str, int]) -> str:
    span = f"{start or 'the start'} to {end or 'today'}"
    lines = [f"{app} export from Cashflow Copilot", f"Shop: {book.business}", f"Dates: {span}", ""]
    lines += [f"{k}: {v}" for k, v in counts.items()]
    lines.append("")
    if app == "TallyPrime":
        lines += [
            "How to import (TallyPrime):",
            "1. Open the company in TallyPrime and take a backup first.",
            "2. Press Alt+O (Import) > Masters, choose masters.xml. Ledgers that already exist may show as",
            "   errors or be skipped; that's fine. Check the party ledgers and their opening balances.",
            "3. Press Alt+O (Import) > Transactions, choose vouchers.xml.",
            "4. Open the Day Book for these dates and check the totals before closing the period.",
            "",
            f"Ledger names used: {SALES}, {PURCHASE}, {CASH}, {BANK}, one ledger per customer/supplier,",
            "and '<category> Expenses' ledgers. Rename them in the XML before importing if your company uses",
            "different names. Stock quantities are not posted (accounting vouchers only). Receipts and",
            "payments of dues use Cash, because the app doesn't record how a due was paid.",
        ]
    else:
        lines += [
            "How to import (Zoho Books): import the files in this order, each from its own screen",
            "(More icon > Import), and match the columns when Zoho asks:",
            "1. invoices.csv            Sales > Invoices > Import Invoices",
            "2. payments_received.csv   Sales > Payments Received > Import Payments",
            "3. bills.csv               Purchases > Bills > Import Bills",
            "4. vendor_payments.csv     Purchases > Payments Made > Import",
            "5. expenses.csv            Purchases > Expenses > Import Expenses",
            "Payments received and made are marked Cash (the app doesn't record how dues were paid); change",
            "the Payment Mode column before importing if needed.",
            "Opening balances are invoices/bills named 'Opening balance'. Counter sales are invoices",
            f"to '{WALK_IN}' with their payment, so they don't show as dues.",
        ]
    lines += ["", "Export each period once. Importing the same file twice adds the entries twice."]
    return "\n".join(lines) + "\n"


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


# ---- TallyPrime -----------------------------------------------------------------------------
def _envelope(report: str, messages: list[str]) -> str:
    body = "\n".join(f'<TALLYMESSAGE xmlns:UDF="TallyUDF">{m}</TALLYMESSAGE>' for m in messages)
    return ("<ENVELOPE>\n<HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>\n<BODY><IMPORTDATA>\n"
            f"<REQUESTDESC><REPORTNAME>{report}</REPORTNAME></REQUESTDESC>\n<REQUESTDATA>\n{body}\n"
            "</REQUESTDATA>\n</IMPORTDATA></BODY>\n</ENVELOPE>\n")


def _ledger_master(name: str, parent: str, opening: Decimal = Decimal("0")) -> str:
    ob = f"<OPENINGBALANCE>{_rs(opening)}</OPENINGBALANCE>" if opening else ""
    return (f"<LEDGER NAME={quoteattr(_plain(name))} ACTION=\"Create\"><NAME.LIST><NAME>{_xml(name)}</NAME></NAME.LIST>"
            f"<PARENT>{_xml(parent)}</PARENT>{ob}</LEDGER>")


def _voucher(kind: str, number: str, day: date, narration: str, party: str, debit: str, credit: str,
             amount: Decimal) -> str:
    """Two-line accounting voucher. In Tally XML a debit is ISDEEMEDPOSITIVE Yes with a negative amount."""
    a = _rs(amount)
    return (f"<VOUCHER VCHTYPE={quoteattr(kind)} ACTION=\"Create\"><DATE>{day:%Y%m%d}</DATE>"
            f"<VOUCHERTYPENAME>{kind}</VOUCHERTYPENAME><VOUCHERNUMBER>{_xml(number)}</VOUCHERNUMBER>"
            f"<PARTYLEDGERNAME>{_xml(party)}</PARTYLEDGERNAME><NARRATION>{_xml(narration)}</NARRATION>"
            f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{_xml(debit)}</LEDGERNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>"
            f"<AMOUNT>-{a}</AMOUNT></ALLLEDGERENTRIES.LIST>"
            f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{_xml(credit)}</LEDGERNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>"
            f"<AMOUNT>{a}</AMOUNT></ALLLEDGERENTRIES.LIST></VOUCHER>")


def tally(book: L.Book, start: date | None = None, end: date | None = None) -> tuple[str, bytes]:
    b = L.effective(book)
    opening: dict[str, Decimal] = {}
    for inv in b.invoices:
        if _is_opening(inv) and (end is None or inv.date <= end):
            # customer owes you = debit (negative in Tally); you owe a supplier = credit (positive)
            opening[inv.party] = opening.get(inv.party, Decimal("0")) + (-inv.amount if inv.kind == "sale" else inv.amount)
    masters = [_ledger_master(p.name, "Sundry Debtors" if p.kind == "customer" else "Sundry Creditors",
                              opening.get(p.name, Decimal("0"))) for p in b.parties]
    used = {SALES: "Sales Accounts", PURCHASE: "Purchase Accounts", BANK: "Bank Accounts"}
    if any(c.customer == "" for c in b.cash_sales):
        used[WALK_IN] = "Sundry Debtors"
    for x in b.expenses:
        used[_expense_ledger(x.category)] = "Indirect Expenses"
    masters += [_ledger_master(n, parent) for n, parent in used.items()]     # "Cash" exists in every company

    v: list[str] = []
    for inv in b.invoices:
        if _is_opening(inv) or not _in(inv.date, start, end):
            continue
        item, qty = _line(b, _entry_of(inv.id))
        what = f"{item} x {L._num(qty)}" if item and qty else ""
        if inv.kind == "sale":
            v.append(_voucher("Sales", inv.id, inv.date, f"Credit sale {what}".strip(), inv.party, inv.party, SALES, inv.amount))
        else:
            v.append(_voucher("Purchase", inv.id, inv.date, f"Purchase {what}".strip(), inv.party, PURCHASE, inv.party, inv.amount))
    for p in b.payments:
        if not _in(p.date, start, end):
            continue
        refs = ", ".join(a.invoice for a in p.allocations)
        if p.direction == "in":
            v.append(_voucher("Receipt", p.id, p.date, f"Received against {refs}", p.party, CASH, p.party, p.amount))
        else:
            v.append(_voucher("Payment", p.id, p.date, f"Paid against {refs}", p.party, p.party, CASH, p.amount))
    for c in b.cash_sales:
        if not _in(c.date, start, end):
            continue
        item = next((i.name for i in b.items if i.sku == c.sku), "") if c.sku else ""
        v.append(_voucher("Sales", c.id, c.date, f"Counter sale ({c.method}) {item}".strip(), c.customer or WALK_IN,
                          _money_ledger(c.method), SALES, c.amount))
    for x in b.expenses:
        if not _in(x.date, start, end):
            continue
        v.append(_voucher("Payment", x.id, x.date, f"{x.category} {x.note}".strip(), _money_ledger(x.paid_from),
                          _expense_ledger(x.category), _money_ledger(x.paid_from), x.amount))
    counts = {"Ledgers (masters.xml)": len(masters), "Vouchers (vouchers.xml)": len(v)}
    files = {"masters.xml": _envelope("All Masters", masters), "vouchers.xml": _envelope("Vouchers", v),
             "README.txt": _readme("TallyPrime", book, start, end, counts)}
    return f"tally-export-{(end or _today()):%Y-%m-%d}.zip", _zip(files)


# ---- Zoho Books -----------------------------------------------------------------------------
def _cell(v) -> str:
    """Text that a spreadsheet would run as a formula ("=…") is written as plain text."""
    t = "" if v is None else str(v)
    risky = t[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"[+-]?[\d.,]+", t)
    return "'" + t if risky else t


def _csv(header: list[str], rows: list[list]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows([[_cell(c) for c in r] for r in rows])
    return buf.getvalue()


def _split(amount: Decimal, qty: Decimal, note: str) -> tuple[str, str, str]:
    """Quantity and price that multiply back to the exact amount; ₹100 for 3 goes out as one line of ₹100."""
    rate = (amount / qty).quantize(Decimal("0.01"))
    if rate * qty == amount:
        return L._num(qty), _rs(rate), note
    return "1", _rs(amount), "; ".join(x for x in (note, f"Quantity {L._num(qty)}") if x)


def zoho(book: L.Book, start: date | None = None, end: date | None = None) -> tuple[str, bytes]:
    b = L.effective(book)
    d = lambda x: f"{x:%Y-%m-%d}"  # noqa: E731
    inv_h = ["Invoice Date", "Invoice Number", "Customer Name", "Due Date", "Item Name", "Quantity", "Item Price", "Notes"]
    bill_h = ["Bill Date", "Bill Number", "Vendor Name", "Due Date", "Item Name", "Quantity", "Rate", "Notes"]
    invoices, bills, paid_in, paid_out, expenses = [], [], [], [], []
    for inv in b.invoices:
        if not _in(inv.date, start, end):      # opening balances too: each in the period it was entered
            continue
        opening = _is_opening(inv)
        item, qty = ("Opening balance", Decimal("1")) if opening else _line(b, _entry_of(inv.id))
        qty = qty or Decimal("1")
        item = item or ("Sale" if inv.kind == "sale" else "Purchase")
        n, rate, note = _split(inv.amount, qty, inv.note)
        row = [d(inv.date), inv.id, inv.party, d(inv.due), item, n, rate, note]
        (invoices if inv.kind == "sale" else bills).append(row)
    for p in b.payments:
        if not _in(p.date, start, end):
            continue
        for a in p.allocations or [L.Allocation(invoice="", amount=p.amount)]:
            row = [d(p.date), p.id, p.party, _rs(p.amount),       # "Cash" when the owner didn't say how
                   "Bank Transfer" if p.note in ("By UPI", "By bank transfer") else "Credit Card" if p.note == "By card" else "Cash",
                   a.invoice, _rs(a.amount)]
            (paid_in if p.direction == "in" else paid_out).append(row)
    for c in b.cash_sales:
        if not _in(c.date, start, end):
            continue
        item = next((i.name for i in b.items if i.sku == c.sku), "") if c.sku else "Counter sale"
        qty = c.qty or Decimal("1")
        num = f"CS-{c.id}"
        n, rate, note = _split(c.amount, qty, f"Counter sale ({c.method})")
        invoices.append([d(c.date), num, c.customer or WALK_IN, d(c.date), item, n, rate, note])
        paid_in.append([d(c.date), c.id, c.customer or WALK_IN, _rs(c.amount),
                        {"upi": "Bank Transfer", "card": "Credit Card", "bank": "Bank Transfer"}.get(c.method, "Cash"),
                        num, _rs(c.amount)])
    for x in b.expenses:
        if _in(x.date, start, end):
            expenses.append([d(x.date), _expense_ledger(x.category), _rs(x.amount),
                             "Petty Cash" if x.paid_from == "cash" else "Bank", x.note, x.id])
    pay_h = ["Date", "Payment Number", "Customer Name", "Amount", "Payment Mode", "Invoice Number", "Amount Applied to Invoice"]
    vpay_h = ["Date", "Payment Number", "Vendor Name", "Amount", "Payment Mode", "Bill Number", "Amount Applied to Bill"]
    files = {
        "invoices.csv": _csv(inv_h, invoices),
        "payments_received.csv": _csv(pay_h, paid_in),
        "bills.csv": _csv(bill_h, bills),
        "vendor_payments.csv": _csv(vpay_h, paid_out),
        "expenses.csv": _csv(["Expense Date", "Expense Account", "Amount", "Paid Through", "Description", "Reference#"], expenses),
    }
    counts = {"Invoices": len(invoices), "Payments received": len(paid_in), "Bills": len(bills),
              "Vendor payments": len(paid_out), "Expenses": len(expenses)}
    files["README.txt"] = _readme("Zoho Books", book, start, end, counts)
    return f"zoho-books-export-{(end or _today()):%Y-%m-%d}.zip", _zip(files)
