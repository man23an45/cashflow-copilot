from decimal import Decimal

from app.engine.summary import inr, summarise
from app.importers.categoriser import categorise_all
from app.importers.csv_importer import import_csv
from tests.conftest import FIXTURES


def test_summary_matches_statement():
    s = summarise(categorise_all(import_csv(FIXTURES / "icici_style.csv").transactions))
    assert s.total_in == Decimal("325111.40")
    assert s.total_out == Decimal("208058.50")
    assert s.net == Decimal("117052.90")
    assert s.closing_balance == Decimal("367052.90")
    assert sum(s.by_category.values()) == s.net
    assert s.by_category["Rent"] == Decimal("-45000")


def test_inr_formatting():
    assert inr(Decimal("1234567.5")) == "₹12,34,567.50"
    assert inr(Decimal("-842.5")) == "-₹842.50"
    assert inr(Decimal("100000")) == "₹1,00,000.00"
    assert inr(Decimal("999")) == "₹999.00"
