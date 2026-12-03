"""Try the importer from the terminal.

    python -m app.cli path/to/statement.csv
"""
from __future__ import annotations

import sys

from app.engine.summary import inr, summarise
from app.importers.categoriser import categorise_all
from app.importers.csv_importer import import_csv


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    result = import_csv(argv[0])
    txs = categorise_all(result.transactions)
    print(f"Columns detected: {result.columns}")
    print(f"{len(txs)} transactions, {result.skipped_rows} non-transaction rows skipped")
    for w in result.warnings:
        print(f"WARNING: {w}")
    print()
    for t in txs:
        print(f"{t.date}  {inr(t.amount):>14}  {t.category:<26} {t.description[:50]}")
    s = summarise(txs)
    print(f"\n{s.start} to {s.end}")
    print(f"Money in   {inr(s.total_in):>14}")
    print(f"Money out  {inr(s.total_out):>14}")
    print(f"Net        {inr(s.net):>14}")
    if s.closing_balance is not None:
        print(f"Closing    {inr(s.closing_balance):>14}")
    print("\nBy category:")
    for cat, amt in s.by_category.items():
        print(f"  {cat:<26} {inr(amt):>14}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
