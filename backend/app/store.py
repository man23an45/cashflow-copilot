"""Holds one user's imported, categorised transactions in memory.

Phase 4 swaps this for PostgreSQL with per-user isolation; the interface
(add_csv / transactions) stays the same.
"""
from __future__ import annotations

from pathlib import Path

from app.importers.categoriser import Rule, categorise_all
from app.importers.csv_importer import import_csv, import_csv_text
from app.models import ImportResult, Transaction


class TransactionStore:
    def __init__(self, rules: list[Rule] | None = None, book=None) -> None:
        self.book = book            # app.ledger.book.Book: stock, invoices, payments (or None)
        self._txs: list[Transaction] = []
        self.rules = rules or []
        self.sources: list[str] = []

    def _add(self, result: ImportResult) -> ImportResult:
        categorise_all(result.transactions, self.rules)
        seen = {(t.date, t.amount, t.description, t.balance) for t in self._txs}
        new = [t for t in result.transactions
               if (t.date, t.amount, t.description, t.balance) not in seen]  # skip overlap
        self._txs.extend(new)
        self._txs.sort(key=lambda t: t.date)
        if result.transactions:
            self.sources.append(result.transactions[0].source)
        return result

    def add_csv(self, path: str | Path) -> ImportResult:
        return self._add(import_csv(path))

    def add_csv_text(self, text: str, source: str) -> ImportResult:
        return self._add(import_csv_text(text, source=source))

    @property
    def transactions(self) -> list[Transaction]:
        return list(self._txs)
