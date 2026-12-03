"""Tools Claude can call. Every number in an answer comes from here.

Each tool returns plain JSON-able data. Money is returned twice: as an exact
string ("-45000.00") and formatted for display ("-₹45,000.00").
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Callable

from app.engine.summary import inr, summarise
from app.models import Transaction
from app.store import TransactionStore


def _money(x: Decimal | None) -> dict[str, str] | None:
    return None if x is None else {"value": f"{x:.2f}", "display": inr(x)}


def _parse(d: str | None) -> date | None:
    return date.fromisoformat(d) if d else None


def _filter(txs: list[Transaction], start: str | None, end: str | None) -> list[Transaction]:
    s, e = _parse(start), _parse(end)
    return [t for t in txs if (s is None or t.date >= s) and (e is None or t.date <= e)]


def _tx_json(t: Transaction) -> dict[str, Any]:
    return {"date": t.date.isoformat(), "description": t.description,
            "amount": _money(t.amount), "category": t.category,
            "balance_after": _money(t.balance), "source": t.source}


DATE_PROPS = {
    "start_date": {"type": "string", "description": "Inclusive start, YYYY-MM-DD. Omit for all data."},
    "end_date": {"type": "string", "description": "Inclusive end, YYYY-MM-DD. Omit for all data."},
}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_data_coverage",
        "description": "Which statements are loaded and the date range they cover. Call this first "
                       "when unsure what period the user's data spans.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_cash_position",
        "description": "The latest known bank balance and its date.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_cashflow_summary",
        "description": "Money in, money out, net cashflow and totals by category for a period.",
        "input_schema": {"type": "object", "properties": DATE_PROPS},
    },
    {
        "name": "list_transactions",
        "description": "List transactions, optionally filtered by period, category, direction "
                       "or a search term in the description. Newest first.",
        "input_schema": {
            "type": "object",
            "properties": {
                **DATE_PROPS,
                "category": {"type": "string"},
                "direction": {"type": "string", "enum": ["inflow", "outflow"]},
                "search": {"type": "string", "description": "Case-insensitive text in the description."},
                "limit": {"type": "integer", "default": 20, "maximum": 100},
            },
        },
    },
    {
        "name": "get_largest_transactions",
        "description": "The largest inflows or outflows in a period.",
        "input_schema": {
            "type": "object",
            "properties": {**DATE_PROPS,
                           "direction": {"type": "string", "enum": ["inflow", "outflow"]},
                           "n": {"type": "integer", "default": 5, "maximum": 50}},
            "required": ["direction"],
        },
    },
]


class ToolRunner:
    def __init__(self, store: TransactionStore) -> None:
        self.store = store
        self._handlers: dict[str, Callable[..., Any]] = {
            "get_data_coverage": self.get_data_coverage,
            "get_cash_position": self.get_cash_position,
            "get_cashflow_summary": self.get_cashflow_summary,
            "list_transactions": self.list_transactions,
            "get_largest_transactions": self.get_largest_transactions,
        }

    def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handler = self._handlers.get(name)
        if handler is None:
            return {"error": f"Unknown tool {name}"}
        try:
            return handler(**(args or {}))
        except (ValueError, TypeError) as exc:   # bad dates/args -> let Claude retry
            return {"error": str(exc)}

    def _txs(self) -> list[Transaction]:
        txs = self.store.transactions
        if not txs:
            raise ValueError("No statements loaded yet. Ask the user to upload a bank statement CSV.")
        return txs

    def get_data_coverage(self) -> dict[str, Any]:
        txs = self.store.transactions
        if not txs:
            return {"loaded": False, "transactions": 0}
        return {"loaded": True, "transactions": len(txs), "sources": self.store.sources,
                "from": txs[0].date.isoformat(), "to": txs[-1].date.isoformat()}

    def get_cash_position(self) -> dict[str, Any]:
        last = next((t for t in reversed(self._txs()) if t.balance is not None), None)
        if last is None:
            return {"error": "Statements have no balance column, so the cash position is unknown."}
        return {"balance": _money(last.balance), "as_of": last.date.isoformat()}

    def get_cashflow_summary(self, start_date: str | None = None,
                             end_date: str | None = None) -> dict[str, Any]:
        txs = _filter(self._txs(), start_date, end_date)
        if not txs:
            return {"error": "No transactions in that period."}
        s = summarise(txs)
        return {"period": {"from": s.start.isoformat(), "to": s.end.isoformat()},
                "money_in": _money(s.total_in), "money_out": _money(s.total_out),
                "net": _money(s.net), "closing_balance": _money(s.closing_balance),
                "by_category": {k: _money(v) for k, v in s.by_category.items()},
                "transaction_count": len(txs)}

    def list_transactions(self, start_date: str | None = None, end_date: str | None = None,
                          category: str | None = None, direction: str | None = None,
                          search: str | None = None, limit: int = 20) -> dict[str, Any]:
        txs = _filter(self._txs(), start_date, end_date)
        if category:
            txs = [t for t in txs if t.category.lower() == category.lower()]
        if direction:
            txs = [t for t in txs if t.direction == direction]
        if search:
            txs = [t for t in txs if search.lower() in t.description.lower()]
        total = sum((t.amount for t in txs), Decimal("0"))
        shown = list(reversed(txs))[: max(1, min(limit, 100))]
        return {"matched": len(txs), "total_of_matched": _money(total),
                "transactions": [_tx_json(t) for t in shown]}

    def get_largest_transactions(self, direction: str, start_date: str | None = None,
                                 end_date: str | None = None, n: int = 5) -> dict[str, Any]:
        txs = [t for t in _filter(self._txs(), start_date, end_date) if t.direction == direction]
        txs.sort(key=lambda t: abs(t.amount), reverse=True)
        return {"transactions": [_tx_json(t) for t in txs[: max(1, min(n, 50))]]}
