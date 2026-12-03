from collections import Counter
from datetime import date
from decimal import Decimal

import pytest

from app.importers.categoriser import Rule, categorise, categorise_all
from app.importers.csv_importer import import_csv
from app.models import Transaction
from tests.conftest import FIXTURES


def tx(desc, amount):
    return Transaction(date=date(2026, 11, 1), description=desc, amount=Decimal(amount))


@pytest.mark.parametrize("desc,amount,expected", [
    ("UPI-SWIGGY-swiggy@icici", "-300", "Food & meals"),
    ("ACH D- BAJAJ FINANCE LTD-EMI 4471", "-18250", "Loan EMI & repayments"),
    ("IMPS-P2A-SALARY NOV-RAHUL", "-62000", "Salaries & wages"),
    ("GST PAYMENT CHALLAN", "-27540", "Taxes & GST"),
    ("GST ON CHARGES", "-90", "Bank charges"),            # charges beat GST
    ("POS GOOGLE *GSUITE", "-1380", "Software & subscriptions"),
    ("GOOGLE ADS 123", "-5000", "Marketing & ads"),        # ads beat software
    ("ATW-5123-KORAMANGALA", "-10000", "Cash withdrawal"),
    ("INT.PD:01-11-2026", "312.40", "Interest income"),
    ("NEFT CR-ACME TRADERS", "185000", "Customer receipts"),
    ("NEFT DR-KUMAR PRINTERS", "-23400", "Other expenses"),
    ("SALES INVOICE 22", "-100", "Other expenses"),         # 'SAL' must not match 'SALES'
])
def test_rules(desc, amount, expected):
    assert categorise(tx(desc, amount)) == expected


def test_direction_matters():
    # A refund only counts as a refund when money comes in.
    assert categorise(tx("REFUND AMAZON", "1299")) == "Refunds & reversals"
    assert categorise(tx("AMAZON ORDER", "-1299")) == "Office & supplies"


def test_user_rules_take_priority():
    custom = [Rule("Supplier payments", "outflow", ("KUMAR PRINTERS",))]
    assert categorise(tx("NEFT DR-KUMAR PRINTERS", "-23400"), custom) == "Supplier payments"


def test_sample_statement_mostly_categorised():
    txs = categorise_all(import_csv(FIXTURES / "hdfc_style.csv").transactions)
    counts = Counter(t.category for t in txs)
    assert counts["Other expenses"] <= 1   # only the unknown vendor
