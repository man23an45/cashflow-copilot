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
        self.registers: list[tuple[str, list[Transaction]]] = []      # the shop's own sales records: never mixed with bank money
        self.rules = rules or []
        self.sources: list[str] = []

    def _add(self, result: ImportResult) -> ImportResult:
        if result.register:
            have = {(t.date, t.amount, t.description, t.reference) for _, rows in self.registers for t in rows}
            fresh = [t for t in result.transactions if (t.date, t.amount, t.description, t.reference) not in have]
            if fresh:
                self.registers.append((result.transactions[0].source, sorted(fresh, key=lambda t: t.date)))
            return result
        categorise_all(result.transactions, self.rules)
        seen = {(t.date, t.amount, t.description, t.balance) for t in self._txs}
        new = [t for t in result.transactions
               if (t.date, t.amount, t.description, t.balance) not in seen]  # skip overlap
        self._assign_account(result.transactions, new)
        self._txs.extend(new)
        self._txs.sort(key=lambda t: t.date)
        if result.transactions:
            self.sources.append(result.transactions[0].source)
        return result

    def _assign_account(self, rows: list[Transaction], new: list[Transaction]) -> None:
        """Two statements that cover the same days but share no rows are two bank accounts, so their
        balances are added up. Anything less certain is treated as the same account."""
        rows = [t for t in rows if t.balance is not None]
        if not rows:
            return
        first, last = min(t.date for t in rows), max(t.date for t in rows)
        shared = {(t.date, t.amount, t.description, t.balance) for t in rows}
        accounts: dict[int, list[Transaction]] = {}
        for t in self._txs:
            if t.balance is not None:
                accounts.setdefault(t.account, []).append(t)
        home = next((a for a, ts in accounts.items()
                     if any((t.date, t.amount, t.description, t.balance) in shared for t in ts)), None)
        if home is None:
            for a, ts in accounts.items():
                overlap = (min(last, max(t.date for t in ts)) - max(first, min(t.date for t in ts))).days
                if overlap < 2:
                    home = a
        if home is None:
            home = max(accounts, default=-1) + 1
        for t in new:
            t.account = home

    def add_csv(self, path: str | Path) -> ImportResult:
        return self._add(import_csv(path))

    def add_csv_text(self, text: str, source: str) -> ImportResult:
        return self._add(import_csv_text(text, source=source))

    @property
    def transactions(self) -> list[Transaction]:
        return list(self._txs)
