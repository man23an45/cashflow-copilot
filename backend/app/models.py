"""Core data model shared by importers, the cashflow engine and the chatbot."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class Transaction:
    """One bank transaction, normalised across banks.

    amount is signed in INR: positive = money in, negative = money out.
    """

    date: date
    description: str
    amount: Decimal
    balance: Decimal | None = None
    reference: str = ""
    source: str = ""
    category: str = "Uncategorised"
    account: int = 0                 # statements of one bank account share a number (app/store.py)
    direction: str = field(init=False)

    def __post_init__(self) -> None:
        self.direction = "inflow" if self.amount > 0 else "outflow"


@dataclass
class ImportResult:
    transactions: list[Transaction]
    columns: dict[str, str]          # role -> header found in the file
    skipped_rows: int = 0
    warnings: list[str] = field(default_factory=list)
