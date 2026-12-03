"""First slice of the cashflow engine: totals over a set of transactions.

All arithmetic uses Decimal so rupee figures are exact. The chatbot will
call functions like these as tools rather than doing maths itself.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.models import Transaction


@dataclass
class Summary:
    start: date
    end: date
    total_in: Decimal
    total_out: Decimal          # positive number
    net: Decimal
    closing_balance: Decimal | None
    by_category: dict[str, Decimal]  # signed totals


def summarise(txs: list[Transaction]) -> Summary:
    if not txs:
        raise ValueError("No transactions to summarise.")
    ordered = sorted(txs, key=lambda t: t.date)
    total_in = sum((t.amount for t in ordered if t.amount > 0), Decimal("0"))
    total_out = -sum((t.amount for t in ordered if t.amount < 0), Decimal("0"))
    by_cat: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for t in ordered:
        by_cat[t.category] += t.amount
    return Summary(
        start=ordered[0].date,
        end=ordered[-1].date,
        total_in=total_in,
        total_out=total_out,
        net=total_in - total_out,
        closing_balance=ordered[-1].balance,
        by_category=dict(sorted(by_cat.items(), key=lambda kv: kv[1])),
    )


def inr(x: Decimal) -> str:
    """Format in Indian digit grouping: 1234567.5 -> '₹12,34,567.50'."""
    sign = "-" if x < 0 else ""
    whole, frac = f"{abs(x):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}₹{whole}.{frac}"
