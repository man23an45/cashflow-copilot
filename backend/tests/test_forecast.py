from datetime import date
from decimal import Decimal

import pytest

from app.engine.forecast import Change, counterparty_key, find_recurring, forecast
from app.store import TransactionStore

SAMPLE = "app/sample_data/sample_statement.csv"


@pytest.fixture(scope="module")
def txs():
    s = TransactionStore()
    s.add_csv(SAMPLE)
    return s.transactions


@pytest.mark.parametrize("desc,key", [
    ("IMPS-P2A-SALARY NOV-RAHUL SHARMA", "SALARY RAHUL SHARMA"),
    ("NEFT CR-HDFC0000123-ACME TRADERS PVT LTD-INV 1042", "ACME TRADERS"),
    ("RENT SEP 2026 OFFICE SPACE KORAMANGALA", "RENT KORAMANGALA"),
    ("ATW-512345XXXXXX-KORAMANGALA", "ATW KORAMANGALA"),
])
def test_counterparty_key(desc, key):
    assert counterparty_key(desc) == key


def test_finds_the_regular_items(txs):
    items = {i.name: i for i in find_recurring(txs)}
    assert items["Rent Koramangala"].amount == Decimal("-45000.00")
    assert items["Rent Koramangala"].day_of_month == 3
    assert items["Acme Traders"].direction == "inflow"
    assert items["GST payment"].amount_varies
    # one-off items are not recurring
    assert not any("Indigo" in n or "Refund" in n for n in items)


def test_forecast_schedules_next_month(txs):
    f = forecast(txs, days=30)
    assert f.as_of == date(2026, 11, 30) and f.start_balance == Decimal("518359.25")
    rent = [s for s in f.scheduled if s.name == "Rent Koramangala"]
    assert [s.date for s in rent] == [date(2026, 12, 3)]
    assert len(f.daily) == 30
    # the walk adds up: end = start + scheduled + irregular estimates
    total_sched = sum(s.amount for s in f.scheduled)
    assert abs(f.end_balance - (f.start_balance + total_sched + f.irregular_in - f.irregular_out)) < Decimal("0.05")


def test_conservative_is_lower(txs):
    assert forecast(txs, 30, conservative=True).end_balance < forecast(txs, 30).end_balance


def test_alert_threshold(txs):
    f = forecast(txs, 30, min_balance=Decimal("500000"))
    assert f.first_breach_date is not None and f.lowest_balance < Decimal("500000")
    assert forecast(txs, 30, min_balance=Decimal("100000")).first_breach_date is None


def test_what_if_delay_lowers_the_dip(txs):
    base = forecast(txs, 30)
    late = forecast(txs, 30, changes=[Change("delay", "acme", days=20)])
    assert late.lowest_balance == base.lowest_balance - Decimal("185000.00")
    assert late.end_balance == base.end_balance          # still arrives within 30 days


def test_what_if_one_off_and_remove(txs):
    base = forecast(txs, 30)
    buy = forecast(txs, 30, changes=[Change("one_off", "Laptop", Decimal("-150000"), date(2026, 12, 2))])
    assert buy.end_balance == base.end_balance - Decimal("150000.00")
    no_google = forecast(txs, 30, changes=[Change("remove", "google")])
    assert no_google.end_balance == base.end_balance + Decimal("1380.00")


def test_bad_inputs(txs):
    with pytest.raises(ValueError):
        forecast(txs, 0)
    with pytest.raises(ValueError):
        forecast(txs, 30, changes=[Change("delay", "nobody", days=3)])
    with pytest.raises(ValueError):
        forecast([], 30)
