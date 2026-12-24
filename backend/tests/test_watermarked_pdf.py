"""Statement PDFs often carry a diagonal watermark ("COPY", "SYNTHETIC DATA", the bank's name). Its letters
must not leak into the table cells, or amounts stop parsing and rows silently drop out."""
import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

from app.importers.csv_importer import import_csv_text
from app.importers.statement_files import to_statement_csv

ROWS = [
    ["Txn Date", "Description", "Debit", "Credit", "Balance"],
    ["01-01-2024", "NEFT Cr-CLOTHING INDUSTRIES LTD", "", "Rs. 6,086.63", "Rs. 65,218.35"],
    ["02-01-2024", "Chq Paid-KAUSHIK SAHA", "Rs. 23,702.04", "", "Rs. 41,516.31"],
    ["04-01-2024", "IMPS Dr-SHREYA SENGUPTA", "Rs. 2,177.93", "", "Rs. 39,338.38"],
    ["04-01-2024", "CASH-BNA-SELF-PAYEL SAHA", "", "Rs. 661.06", "Rs. 39,999.44"],
] + [[f"{d:02d}-01-2024", f"UPI/DR/PAYEE {d}", "Rs. 100.00", "", f"Rs. {39999.44 - 100 * (d - 4):,.2f}"] for d in range(5, 30)]


def _pdf() -> bytes:
    buf = io.BytesIO()

    def watermark(c, _doc):
        c.saveState()
        c.setFont("Helvetica-Bold", 32)
        c.setFillColor(colors.grey)
        c.translate(300, 420)
        c.rotate(30)
        for y in range(-400, 400, 90):
            c.drawCentredString(0, y, "SYNTHETIC DATA - MACHINE GENERATED")
        c.restoreState()

    t = Table(ROWS)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    SimpleDocTemplate(buf, pagesize=A4).build([t], onFirstPage=watermark, onLaterPages=watermark)
    return buf.getvalue()


def test_diagonal_watermark_does_not_break_rows():
    text, _ = to_statement_csv("statement.pdf", _pdf())
    r = import_csv_text(text)
    assert r.skipped_rows == 0
    assert len(r.transactions) == len(ROWS) - 1
    assert [t.amount for t in r.transactions[:4]] == [
        Decimal("6086.63"), Decimal("-23702.04"), Decimal("-2177.93"), Decimal("661.06")]
    assert r.warnings == []
