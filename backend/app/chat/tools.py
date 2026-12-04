"""Tools Claude can call. Every number in an answer comes from here.

Each tool returns plain JSON-able data. Money is returned twice: as an exact
string ("-45000.00") and formatted for display ("-₹45,000.00").
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Callable

from app.engine.forecast import Change, find_recurring, forecast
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


TOOL_SCHEMAS += [
    {
        "name": "get_recurring_items",
        "description": "Regular payments and receipts detected from history (rent, salaries, EMIs, "
                       "subscriptions, retainer clients) with their usual amount, day and next due date.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_forecast",
        "description": "Projected bank balance for the coming days: recurring items on their usual "
                       "dates plus average irregular activity. Use for 'will I run short', 'next month', "
                       "'cash in 60 days'. conservative=true leaves out irregular income.",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "default": 30, "minimum": 1, "maximum": 180},
                "min_balance": {"type": "number", "description": "Alert threshold in INR, if the user gave one."},
                "conservative": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "run_what_if",
        "description": "Compare the normal forecast with a scenario: delay or remove a recurring item, "
                       "change its amount, or add a one-off payment/receipt (negative amount = payment).",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "default": 30, "minimum": 1, "maximum": 180},
                "changes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "kind": {"type": "string", "enum": ["delay", "remove", "set_amount", "one_off"]},
                            "name": {"type": "string", "description": "Recurring item name or category, "
                                     "or a label for a one-off."},
                            "days": {"type": "integer", "description": "For delay."},
                            "amount": {"type": "number", "description": "INR. For set_amount or one_off."},
                            "date": {"type": "string", "description": "YYYY-MM-DD, for one_off."},
                        },
                        "required": ["kind"],
                    },
                },
            },
            "required": ["changes"],
        },
    },
]


def _forecast_json(f) -> dict[str, Any]:
    weekly = [{"date": d.isoformat(), "balance": _money(b)}
              for i, (d, b) in enumerate(f.daily) if (i + 1) % 7 == 0 or i == len(f.daily) - 1]
    return {
        "as_of": f.as_of.isoformat(), "until": f.end_date.isoformat(),
        "start_balance": _money(f.start_balance), "end_balance": _money(f.end_balance),
        "lowest_balance": _money(f.lowest_balance), "lowest_on": f.lowest_date.isoformat(),
        "min_balance_alert": _money(f.min_balance_alert),
        "first_date_below_alert": f.first_breach_date.isoformat() if f.first_breach_date else None,
        "recurring_in": _money(f.recurring_in), "recurring_out": _money(f.recurring_out),
        "estimated_irregular_in": _money(f.irregular_in),
        "estimated_irregular_out": _money(f.irregular_out),
        "weekly_balances": weekly,
        "scheduled": [{"date": s.date.isoformat(), "name": s.name, "amount": _money(s.amount),
                       "kind": s.kind} for s in f.scheduled],
        "assumptions": f.assumptions,
        "chart": [{"date": d.isoformat(), "balance": f"{b:.2f}"} for d, b in f.daily],
    }


class ToolRunner:
    def __init__(self, store: TransactionStore) -> None:
        self.store = store
        self._handlers: dict[str, Callable[..., Any]] = {
            "get_data_coverage": self.get_data_coverage,
            "get_cash_position": self.get_cash_position,
            "get_cashflow_summary": self.get_cashflow_summary,
            "list_transactions": self.list_transactions,
            "get_largest_transactions": self.get_largest_transactions,
            "get_recurring_items": self.get_recurring_items,
            "get_forecast": self.get_forecast,
            "run_what_if": self.run_what_if,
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

    def get_recurring_items(self) -> dict[str, Any]:
        txs = self._txs()
        items = find_recurring(txs)
        as_of = txs[-1].date
        from datetime import timedelta
        out = []
        for it in items:
            nxt = it.next_dates(as_of, as_of + timedelta(days=100))
            out.append({"name": it.name, "category": it.category, "direction": it.direction,
                        "cadence": it.cadence, "typical_amount": _money(it.amount),
                        "amount_varies": it.amount_varies, "usual_day": it.day_of_month,
                        "last_seen": it.last_date.isoformat(),
                        "next_due": nxt[0].isoformat() if nxt else None,
                        "times_seen": it.occurrences})
        monthly_out = sum((it.amount for it in items if it.cadence == "monthly" and it.amount < 0),
                          Decimal("0"))
        monthly_in = sum((it.amount for it in items if it.cadence == "monthly" and it.amount > 0),
                         Decimal("0"))
        return {"items": out, "monthly_fixed_out": _money(-monthly_out),
                "monthly_regular_in": _money(monthly_in),
                "note": "Detected automatically from at least 2 similar payments; needs 2+ months of data."}

    def get_forecast(self, days: int = 30, min_balance: float | None = None,
                     conservative: bool = False) -> dict[str, Any]:
        f = forecast(self._txs(), days=int(days),
                     min_balance=Decimal(str(min_balance)) if min_balance is not None else None,
                     conservative=bool(conservative))
        return _forecast_json(f)

    def run_what_if(self, changes: list[dict[str, Any]], days: int = 30) -> dict[str, Any]:
        txs = self._txs()
        parsed = []
        for c in changes or []:
            parsed.append(Change(
                kind=c.get("kind", ""), name=c.get("name", "") or "",
                amount=Decimal(str(c["amount"])) if c.get("amount") is not None else None,
                on=_parse(c.get("date")), days=int(c.get("days") or 0)))
        base = forecast(txs, days=int(days))
        scen = forecast(txs, days=int(days), changes=parsed)
        b, s = _forecast_json(base), _forecast_json(scen)
        for d in (b, s):
            d.pop("chart")
        return {"baseline": {k: b[k] for k in ("end_balance", "lowest_balance", "lowest_on")},
                "scenario": s,
                "difference_in_end_balance": _money(scen.end_balance - base.end_balance),
                "difference_in_lowest_balance": _money(scen.lowest_balance - base.lowest_balance)}
