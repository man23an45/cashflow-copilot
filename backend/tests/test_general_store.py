"""The demo general store (demo/general-store): 72 items and 33 people with the names a real shop has, and 100 messages.
Every saved entry, stock count and balance is checked against a count made without the app's code."""
import subprocess
import sys
from pathlib import Path

import pytest

from app.chat.names import Shield, short_forms
from app.ledger.book import Book, Item, LedgerError, Party, _qty

DEMO = Path(__file__).resolve().parents[2] / "demo" / "general-store"


def test_a_month_in_the_demo_shop_adds_up():
    r = subprocess.run([sys.executable, str(DEMO / "rehearse.py")], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert "Everything matches." in r.stdout


def _book():
    items = [("Milk 500 ml", "packs"), ("Sugar (loose)", "kg"), ("Sugar 1 kg pack", "packs"), ("Eggs", "trays"), ("Notebook 200 pages", "pieces")]
    return Book(business="t", items=[Item(sku=f"I{n}", name=a, unit=u, reorder_level=0) for n, (a, u) in enumerate(items)],
                parties=[Party(name="Flat 302", kind="customer"), Party(name="Sharma ji", kind="customer"), Party(name="Sharma Sweets", kind="customer")],
                movements=[], invoices=[], payments=[], log=[])


def test_numbers_inside_a_name_are_hidden_and_come_back():
    s = Shield(_book(), "Sold 2 pieces of Notebook 200 pages to Flat 302 at 50 each")
    assert "200" not in s.text and "302" not in s.text and " 2 pieces" in s.text and "50 each" in s.text
    assert s.open(s.text) == "Sold 2 pieces of Notebook 200 pages to Flat 302 at 50 each"
    assert s.open({"party": [w for w, n in s.names.items() if n == "Flat 302"]}) == {"party": ["Flat 302"]}


def test_plain_names_are_left_as_they_were():
    assert Shield(_book(), "Sharma Sweets paid 500").text == "Sharma Sweets paid 500"


def test_the_real_book_is_never_touched():
    b = _book()
    before = b.model_dump()
    Shield(b, "Flat 302 ko 2 Milk 500 ml diya")
    assert b.model_dump() == before


@pytest.mark.parametrize("name, said", [("Milk 500 ml", "milk"), ("Toffees", "toffee"), ("Sugar 1 kg pack", "sugar"), ("Bread (large)", "bread"),
                                        ("Potato chips Rs 10", "potato chips"), ("Sunflower oil 15 L tin", "sunflower oil")])
def test_short_names(name, said):
    assert said in short_forms(name)


@pytest.mark.parametrize("item, qty, unit, want", [(1, 500, "g", "0.5"), (0, 4, "packet", "4"), (0, 4, "pkts", "4"), (4, 2, "pcs", "2"), (3, 2, "tray", "2")])
def test_units_people_say(item, qty, unit, want):
    assert str(_qty(qty, _book().items[item], unit)) == want


@pytest.mark.parametrize("item, unit", [(3, "pieces"), (1, "pieces"), (0, "kg"), (4, "bottles")])
def test_a_unit_that_means_something_else_is_asked_about(item, unit):
    with pytest.raises(LedgerError, match="counted in"):
        _qty(6, _book().items[item], unit)
