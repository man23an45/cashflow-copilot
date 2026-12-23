"""Generate realistic, fully synthetic sample files for import testing.

One made-up shop, "Shree Ganesh Kirana" (Pune), from 1 Oct to 31 Dec 2026. Its money moves
consistently through every source: the bank account, a UPI app, and a khata/billing app.
Layouts follow what common Indian exports look like (column names, preamble lines, date
formats, repeated page headers, multi-line narrations). Every file says it is synthetic.
No real bank, logo or person is reproduced; names, numbers and UPI IDs are invented.

Writes backend/tests/fixtures/realistic/* and expected.json (totals computed here from the
generated data, independently of the importers, so tests can check the importers).

    python3 scripts/make_realistic_samples.py
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "backend/tests/fixtures/realistic"
SYN = "SYNTHETIC SAMPLE - not a real document. Generated for software testing."
rng = random.Random(20261223)
D = Decimal

CUSTOMERS = ["Sharma Stores", "Gupta Kirana", "Reddy Supermart", "Joshi General Store", "Patil Provisions",
             "Kulkarni Mart", "Deshmukh Traders", "Naik Super Shop"]
SUPPLIERS = ["Patel Traders", "Mehta Agro", "Shree Sugar Co", "Assam Tea Traders", "Pune Oil Depot"]
WALKINS = ["RAHUL MORE", "PRIYA SALUNKE", "AMIT JADHAV", "SNEHA KALE", "VIKAS PAWAR", "KAVITA SHINDE",
           "SANJAY GAIKWAD", "POOJA BHOSALE", "NITIN THORAT", "MEERA KADAM"]


def money(x) -> D:
    return D(str(x)).quantize(D("0.01"))


def upi_ref() -> str:
    return str(rng.randint(400_000_000_000, 699_999_999_999))


def vpa(name: str) -> str:
    return name.lower().replace(" ", "")[:10] + rng.choice(["@okhdfcbank", "@ybl", "@paytm", "@oksbi", "@ibl"])


# ---- one ledger of events, used by every file -------------------------------------------
def events():
    ev = []
    d = date(2026, 10, 1)
    while d <= date(2026, 12, 31):
        # daily: several small UPI receipts from walk-ins (shop QR)
        for _ in range(rng.randint(3, 7)):
            ev.append(("upi_in", d, rng.choice(WALKINS), money(rng.choice([120, 180, 240, 350, 460, 520, 780, 1150, 1640]))))
        # most days: one or two UPI payments out (small supplies)
        if rng.random() < 0.5:
            ev.append(("upi_out", d, rng.choice(["Milk Dairy Pune", "Tea Stall Anna", "Auto Tempo Ganesh", "Packaging Mart"]),
                       money(rng.choice([150, 220, 380, 600, 900]))))
        # weekly: a customer pays a bill by NEFT/IMPS
        if d.weekday() == 2:
            ev.append(("neft_in", d, rng.choice(CUSTOMERS), money(rng.choice([8500, 12000, 15000, 22500, 31000]))))
        # fortnightly: pay a supplier by NEFT
        if d.day in (5, 20):
            ev.append(("neft_out", d, rng.choice(SUPPLIERS), money(rng.choice([18000, 24500, 36000, 41500]))))
        # monthly fixed costs
        if d.day == 1:
            ev.append(("rent", d, "Landlord Joshi", money(18000)))
        if d.day == 7:
            ev.append(("salary", d, "Helper Raju", money(9000)))
        if d.day == 12:
            ev.append(("electricity", d, "MSEDCL", money(rng.choice([2140, 2365, 2510]))))
        if d.day == 15:
            ev.append(("cash_dep", d, "Cash deposit", money(rng.choice([15000, 20000, 25000]))))
        if d.day == 28:
            ev.append(("charges", d, "SMS charges", money(17.70)))
        d += timedelta(days=1)
    return ev


EV = events()
OPENING = money(48250.75)


def bank_rows():
    """Bank view: every event, in date order, with a running balance."""
    bal, rows = OPENING, []
    for kind, d, who, amt in EV:
        ref = upi_ref()
        if kind == "upi_in":
            desc, dr, cr = f"UPI/{ref}/{who}/{vpa(who)}/Payment from Ph", None, amt
        elif kind == "upi_out":
            desc, dr, cr = f"UPI/{ref}/{who.upper()}/{vpa(who)}/Paid via UPI", amt, None
        elif kind == "neft_in":
            desc, dr, cr = f"NEFT CR-SBIN0001234-{who.upper()}-INV PAYMENT-{ref[:10]}", None, amt
        elif kind == "neft_out":
            desc, dr, cr = f"NEFT DR-HDFC0004567-{who.upper()}-NETBANK-{ref[:10]}", amt, None
        elif kind == "rent":
            desc, dr, cr = f"IMPS/P2A/{ref}/{who.upper()}/SHOP RENT", amt, None
        elif kind == "salary":
            desc, dr, cr = f"UPI/{ref}/{who.upper()}/salary", amt, None
        elif kind == "electricity":
            desc, dr, cr = f"BILLPAY/{who}/ELECTRICITY BILL/{ref[:8]}", amt, None
        elif kind == "cash_dep":
            desc, dr, cr = "CASH DEPOSIT BY SELF - CDM PUNE CAMP", None, amt
        else:
            desc, dr, cr = "SMS ALERT CHARGES INCL GST", amt, None
        bal = bal - (dr or 0) + (cr or 0)
        rows.append({"date": d, "desc": desc, "ref": ref[:12], "dr": dr, "cr": cr, "bal": money(bal), "kind": kind,
                     "who": who})
    return rows


BANK = bank_rows()


def fmt(x):
    return "" if x is None else f"{x:,.2f}"


def write_expected(extra: dict):
    total_in = sum((r["cr"] or 0) for r in BANK)
    total_out = sum((r["dr"] or 0) for r in BANK)
    exp = {"bank": {"rows": len(BANK), "money_in": str(money(total_in)), "money_out": str(money(total_out)),
                    "opening": str(OPENING), "closing": str(BANK[-1]["bal"]), "first": BANK[0]["date"].isoformat(),
                    "last": BANK[-1]["date"].isoformat()}}
    exp.update(extra)
    (OUT / "expected.json").write_text(json.dumps(exp, indent=2))


# ---- 1. SBI-style Excel: preamble, "Txn Date | Value Date | Description | Ref No./Cheque No. | Debit | Credit | Balance"
def sbi_xlsx():
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "Statement"
    for line in [[SYN], ["Account Name", ": SHREE GANESH KIRANA"], ["Address", ": SHOP 4, CAMP, PUNE 411001"],
                 ["Account Number", ": XXXXXXX4821"], ["Account Description", ": CURRENT ACCOUNT"],
                 ["Branch", ": PUNE CAMP"], ["IFSC Code", ": SMPL0000123"],
                 ["Statement From", ": 01 Oct 2026 to 31 Dec 2026"], ["Balance as on 1 Oct 2026", f": {OPENING:,.2f}"], []]:
        ws.append(line)
    ws.append(["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"])
    for r in BANK:
        ws.append([r["date"].strftime("%-d %b %Y"), r["date"].strftime("%-d %b %Y"), r["desc"], r["ref"],
                   fmt(r["dr"]), fmt(r["cr"]), fmt(r["bal"])])
    ws.append([]); ws.append(["**This is a computer generated statement and does not require a signature."])
    wb.save(OUT / "bank_sbi_style.xlsx")


# ---- 2. Axis-style CSV: "Tran Date,CHQNO,PARTICULARS,DR,CR,BAL,SOL"
def axis_csv():
    with open(OUT / "bank_axis_style.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([SYN]); w.writerow(["Name :- SHREE GANESH KIRANA"]); w.writerow(["Account No :- XXXXXXXX7710"])
        w.writerow(["Statement of Account No - XXXXXXXX7710 for the period (From : 01-10-2026 To : 31-12-2026)"]); w.writerow([])
        w.writerow(["Tran Date", "CHQNO", "PARTICULARS", "DR", "CR", "BAL", "SOL"])
        w.writerow(["01-10-2026", "", "OPENING BALANCE", "", "", f"{OPENING:.2f}", "123"])
        for r in BANK:
            w.writerow([r["date"].strftime("%d-%m-%Y"), "", r["desc"], f"{r['dr']:.2f}" if r["dr"] else "",
                        f"{r['cr']:.2f}" if r["cr"] else "", f"{r['bal']:.2f}", "123"])
        w.writerow([]); w.writerow(["Unless the constituent notifies the bank immediately of any discrepancy..."])


# ---- 3. Kotak-style CSV: one Amount column with Dr/Cr, balance with its own Dr/Cr
def kotak_csv():
    with open(OUT / "bank_kotak_style.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([SYN]); w.writerow(["Account No.", "XXXXXX3309"]); w.writerow(["Period", "01/10/2026 - 31/12/2026"]); w.writerow([])
        w.writerow(["Sl. No.", "Date", "Description", "Chq / Ref No.", "Amount", "Dr / Cr", "Balance", "Dr / Cr"])
        for i, r in enumerate(BANK, 1):
            amt, flag = (r["dr"], "DR") if r["dr"] else (r["cr"], "CR")
            w.writerow([i, r["date"].strftime("%d-%m-%Y"), r["desc"], r["ref"], f"{amt:,.2f}", flag, f"{r['bal']:,.2f}", "CR"])


# ---- 4/5. PDF statements: ruled table (HDFC-like columns), and text-only (no table lines) -----
def pdfs():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    small = ParagraphStyle("s", fontName="Helvetica", fontSize=7, leading=8.4)

    def head(story, title):
        story += [Paragraph(f"<b>{title}</b>", ParagraphStyle("t", fontName="Helvetica", fontSize=11)),
                  Paragraph(SYN, small), Spacer(1, 3 * mm),
                  Paragraph("SHREE GANESH KIRANA &nbsp;&nbsp; Account No: XXXXXXXX2290 &nbsp;&nbsp; "
                            "Statement From: 01/10/26 To: 31/12/26", small), Spacer(1, 3 * mm)]

    # (a) ruled table, header repeated on every page, multi-line narration
    story = []; head(story, "Statement of account (synthetic)")
    data = [["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"]]
    for r in BANK:
        data.append([r["date"].strftime("%d/%m/%y"), Paragraph(r["desc"], small), r["ref"], r["date"].strftime("%d/%m/%y"),
                     fmt(r["dr"]), fmt(r["cr"]), fmt(r["bal"])])
    t = Table(data, colWidths=[16 * mm, 62 * mm, 24 * mm, 16 * mm, 22 * mm, 22 * mm, 24 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 7), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("ALIGN", (4, 1), (-1, -1), "RIGHT")]))
    story.append(t)
    SimpleDocTemplate(str(OUT / "bank_statement_table.pdf"), pagesize=A4, leftMargin=10 * mm, rightMargin=10 * mm,
                      title="Synthetic bank statement").build(story)

    # (b) text-only: no grid, one amount + balance per line (sign must be inferred from the balance)
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(OUT / "bank_statement_textonly.pdf"), pagesize=A4)
    W, H = A4
    y = H - 20 * mm
    def header():
        nonlocal y
        c.setFont("Helvetica-Bold", 10); c.drawString(15 * mm, y, "ACCOUNT STATEMENT (synthetic)"); y -= 5 * mm
        c.setFont("Helvetica", 7); c.drawString(15 * mm, y, SYN); y -= 4 * mm
        c.drawString(15 * mm, y, "SHREE GANESH KIRANA   A/c XXXXXX5512   Period 01-10-2026 to 31-12-2026"); y -= 6 * mm
        c.setFont("Helvetica-Bold", 7)
        for x, h in [(15, "Date"), (35, "Particulars"), (150, "Amount"), (178, "Balance")]:
            c.drawString(x * mm, y, h)
        y -= 5 * mm; c.setFont("Helvetica", 7)
    header()
    c.drawString(15 * mm, y, "01-10-2026"); c.drawString(35 * mm, y, "Opening Balance"); c.drawRightString(195 * mm, y, f"{OPENING:,.2f}"); y -= 4.2 * mm
    for r in BANK:
        if y < 18 * mm:
            c.drawString(15 * mm, 10 * mm, "Page continues"); c.showPage(); y = H - 20 * mm; header()
        c.drawString(15 * mm, y, r["date"].strftime("%d-%m-%Y"))
        c.drawString(35 * mm, y, r["desc"][:62])
        c.drawRightString(168 * mm, y, fmt(r["dr"] or r["cr"]))
        c.drawRightString(195 * mm, y, fmt(r["bal"]))
        y -= 4.2 * mm
    c.save()


# ---- 6/7/8. UPI app statements -----------------------------------------------------------------
UPI = [e for e in EV if e[0] in ("upi_in", "upi_out", "salary")]


def upi_files():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    W, H = A4
    times = {}
    # PhonePe-style: "Date | Transaction Details | Type | Amount", sub-lines with time, Transaction ID, UTR, account
    c = canvas.Canvas(str(OUT / "upi_phonepe_style.pdf"), pagesize=A4)
    y = H - 20 * mm
    def ph_head():
        nonlocal y
        c.setFont("Helvetica-Bold", 11); c.drawString(15 * mm, y, "Transaction Statement for 98XXXXXX21 (synthetic)"); y -= 5 * mm
        c.setFont("Helvetica", 7); c.drawString(15 * mm, y, SYN); y -= 4 * mm
        c.drawString(15 * mm, y, "Oct 01, 2026 - Dec 31, 2026"); y -= 7 * mm
        c.setFont("Helvetica-Bold", 8)
        for x, h in [(15, "Date"), (45, "Transaction Details"), (150, "Type"), (172, "Amount")]:
            c.drawString(x * mm, y, h)
        y -= 6 * mm
    ph_head()
    for kind, d, who, amt in UPI:
        if y < 30 * mm:
            c.setFont("Helvetica", 7); c.drawString(15 * mm, 12 * mm, "Page footer: this is a system generated statement")
            c.showPage(); y = H - 20 * mm; ph_head()
        t = f"{rng.randint(8, 21):02d}:{rng.randint(0, 59):02d}"
        hh, mm_ = int(t[:2]), t[3:]
        tstr = f"{(hh - 1) % 12 + 1:02d}:{mm_} {'am' if hh < 12 else 'pm'}"
        out = kind != "upi_in"
        c.setFont("Helvetica", 8)
        c.drawString(15 * mm, y, d.strftime("%b %d, %Y"))
        c.drawString(45 * mm, y, (f"Paid to {who}" if out else f"Received from {who}"))
        c.drawString(150 * mm, y, "DEBIT" if out else "CREDIT")
        c.drawRightString(195 * mm, y, f"₹{amt:,.2f}".replace("₹", "Rs.") if False else f"INR {amt:,.2f}")
        y -= 4 * mm; c.setFont("Helvetica", 6.5)
        c.drawString(15 * mm, y, tstr); c.drawString(45 * mm, y, f"Transaction ID T26{rng.randint(10**15, 10**16 - 1)}")
        y -= 3.4 * mm; c.drawString(45 * mm, y, f"UTR No. {upi_ref()}")
        y -= 3.4 * mm; c.drawString(45 * mm, y, ("Debited from XX4821" if out else "Credited to XX4821")); y -= 5 * mm
    c.save()

    # Google Pay-style: "Date & time | Transaction details | Amount"
    c = canvas.Canvas(str(OUT / "upi_gpay_style.pdf"), pagesize=A4)
    y = H - 20 * mm
    def gp_head():
        nonlocal y
        c.setFont("Helvetica-Bold", 11); c.drawString(15 * mm, y, "Transaction statement (synthetic)"); y -= 5 * mm
        c.setFont("Helvetica", 7); c.drawString(15 * mm, y, SYN); y -= 4 * mm
        c.drawString(15 * mm, y, "Period: 01 October 2026 - 31 December 2026"); y -= 7 * mm
        c.setFont("Helvetica-Bold", 8)
        for x, h in [(15, "Date & time"), (50, "Transaction details"), (172, "Amount")]:
            c.drawString(x * mm, y, h)
        y -= 6 * mm
    gp_head()
    for kind, d, who, amt in UPI:
        if y < 25 * mm:
            c.showPage(); y = H - 20 * mm; gp_head()
        out = kind != "upi_in"
        c.setFont("Helvetica", 8)
        c.drawString(15 * mm, y, d.strftime("%d %b, %Y"))
        c.drawString(50 * mm, y, f"Paid to {who}" if out else f"Received from {who}")
        c.drawRightString(195 * mm, y, f"Rs.{amt:,.2f}")
        y -= 4 * mm; c.setFont("Helvetica", 6.5)
        c.drawString(15 * mm, y, f"{rng.randint(1, 12):02d}:{rng.randint(0, 59):02d} {rng.choice(['AM', 'PM'])}")
        c.drawString(50 * mm, y, f"UPI Transaction ID: {upi_ref()}"); y -= 3.4 * mm
        c.drawString(50 * mm, y, ("Paid by " if out else "Paid to ") + "Sample Bank 4821"); y -= 5 * mm
    c.save()

    # Paytm-style Excel: signed amounts with ₹
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "Passbook Payment History"
    ws.append([SYN]); ws.append(["UPI Statement for 01 Oct'26 - 31 Dec'26"]); ws.append([])
    ws.append(["Date", "Time", "Transaction Details", "Other Transaction Details (UPI ID or A/c No)", "Your Account",
               "Amount", "UPI Ref No.", "Order ID", "Remarks", "Tags", "Comment"])
    for kind, d, who, amt in UPI:
        out = kind != "upi_in"
        ws.append([d.strftime("%d/%m/%Y"), f"{rng.randint(8, 21):02d}:{rng.randint(0, 59):02d}:00",
                   f"Paid to {who}" if out else f"Received from {who}", vpa(who), "Sample Bank - 21",
                   f"{'-' if out else '+'}Rs.{amt:,.2f}", upi_ref(), "", "", "#Shopping" if out else "", ""])
    wb.save(OUT / "upi_paytm_style.xlsx")
    ins = sum(a for k, _, _, a in UPI if k == "upi_in"); outs = sum(a for k, _, _, a in UPI if k != "upi_in")
    return {"rows": len(UPI), "money_in": str(money(ins)), "money_out": str(money(outs))}


# ---- 9/10. Khata/billing app exports ---------------------------------------------------------------
def khata_files():
    from openpyxl import Workbook
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    people = []
    for i, n in enumerate(CUSTOMERS):
        people.append((n, f"9{rng.randint(100000000, 999999999)}", money(rng.choice([0, 1250, 4800, 7600, 12500, 18200])), "get"))
    for n in SUPPLIERS:
        people.append((n, f"9{rng.randint(100000000, 999999999)}", money(rng.choice([0, 6500, 14000, 22800])), "give"))
    # Khatabook-style customer report (PDF): Name | Phone | You'll Get | You'll Give
    data = [["Name", "Phone", "You'll Get", "You'll Give"]]
    for n, ph, amt, side in people:
        data.append([n, ph, f"{amt:,.2f}" if side == "get" and amt else "", f"{amt:,.2f}" if side == "give" and amt else ""])
    tg = sum(a for *_, a, s in people if s == "get"); tv = sum(a for *_, a, s in people if s == "give")
    data.append(["Total", "", f"{tg:,.2f}", f"{tv:,.2f}"])
    t = Table(data, colWidths=[60 * mm, 35 * mm, 35 * mm, 35 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee"))]))
    s = ParagraphStyle("s", fontName="Helvetica", fontSize=8)
    SimpleDocTemplate(str(OUT / "khata_khatabook_style_customers.pdf"), pagesize=A4, title="Customer report (synthetic)").build(
        [Paragraph("<b>Customer List Report (synthetic)</b>", s), Paragraph(SYN, s), Spacer(1, 4 * mm),
         Paragraph("Shree Ganesh Kirana - as on 31 Dec 2026", s), Spacer(1, 4 * mm), t])
    # Vyapar-style "All Parties" Excel: Name | Email | Phone No. | Receivable Balance | Payable Balance
    wb = Workbook(); ws = wb.active; ws.title = "All Parties"
    ws.append([SYN]); ws.append(["All Parties Report"]); ws.append([])
    ws.append(["#", "Name", "Email", "Phone No.", "Receivable Balance", "Payable Balance"])
    for i, (n, ph, amt, side) in enumerate(people, 1):
        ws.append([i, n, "", ph, float(amt) if side == "get" else 0, float(amt) if side == "give" else 0])
    ws.append(["", "Total", "", "", float(tg), float(tv)])
    wb.save(OUT / "khata_vyapar_style_all_parties.xlsx")
    # Vyapar-style "Stock Summary" Excel: Item Name | Sale Price | Purchase Price | Stock Qty | Stock Value
    items = [("Sugar", 44, 40, 310), ("Basmati Rice", 96, 82, 180), ("Toor Dal", 132, 118, 95), ("Sunflower Oil 1L", 158, 142, 64),
             ("Wheat Atta 10kg", 420, 385, 22), ("Tea 250g", 135, 118, 48), ("Parle-G 800g", 98, 88, 30)]
    wb = Workbook(); ws = wb.active; ws.title = "Stock Summary"
    ws.append([SYN]); ws.append(["Stock Summary Report"]); ws.append([])
    ws.append(["#", "Item Name", "Sale Price", "Purchase Price", "Stock Qty", "Stock Value"])
    for i, (n, sp, pp, q) in enumerate(items, 1):
        ws.append([i, n, sp, pp, q, pp * q])
    ws.append(["", "Total", "", "", sum(q for *_, q in items), sum(pp * q for _, _, pp, q in items)])
    wb.save(OUT / "khata_vyapar_style_stock_summary.xlsx")
    return {"people": len(people), "owed_to_you": str(money(tg)), "you_owe": str(money(tv)), "items": len(items),
            "customers_with_dues": sum(1 for *_, a, s in people if s == "get" and a), "people_rows": len(people)}


# ---- more Indian bank layouts (same money as BANK) ------------------------------------------
def more_indian_banks():
    from openpyxl import Workbook

    def csv_file(name, pre, header, row_fn):
        with open(OUT / name, "w", newline="") as f:
            w = csv.writer(f)
            for line in [[SYN], *pre, []]:
                w.writerow(line)
            w.writerow(header)
            for i, r in enumerate(BANK, 1):
                w.writerow(row_fn(i, r))

    def xlsx_file(name, pre, header, row_fn):
        wb = Workbook(); ws = wb.active
        for line in [[SYN], *pre, []]:
            ws.append(line)
        ws.append(header)
        for i, r in enumerate(BANK, 1):
            ws.append(row_fn(i, r))
        wb.save(OUT / name)

    d = lambda r, f="%d/%m/%Y": r["date"].strftime(f)  # noqa: E731
    csv_file("bank_hdfc_style.csv", [["Account No", "XXXXXXXX4410"]],
             ["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"],
             lambda i, r: [d(r, "%d/%m/%y"), r["desc"], r["ref"], d(r, "%d/%m/%y"), fmt(r["dr"]), fmt(r["cr"]), fmt(r["bal"])])
    xlsx_file("bank_icici_style.xlsx", [["DETAILED STATEMENT"], ["Account Number", "XXXXXXXX1187"]],
              ["S No.", "Value Date", "Transaction Date", "Cheque Number", "Transaction Remarks",
               "Withdrawal Amount (INR )", "Deposit Amount (INR )", "Balance (INR )"],
              lambda i, r: [i, d(r), d(r), "", r["desc"], float(r["dr"] or 0), float(r["cr"] or 0), float(r["bal"])])
    csv_file("bank_pnb_style.csv", [["Customer Name", "SHREE GANESH KIRANA"], ["Statement For", "2026/10/01 to 2026/12/31"]],
             ["Transaction Date", "Cheque Number", "Withdrawal", "Deposit", "Balance", "Narration"],
             lambda i, r: [d(r, "%d-%m-%Y"), "", fmt(r["dr"]), fmt(r["cr"]), f"{fmt(r['bal'])} Cr.", r["desc"]])
    xlsx_file("bank_bob_style.xlsx", [["Account Statement"], ["A/c No", "XXXXXXXXXX0921"]],
              ["TRAN DATE", "VALUE DATE", "NARRATION", "CHQ.NO.", "WITHDRAWAL(DR)", "DEPOSIT(CR)", "BALANCE(INR)"],
              lambda i, r: [d(r, "%d-%m-%Y"), d(r, "%d-%m-%Y"), r["desc"], "", fmt(r["dr"]), fmt(r["cr"]), fmt(r["bal"])])
    csv_file("bank_canara_style.csv", [["Account Number", "XXXXXXXX2204"], ["Searched By", "From 01-Oct-2026 To 31-Dec-2026"]],
             ["Txn Date", "Value Date", "Cheque No.", "Description", "Branch Code", "Debit", "Credit", "Balance"],
             lambda i, r: [d(r, "%d-%m-%Y %H:%M:%S").replace("00:00:00", f"{8 + i % 10:02d}:{i % 60:02d}:00"),
                           d(r, "%d %b %Y"), "", r["desc"], "1234", fmt(r["dr"]), fmt(r["cr"]), fmt(r["bal"])])
    csv_file("bank_union_style.csv", [["Account No", "XXXXXXXXXX5530"]],
             ["Date", "Tran Id", "Remarks", "Amount(Rs.)", "Balance(Rs.)"],
             lambda i, r: [d(r), f"S{70000000 + i}", r["desc"],
                           f"{fmt(r['dr'] or r['cr'])}({'Dr' if r['dr'] else 'Cr'})", f"{fmt(r['bal'])}(Cr)"])
    csv_file("bank_idfc_style.csv", [["Account Number", "XXXXXXXX6691"]],
             ["Transaction Date", "Value Date", "Particulars", "Cheque No", "Debit", "Credit", "Balance"],
             lambda i, r: [d(r, "%d-%b-%Y"), d(r, "%d-%b-%Y"), r["desc"], "", fmt(r["dr"]), fmt(r["cr"]), fmt(r["bal"])])


# ---- US banks: a made-up store in New Jersey, in dollars, dates month first -------------------
def us_events():
    ev, d = [], date(2026, 10, 1)
    vendors = ["SYSCO FOOD SERVICES", "RESTAURANT DEPOT", "PSE&G ELECTRIC", "VERIZON WIRELESS", "ADP PAYROLL"]
    while d <= date(2026, 12, 31):
        ev.append(("card_in", d, "SQUARE INC DEPOSIT", money(rng.choice([612.40, 845.10, 930.75, 1204.30, 1388.95]))))
        if rng.random() < 0.6:
            ev.append(("ach_out", d, rng.choice(vendors[:2]), money(rng.choice([214.18, 389.60, 702.15, 1120.00]))))
        if d.day == 1:
            ev.append(("rent", d, "ZELLE TO R MARTINEZ RENT", money(3200)))
        if d.day == 15:
            ev.append(("util", d, rng.choice(vendors[2:4]), money(rng.choice([186.42, 214.90, 241.07]))))
        if d.day in (14, 28):
            ev.append(("payroll", d, "ADP PAYROLL", money(rng.choice([2480.55, 2512.10]))))
        d += timedelta(days=1)
    bal, rows = money(18450.62), []
    for kind, d, who, amt in ev:
        signed = amt if kind == "card_in" else -amt
        bal += signed
        rows.append({"date": d, "desc": f"{who} {rng.randint(100000, 999999)}", "amt": signed, "bal": money(bal)})
    return rows


US = us_events()


def us_banks():
    def w(name, rows):
        with open(OUT / name, "w", newline="") as f:
            csv.writer(f).writerows(rows)
    mdy = lambda r: r["date"].strftime("%m/%d/%Y")  # noqa: E731
    w("us_chase_style.csv", [["Details", "Posting Date", "Description", "Amount", "Type", "Balance", "Check or Slip #"],
        *[["CREDIT" if r["amt"] > 0 else "DEBIT", mdy(r), f"{r['desc']} (SYNTHETIC)", f"{r['amt']:.2f}",
           "ACH_CREDIT" if r["amt"] > 0 else "ACH_DEBIT", f"{r['bal']:.2f}", ""] for r in reversed(US)]])
    w("us_bofa_style.csv", [["Description", "", "Summary Amt."], [SYN, "", ""],
        ["Beginning balance as of 10/01/2026", "", "18,450.62"],
        ["Total credits", "", f"{sum(r['amt'] for r in US if r['amt'] > 0):,.2f}"],
        ["Total debits", "", f"{sum(r['amt'] for r in US if r['amt'] < 0):,.2f}"],
        ["Ending balance as of 12/31/2026", "", f"{US[-1]['bal']:,.2f}"], [],
        ["Date", "Description", "Amount", "Running Bal."],
        ["10/01/2026", "Beginning balance as of 10/01/2026", "", "18,450.62"],
        *[[mdy(r), r["desc"], f"{r['amt']:,.2f}", f"{r['bal']:,.2f}"] for r in US]])
    w("us_wellsfargo_style.csv", [[mdy(r), f"{r['amt']:.2f}", "*", "", r["desc"]] for r in US])
    w("us_citi_style.csv", [["Status", "Date", "Description", "Debit", "Credit"],
        *[["Cleared", mdy(r), r["desc"], f"{-r['amt']:.2f}" if r["amt"] < 0 else "",
           f"{-r['amt']:.2f}" if r["amt"] > 0 else ""] for r in US]])
    w("us_capitalone_style.csv", [["Transaction Date", "Posted Date", "Card No.", "Description", "Category", "Debit", "Credit"],
        *[[r["date"].isoformat(), r["date"].isoformat(), "0042", r["desc"], "Other",
           f"{-r['amt']:.2f}" if r["amt"] < 0 else "", f"{r['amt']:.2f}" if r["amt"] > 0 else ""] for r in US]])
    return {"rows": len(US), "money_in": str(money(sum(r["amt"] for r in US if r["amt"] > 0))),
            "money_out": str(money(-sum(r["amt"] for r in US if r["amt"] < 0))), "closing": str(US[-1]["bal"])}


# ---- shop software: TallyPrime, Zoho Books, myBillBook ---------------------------------------
STOCK = [("Sugar", "kg", 310, 40), ("Basmati Rice", "kg", 180, 82), ("Toor Dal", "kg", 95, 118),
         ("Sunflower Oil 1L", "pcs", 64, 142), ("Wheat Atta 10kg", "bags", 22, 385), ("Tea 250g", "pcs", 48, 118)]


def shop_software():
    from openpyxl import Workbook
    people = [(n, f"9{rng.randint(100000000, 999999999)}", money(a), "get") for n, a in
              zip(CUSTOMERS[:5], [18200, 0, 12500, 7600, 4800])] + \
             [(n, f"9{rng.randint(100000000, 999999999)}", money(a), "give") for n, a in zip(SUPPLIERS[:3], [14000, 22800, 6500])]
    # TallyPrime Stock Summary: two-row header, quantity with unit in one cell
    wb = Workbook(); ws = wb.active; ws.title = "Stock Summary"
    for line in [[SYN], ["Shree Ganesh Kirana"], ["Stock Summary"], ["1-Oct-26 to 31-Dec-26"],
                 ["Particulars", "Closing Balance", "", ""], ["", "Quantity", "Rate", "Value"]]:
        ws.append(line)
    for n, u, q, rate in STOCK:
        ws.append([n, f"{q} {u}", rate, q * rate])
    ws.append(["Grand Total", "", "", sum(q * r for _, _, q, r in STOCK)])
    wb.save(OUT / "soft_tally_style_stock_summary.xlsx")
    # TallyPrime Group Outstandings (Sundry Debtors and Creditors): "Closing Balance" with Dr / Cr
    wb = Workbook(); ws = wb.active; ws.title = "Outstandings"
    for line in [[SYN], ["Shree Ganesh Kirana"], ["Group Outstandings"], ["Particulars", "Closing Balance"]]:
        ws.append(line)
    for n, _, a, side in people:
        ws.append([n, f"{a:,.2f} {'Dr' if side == 'get' else 'Cr'}" if a else ""])
    ws.append(["Grand Total", ""])
    wb.save(OUT / "soft_tally_style_outstandings.xlsx")
    # Zoho Books: contacts and items CSV exports
    with open(OUT / "soft_zohobooks_style_contacts.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Display Name", "Company Name", "Contact Type", "EmailID", "Mobile Phone", "Currency Code",
                    "Payment Terms", "Receivables", "Payables"])
        for n, ph, a, side in people:
            w.writerow([n, n, "customer" if side == "get" else "vendor", "", f"+91 {ph}", "INR", "Net 15",
                        f"{a:.2f}" if side == "get" else "0.00", f"{a:.2f}" if side == "give" else "0.00"])
    with open(OUT / "soft_zohobooks_style_items.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Item Name", "SKU", "Rate", "Purchase Rate", "Usage unit", "Stock On Hand", "Reorder Point", "Item Type"])
        for i, (n, u, q, rate) in enumerate(STOCK, 1):
            w.writerow([n, f"SGK-{i:03d}", rate + 6, rate, u, q, 10, "Inventory"])
    # myBillBook-style party list
    wb = Workbook(); ws = wb.active; ws.title = "Parties"
    ws.append([SYN]); ws.append([])
    ws.append(["Party Name", "Mobile Number", "Party Type", "Category", "Balance"])
    for n, ph, a, side in people:
        ws.append([n, ph, "Customer" if side == "get" else "Supplier", "Retail" if side == "get" else "Wholesale", float(a)])
    wb.save(OUT / "soft_mybillbook_style_parties.xlsx")
    return {"people": len(people), "owed_to_you": str(money(sum(a for *_, a, s in people if s == "get"))),
            "you_owe": str(money(sum(a for *_, a, s in people if s == "give"))), "items": len(STOCK),
            "stock_units": {n: [q, u] for n, u, q, _ in STOCK}}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    sbi_xlsx(); axis_csv(); kotak_csv(); pdfs()
    upi = upi_files(); khata = khata_files(); more_indian_banks()
    us = us_banks(); soft = shop_software()
    write_expected({"upi": upi, "khata": khata, "us": us, "software": soft})
    (OUT / "README.md").write_text(
        "# Realistic synthetic samples\n\n" + SYN + "\n\nOne made-up shop (Shree Ganesh Kirana, Pune), 1 Oct to 31 Dec 2026, "
        "seen through a bank account (three bank-style layouts, a ruled PDF and a text-only PDF), UPI apps "
        "(PhonePe-, Google Pay- and Paytm-style), khata/billing apps (Khatabook-style customer PDF, Vyapar-style "
        "parties and stock Excel) and accounting software (TallyPrime-, Zoho Books- and myBillBook-style exports). "
        "Indian bank layouts: SBI, HDFC, ICICI, Axis, Kotak, PNB, Bank of Baroda, Canara, Union, IDFC FIRST style. "
        "A second made-up store in New Jersey, in dollars, covers US layouts: Chase, Bank of America, Wells Fargo "
        "(no header row), Citi and Capital One style. Layouts follow common Indian exports; no real names, logos or documents. "
        "Regenerate with `python3 scripts/make_realistic_samples.py`. `expected.json` holds totals computed by the "
        "generator, independently of the importers. Replace or extend with real masked files when available.\n")
    print("written:", sorted(p.name for p in OUT.iterdir()))
