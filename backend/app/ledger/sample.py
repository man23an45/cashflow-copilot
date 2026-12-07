"""Synthetic sample business for demos and tests. No real people or firms."""
from __future__ import annotations

from app.ledger.book import Book

SAMPLE_BOOK = {
    "business": "Sri Lakshmi Traders (sample)",
    "items": [
        {"sku": "RICE-BAS", "name": "Basmati rice", "unit": "cartons", "unit_note": "25 kg each",
         "reorder_level": 30, "aliases": ["rice", "basmati"]},
        {"sku": "DAL-TOOR", "name": "Toor dal", "unit": "bags", "unit_note": "30 kg each",
         "reorder_level": 15, "aliases": ["dal", "toor", "arhar"]},
        {"sku": "OIL-SUN", "name": "Sunflower oil", "unit": "tins", "unit_note": "15 litres each",
         "reorder_level": 20, "aliases": ["oil", "sunflower"]},
        {"sku": "SUGAR", "name": "Sugar", "unit": "bags", "unit_note": "50 kg each",
         "reorder_level": 10, "aliases": ["cheeni"]},
        {"sku": "ATTA", "name": "Wheat atta", "unit": "bags", "unit_note": "10 kg each",
         "reorder_level": 25, "aliases": ["atta", "wheat", "flour"]},
        {"sku": "TEA", "name": "Tea", "unit": "cartons", "unit_note": "24 packs of 250 g",
         "reorder_level": 8, "aliases": ["chai"]},
    ],
    "parties": [
        {"name": "Sharma Stores", "kind": "customer", "phone": "+91 90000 00001"},
        {"name": "Gupta Kirana", "kind": "customer", "phone": "+91 90000 00002"},
        {"name": "Reddy Supermart", "kind": "customer", "phone": "+91 90000 00003"},
        {"name": "Patel Traders", "kind": "supplier"},
        {"name": "Mehta Agro", "kind": "supplier"},
        {"name": "Shree Sugar Co", "kind": "supplier"},
        {"name": "Assam Tea Traders", "kind": "supplier"},
    ],
    "movements": [
        # opening stock on 1 Nov 2026
        {"id": "M001", "date": "2026-11-01", "type": "opening", "sku": "RICE-BAS", "qty": 40},
        {"id": "M002", "date": "2026-11-01", "type": "opening", "sku": "DAL-TOOR", "qty": 13},
        {"id": "M003", "date": "2026-11-01", "type": "opening", "sku": "OIL-SUN", "qty": 30},
        {"id": "M004", "date": "2026-11-01", "type": "opening", "sku": "SUGAR", "qty": 12},
        {"id": "M005", "date": "2026-11-01", "type": "opening", "sku": "ATTA", "qty": 42},
        {"id": "M006", "date": "2026-11-01", "type": "opening", "sku": "TEA", "qty": 12},
        # November activity
        {"id": "M007", "date": "2026-11-05", "type": "sold", "sku": "SUGAR", "qty": 4, "party": "Sharma Stores"},
        {"id": "M008", "date": "2026-11-05", "type": "sold", "sku": "ATTA", "qty": 20, "party": "Sharma Stores"},
        {"id": "M009", "date": "2026-11-08", "type": "received", "sku": "SUGAR", "qty": 6, "party": "Shree Sugar Co"},
        {"id": "M010", "date": "2026-11-10", "type": "sold", "sku": "DAL-TOOR", "qty": 6, "party": "Reddy Supermart"},
        {"id": "M011", "date": "2026-11-10", "type": "sold", "sku": "OIL-SUN", "qty": 9, "party": "Reddy Supermart"},
        {"id": "M012", "date": "2026-11-10", "type": "sold", "sku": "TEA", "qty": 5, "party": "Reddy Supermart"},
        {"id": "M013", "date": "2026-11-12", "type": "received", "sku": "DAL-TOOR", "qty": 12, "party": "Mehta Agro"},
        {"id": "M014", "date": "2026-11-12", "type": "received", "sku": "OIL-SUN", "qty": 10, "party": "Mehta Agro"},
        {"id": "M015", "date": "2026-11-12", "type": "received", "sku": "ATTA", "qty": 18, "party": "Mehta Agro"},
        {"id": "M016", "date": "2026-11-15", "type": "sold", "sku": "OIL-SUN", "qty": 18, "party": "Gupta Kirana"},
        {"id": "M017", "date": "2026-11-18", "type": "received", "sku": "TEA", "qty": 6, "party": "Assam Tea Traders"},
        {"id": "M018", "date": "2026-11-20", "type": "received", "sku": "RICE-BAS", "qty": 20, "party": "Patel Traders"},
        {"id": "M019", "date": "2026-11-22", "type": "sold", "sku": "RICE-BAS", "qty": 12, "party": "Sharma Stores"},
        {"id": "M020", "date": "2026-11-22", "type": "sold", "sku": "DAL-TOOR", "qty": 8, "party": "Sharma Stores"},
        {"id": "M021", "date": "2026-11-28", "type": "sold", "sku": "RICE-BAS", "qty": 16, "party": "Gupta Kirana"},
        {"id": "M022", "date": "2026-11-28", "type": "sold", "sku": "ATTA", "qty": 22, "party": "Gupta Kirana"},
    ],
    "invoices": [
        {"id": "INV-101", "kind": "sale", "party": "Sharma Stores", "date": "2026-11-05", "due": "2026-11-20", "amount": 48000},
        {"id": "INV-102", "kind": "sale", "party": "Reddy Supermart", "date": "2026-11-10", "due": "2026-11-25", "amount": 27000},
        {"id": "INV-103", "kind": "sale", "party": "Gupta Kirana", "date": "2026-11-15", "due": "2026-11-30", "amount": 18400},
        {"id": "INV-104", "kind": "sale", "party": "Sharma Stores", "date": "2026-11-22", "due": "2026-12-07", "amount": 36000},
        {"id": "INV-105", "kind": "sale", "party": "Gupta Kirana", "date": "2026-11-28", "due": "2026-12-13", "amount": 52500},
        {"id": "BILL-201", "kind": "purchase", "party": "Patel Traders", "date": "2026-11-20", "due": "2026-12-05", "amount": 64000},
        {"id": "BILL-202", "kind": "purchase", "party": "Mehta Agro", "date": "2026-11-12", "due": "2026-11-27", "amount": 41500},
    ],
    "payments": [
        {"id": "P001", "date": "2026-11-18", "direction": "in", "party": "Sharma Stores", "amount": 48000,
         "allocations": [{"invoice": "INV-101", "amount": 48000}]},
        {"id": "P002", "date": "2026-11-25", "direction": "out", "party": "Patel Traders", "amount": 30000,
         "allocations": [{"invoice": "BILL-201", "amount": 30000}]},
        {"id": "P003", "date": "2026-11-26", "direction": "out", "party": "Mehta Agro", "amount": 41500,
         "allocations": [{"invoice": "BILL-202", "amount": 41500}]},
        {"id": "P004", "date": "2026-11-29", "direction": "in", "party": "Gupta Kirana", "amount": 18400,
         "allocations": [{"invoice": "INV-103", "amount": 18400}]},
        {"id": "P005", "date": "2026-12-02", "direction": "in", "party": "Gupta Kirana", "amount": 20000,
         "allocations": [{"invoice": "INV-105", "amount": 20000}]},
    ],
    "log": [],
}


def sample_book() -> Book:
    return Book.model_validate(SAMPLE_BOOK)
