from datetime import date
from decimal import Decimal

import pytest

from app.importers.csv_importer import import_csv, import_csv_text, parse_amount, parse_date
from tests.conftest import FIXTURES

EXPECTED_IN = Decimal("325111.40")
EXPECTED_OUT = Decimal("208058.50")
EXPECTED_CLOSING = Decimal("367052.90")


@pytest.mark.parametrize("name", ["hdfc_style.csv", "icici_style.csv", "drcr_style.csv"])
def test_each_bank_layout_imports_identically(name):
    r = import_csv(FIXTURES / name)
    txs = r.transactions
    assert len(txs) == 17
    assert r.warnings == []                       # running balances reconcile
    assert txs[0].date == date(2026, 11, 1)       # sorted oldest first
    assert txs[-1].balance == EXPECTED_CLOSING
    assert sum(t.amount for t in txs if t.amount > 0) == EXPECTED_IN
    assert -sum(t.amount for t in txs if t.amount < 0) == EXPECTED_OUT


def test_hdfc_preamble_and_footer_skipped():
    r = import_csv(FIXTURES / "hdfc_style.csv")
    assert r.columns["date"] == "Date"
    assert r.columns["debit"] == "Withdrawal Amt."
    assert r.skipped_rows == 1                    # the footer line


def test_icici_uses_transaction_date_not_value_date():
    r = import_csv(FIXTURES / "icici_style.csv")
    assert r.columns["date"] == "Transaction Date"


def test_signs():
    r = import_csv(FIXTURES / "drcr_style.csv")
    rent = next(t for t in r.transactions if "RENT" in t.description)
    assert rent.amount == Decimal("-45000") and rent.direction == "outflow"


def test_balance_mismatch_is_flagged():
    text = (
        "Date,Narration,Withdrawal Amt.,Deposit Amt.,Closing Balance\n"
        "01/11/26,A,,100.00,1100.00\n"
        "02/11/26,B,50.00,,1000.00\n"   # should be 1050.00
    )
    r = import_csv_text(text)
    assert len(r.warnings) == 1


def test_no_header_raises():
    with pytest.raises(ValueError):
        import_csv_text("foo,bar\n1,2\n")


@pytest.mark.parametrize("text,expected", [
    ("1,23,456.78", Decimal("123456.78")),
    ("₹ 500", Decimal("500")),
    ("(200.00)", Decimal("-200.00")),
    ("1500.00 Cr", Decimal("1500.00")),
    ("1500.00Dr", Decimal("-1500.00")),
    ("", None),
    ("-", None),
])
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["05/11/26", "05/11/2026", "05-11-2026", "05 Nov 2026",
                                  "05-Nov-2026", "2026-11-05", "05.11.2026"])
def test_parse_date(text):
    assert parse_date(text) == date(2026, 11, 5)
