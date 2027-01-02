"""Tools Claude can call. Every number in an answer comes from here.

Each tool returns plain JSON-able data. Money is returned twice: as an exact
string ("-45000.00") and formatted for display ("-₹45,000.00").
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Callable

from app.engine.forecast import closing_balance, Change, find_recurring, forecast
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


NO_BALANCE = ("Your statement doesn't show a balance (UPI app lists don't), so I can't tell your bank balance or "
              "forecast it. Add a bank statement to see that.")

LEDGER_TOOLS: list[dict[str, Any]] = [
    {"name": "get_stock",
     "description": "Current stock of one item (exact quantity, unit, reorder level, last movement), "
                    "or of every item if no item is given.",
     "input_schema": {"type": "object", "properties": {"item": {"type": "string"}}}},
    {"name": "get_low_stock",
     "description": "Items below their reorder level, with how short they are and the usual supplier.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_stock_value",
     "description": "What the stock is worth at cost, counting only items whose cost price is saved, and how many have none.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_item_details",
     "description": "One item's cost price, selling price, the difference, its supplier and where it is kept. A field is null when the owner never gave it.",
     "input_schema": {"type": "object", "properties": {"item": {"type": "string"}}, "required": ["item"]}},
    {"name": "get_advances",
     "description": "Money held before there is a bill for it: advances from customers, advances given to suppliers, and the owner's own money put into the shop.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_largest_expenses",
     "description": "The biggest shop expenses saved in the book, largest first, optionally between two dates (YYYY-MM-DD).",
     "input_schema": {"type": "object", "properties": {"start_date": {"type": "string"}, "end_date": {"type": "string"}, "n": {"type": "integer"}}}},
    {"name": "get_balances",
     "description": "Who owes what. With a party name: that customer's or supplier's open invoices "
                    "and total. Without: all unpaid sales invoices and purchase bills.",
     "input_schema": {"type": "object", "properties": {"party": {"type": "string"}}}},
    {"name": "list_stock_movements",
     "description": "Goods received and sold, newest first, optionally for one item or party.",
     "input_schema": {"type": "object", "properties": {
         "item": {"type": "string"}, "party": {"type": "string"},
         "limit": {"type": "integer", "default": 10, "maximum": 50}}}},
    {"name": "get_follow_ups",
     "description": "Collections help: customers to follow up with today (overdue or due within "
                    "2 days), most overdue first.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "draft_reminder",
     "description": "A polite payment reminder for a customer, for the owner to copy and send "
                    "themselves. Never sends anything.",
     "input_schema": {"type": "object", "properties": {"party": {"type": "string"}},
                      "required": ["party"]}},
    {"name": "get_sales_and_expenses",
     "description": "Sales (paid at the counter plus on credit) and expenses recorded in the book for a "
                    "period, with totals by payment method and by expense category. Only entries saved "
                    "in the book; bank-statement spending is separate.",
     "input_schema": {"type": "object", "properties": {
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_best_sellers",
     "description": "The items sold most, by quantity, in a period. Entries in the book only.",
     "input_schema": {"type": "object", "properties": {
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_sold",
     "description": "How much of one item was sold, or what one customer bought, in a period. Entries in the book only.",
     "input_schema": {"type": "object", "properties": {
         "item": {"type": "string"}, "party": {"type": "string", "description": "customer name"},
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_supplier_payments",
     "description": "Money paid to suppliers in a period, by supplier. Entries in the book only.",
     "input_schema": {"type": "object", "properties": {
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_money_received",
     "description": "Payments customers made towards their dues in a period, for everyone or one customer. Entries in the book only, not the bank statement.",
     "input_schema": {"type": "object", "properties": {"party": {"type": "string"},
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_goods_received",
     "description": "Goods bought or received from suppliers in a period, by item; optionally one item or one supplier. Entries in the book only.",
     "input_schema": {"type": "object", "properties": {"item": {"type": "string"}, "party": {"type": "string"},
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_goods_by_person",
     "description": "Which goods each customer bought (kind sold) or each supplier delivered (kind received) in a period, with quantities and the last date. Optionally one item or one person.",
     "input_schema": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["sold", "received"]}, "item": {"type": "string"}, "party": {"type": "string"},
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week",
                                               "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string", "description": "YYYY-MM-DD, with end_date, instead of period"},
         "end_date": {"type": "string"}}}},
    {"name": "get_people",
     "description": "The names of the shop's customers or suppliers.",
     "input_schema": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["customer", "supplier"]}}}},
    {"name": "get_returns_and_losses",
     "description": "Goods returned by customers, sent back to suppliers, damaged or lost, or taken for home, in a period. Entries in the book only.",
     "input_schema": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["sales_return", "purchase_return", "stock_loss", "own_use"]},
         "item": {"type": "string"}, "party": {"type": "string"},
         "period": {"type": "string", "enum": ["today", "yesterday", "this_week", "last_week", "this_month", "last_month", "this_year", "last_year"]},
         "start_date": {"type": "string"}, "end_date": {"type": "string"}}, "required": ["kind"]}},
    {"name": "get_stock_on",
     "description": "How much of one item was in stock at the end of a past day.",
     "input_schema": {"type": "object", "properties": {"item": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"}},
                      "required": ["item", "date"]}},
    {"name": "get_invoice",
     "description": "One sales invoice or purchase bill by its number: who, when, how much, and what is still unpaid.",
     "input_schema": {"type": "object", "properties": {"invoice": {"type": "string"}}, "required": ["invoice"]}},
    {"name": "get_activity_log",
     "description": "Entries saved through the chat (newest first).",
     "input_schema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}}},
    {"name": "prepare_entry",
     "description": "Check a new record and show the user a summary to confirm. It does NOT save: "
                    "the user must press Confirm. action: receive_goods (stock in from a supplier), "
                    "sell_goods (stock out to a customer on credit, raises an invoice when a rate is given), "
                    "payment_in (money from a customer), payment_out (money to a supplier), cash_sale (a sale "
                    "paid on the spot by cash/UPI/card, with or without an item; give amount or rate), "
                    "expense (shop running costs such as rent, electricity, wages, transport, tea; give "
                    "amount and category), add_party (a new customer or supplier: party, kind, phone), "
                    "opening_due (money owed from before they started using the app: party, amount, direction "
                    "owes_you or you_owe; adds the party if new), correction (cancel a saved entry: entry, e.g. "
                    "E0003; nothing is deleted), add_item (a new item: item name, unit, quantity in hand now, "
                    "reorder level), sales_return (a customer brought goods back: item, quantity, rate or total; method "
                    "only if money was given back, otherwise it comes off their dues; damaged if it can't be sold again), "
                    "purchase_return (goods sent back to a supplier, same fields), stock_loss (damaged, expired or lost "
                    "goods: item, quantity, reason), own_use (goods or money the owner took for home: item and quantity, "
                    "or amount and method). Leave item empty if the user didn't name it. Never call it for "
                    "questions or plans (\"can I afford\", \"what if\", \"should I\").",
     "input_schema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["receive_goods", "sell_goods", "payment_in", "payment_out",
                                                    "cash_sale", "expense", "add_party", "opening_due",
                                                    "correction", "add_item", "sales_return", "purchase_return",
                                                    "stock_loss", "own_use"]},
         "damaged": {"type": "boolean", "description": "For sales_return: the goods came back damaged."},
         "no_money": {"type": "boolean", "description": "For returns: the user said no money changed."},
         "item": {"type": "string"}, "quantity": {"type": "number"},
         "unit": {"type": "string", "description": "Unit the user said, e.g. cartons, bags, kg."},
         "party": {"type": "string", "description": "Supplier or customer name."},
         "amount": {"type": "number", "description": "Rupees: payments, expenses, or a cash sale's total."},
         "method": {"type": "string", "enum": ["cash", "upi", "card", "bank"],
                    "description": "How it was paid. For payments, only if the user said so."},
         "category": {"type": "string", "description": "Expense category in the user's words, e.g. "
                                                       "electricity, rent, staff salary, transport, tea."},
         "kind": {"type": "string", "enum": ["customer", "supplier"], "description": "For add_party."},
         "phone": {"type": "string", "description": "10-digit mobile number, for add_party / opening_due."},
         "direction": {"type": "string", "enum": ["owes_you", "you_owe"], "description": "For opening_due."},
         "entry": {"type": "string", "description": "Entry number to cancel, for correction (e.g. E0003)."},
         "reason": {"type": "string", "description": "Why it is being cancelled, for correction."},
         "reorder": {"type": "number", "description": "For add_item: reorder when stock falls below this."},
         "unit_note": {"type": "string", "description": "For add_item, e.g. '50 kg each'."},
         "rate": {"type": "number", "description": "Price per unit, only if the user gave one."},
         "total": {"type": "number", "description": "Goods sold or received: total price for the lot, if the user gave that and not a rate."},
         "invoice": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD; default today."}},
         "required": ["action"]}},
]


class ToolRunner:
    def __init__(self, store: TransactionStore) -> None:
        self.store = store
        self.pending = None          # set by prepare_entry; the API shows it for confirmation
        self.one_slip = self.left_out = False
        self._handlers: dict[str, Callable[..., Any]] = {
            "get_data_coverage": self.get_data_coverage,
            "get_cash_position": self.get_cash_position,
            "get_cashflow_summary": self.get_cashflow_summary,
            "list_transactions": self.list_transactions,
            "get_largest_transactions": self.get_largest_transactions,
            "get_recurring_items": self.get_recurring_items,
            "get_forecast": self.get_forecast,
            "run_what_if": self.run_what_if,
            "get_stock": self.get_stock,
            "get_low_stock": self.get_low_stock,
            "get_stock_value": self.get_stock_value,
            "get_item_details": self.get_item_details,
            "get_largest_expenses": self.get_largest_expenses,
            "get_advances": self.get_advances,
            "get_balances": self.get_balances,
            "list_stock_movements": self.list_stock_movements,
            "get_follow_ups": self.get_follow_ups,
            "draft_reminder": self.draft_reminder,
            "get_activity_log": self.get_activity_log,
            "get_sales_and_expenses": self.get_sales_and_expenses,
            "get_sold": self.get_sold,
            "get_best_sellers": self.get_best_sellers,
            "get_supplier_payments": self.get_supplier_payments,
            "get_money_received": self.get_money_received,
            "get_goods_received": self.get_goods_received,
            "get_goods_by_person": self.get_goods_by_person,
            "get_people": self.get_people,
            "get_returns_and_losses": self.get_returns_and_losses,
            "get_stock_on": self.get_stock_on,
            "get_invoice": self.get_invoice,
            "prepare_entry": self.prepare_entry,
        }

    @property
    def schemas(self) -> list[dict[str, Any]]:
        """Tools to offer the model: ledger tools only when business records are loaded."""
        return TOOL_SCHEMAS + (LEDGER_TOOLS if self.store.book is not None else [])

    def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handler = self._handlers.get(name)
        if handler is None:
            return {"error": f"Unknown tool {name}"}
        try:
            return handler(**(args or {}))
        except ValueError as exc:                # bad dates or figures: the words are for the owner
            return {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001  a lookup asked for in a way it can't be answered
            print(f"tool {name} failed: {type(exc).__name__}")
            return {"error": "That couldn't be looked up. Please check the names, dates and figures."}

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
        with_bal = [t for t in self._txs() if t.balance is not None]
        if not with_bal:
            return {"error": NO_BALANCE}
        out = {"balance": _money(closing_balance(with_bal)), "as_of": with_bal[-1].date.isoformat()}
        n = len({t.account for t in with_bal})
        return {**out, "accounts": n} if n > 1 else out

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
        if closing_balance(self._txs()) is None:
            return {"error": NO_BALANCE}
        f = forecast(self._txs(), days=int(days),
                     min_balance=Decimal(str(min_balance)) if min_balance is not None else None,
                     conservative=bool(conservative))
        return _forecast_json(f)

    def run_what_if(self, changes: list[dict[str, Any]], days: int = 30) -> dict[str, Any]:
        txs = self._txs()
        if closing_balance(txs) is None:
            return {"error": NO_BALANCE}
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

    # ---- business records (stock & payments) -------------------------------------
    def _book(self):
        if self.store.book is None:
            raise ValueError("No business records are loaded.")
        from app.ledger import book as L
        return L.effective(self.store.book)          # figures always reflect corrections

    def get_stock(self, item: str = "") -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        if item:
            return L.stock_report(b, L.find_item(b, item))
        return {"items": [L.stock_report(b, i) for i in b.items]}

    def get_low_stock(self) -> dict[str, Any]:
        from app.ledger import book as L
        rows = L.low_stock(self._book())
        return {"low_stock": rows, "count": len(rows)}

    def get_stock_value(self) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        have = [(i, L.stock_of(b, i.sku)) for i in b.items]
        priced = [(i, q) for i, q in have if i.cost]
        return {"value": _money(sum((i.cost * q for i, q in priced), Decimal("0"))), "items_with_cost": len(priced),
                "items_without_cost": sum(1 for i, q in have if not i.cost and q > 0)}

    def get_item_details(self, item: str) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        i = L.find_item(b, item)
        return {"item": i.name, "unit": i.unit, "cost": _money(i.cost), "price": _money(i.price),
                "difference": _money(i.price - i.cost) if i.cost and i.price else None,
                "supplier": L.usual_supplier(b, i.sku), "place": i.place}

    def get_advances(self) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        held = [(p, L.advance_held(b, p)) for p in b.parties]
        return {"advances": [{"party": p.name, "kind": p.kind, "amount": _money(a)} for p, a in held if a > 0],
                "owner_put_in": _money(sum((a.amount for a in b.adjustments if a.kind == "owner_in"), Decimal("0")))}

    def get_largest_expenses(self, start_date: str | None = None, end_date: str | None = None, n: int = 5) -> dict[str, Any]:
        s, e = _parse(start_date), _parse(end_date)
        rows = sorted((x for x in self._book().expenses if (s is None or x.date >= s) and (e is None or x.date <= e)), key=lambda x: -x.amount)
        return {"expenses": [{"date": x.date.isoformat(), "category": x.category, "amount": _money(x.amount)} for x in rows[: max(1, min(int(n), 20))]]}

    def get_balances(self, party: str = "") -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        if party:
            return L.party_balance(b, L.find_party(b, party))
        return L.balances_summary(b)

    def list_stock_movements(self, item: str = "", party: str = "", limit: int = 10) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        sku = L.find_item(b, item).sku if item else None
        who = L.find_party(b, party).name if party else None
        names = {i.sku: i for i in b.items}
        ms = [m for m in L.stock_changes(b)
              if (sku is None or m.sku == sku) and (who is None or m.party == who)]
        ms.sort(key=lambda m: (m.date, m.id), reverse=True)
        return {"movements": [{"date": m.date.isoformat(), "type": m.type, "item": names[m.sku].name,
                               "quantity": L._num(m.qty), "unit": names[m.sku].unit, "party": m.party}
                              for m in ms[: max(1, min(int(limit), 50))]]}

    def get_follow_ups(self) -> dict[str, Any]:
        from app.ledger import book as L
        rows = L.follow_ups(self._book())
        total = sum((Decimal(r["outstanding"]["value"]) for r in rows), Decimal("0"))
        return {"follow_ups": rows, "total_to_collect": _money(total)}

    def draft_reminder(self, party: str) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        return L.reminder_draft(b, L.find_party(b, party, "customer"))

    def get_activity_log(self, limit: int = 10) -> dict[str, Any]:
        b = self._book()
        return {"entries": [e.model_dump() for e in reversed(b.log[-max(1, min(int(limit), 50)):])]}

    @staticmethod
    def _days(period: str | None, start_date: str | None, end_date: str | None) -> dict[str, Any]:
        from datetime import date as d
        if start_date or end_date:
            return {"period": None, "start": d.fromisoformat(start_date or end_date or ""), "end": d.fromisoformat(end_date or start_date or "")}
        return {"period": period}

    def get_sold(self, item: str = "", party: str = "", period: str = "this_month", start_date: str | None = None,
                 end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        book = self._book()
        who = L.find_party(book, party, "customer").name if party else ""
        if not item and not who:
            raise ValueError("Which item or customer?")
        return L.sold_in(book, L.find_item(book, item).sku if item else "", who, **self._days(period, start_date, end_date))

    def get_best_sellers(self, period: str = "this_month", start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        return L.best_sellers(self._book(), **self._days(period, start_date, end_date))

    def get_supplier_payments(self, period: str = "this_month", start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        return L.paid_to_suppliers(self._book(), **self._days(period, start_date, end_date))

    def get_money_received(self, party: str = "", period: str = "this_month", start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        return L.money_received(b, L.find_party(b, party, "customer").name if party else "", **self._days(period, start_date, end_date))

    def get_goods_received(self, item: str = "", party: str = "", period: str = "this_month", start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        return L.goods_received(b, L.find_item(b, item).sku if item else "", L.find_party(b, party, "supplier").name if party else "",
                                **self._days(period, start_date, end_date))

    def get_goods_by_person(self, kind: str = "sold", item: str = "", party: str = "", period: str = "this_month", start_date: str | None = None,
                            end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        if kind not in ("sold", "received"):
            raise ValueError("kind is sold or received")
        b = self._book()
        return L.goods_moved(b, kind, L.find_item(b, item).sku if item else "", L.find_party(b, party, "customer" if kind == "sold" else "supplier").name if party else "",
                             **self._days(period, start_date, end_date))

    def get_people(self, kind: str = "customer") -> dict[str, Any]:
        b = self._book()
        return {"kind": kind, "people": [p.name for p in b.parties if p.kind == kind]}

    def get_returns_and_losses(self, kind: str, item: str = "", party: str = "", period: str = "this_month", start_date: str | None = None,
                               end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        if kind not in L.ADJUSTED:
            raise ValueError("kind is one of: " + ", ".join(L.ADJUSTED))
        b = self._book()
        return L.adjustments_in(b, kind, L.find_item(b, item).sku if item else "", L.find_party(b, party).name if party else "",
                                **self._days(period, start_date, end_date))

    def get_stock_on(self, item: str, date: str) -> dict[str, Any]:
        from datetime import date as d
        from app.ledger import book as L
        b = self._book()
        it, on = L.find_item(b, item), d.fromisoformat(date)
        first = min((m.date for m in b.movements if m.sku == it.sku), default=None)
        if first is None or on < first:
            return {"error": f"Your book has nothing for {it.name} before {first:%d %b %Y}." if first else f"Your book has no stock entries for {it.name}."}
        q = L.stock_of(b, it.sku, on)
        if q < 0:                                           # sales were entered for days before the stock was counted
            return {"error": f"I can't tell for {it.name}: its stock was first counted after {on:%d %b %Y}."}
        return {"item": it.name, "unit": it.unit, "quantity": L._num(q), "as_of": on.isoformat()}

    def get_invoice(self, invoice: str) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        inv = next((i for i in b.invoices if i.id.upper() == invoice.upper()), None)
        if inv is None:
            return {"error": f"I couldn't find {invoice} in your book. Ask **Who owes me money?** to see the unpaid ones."}
        return {"invoice": inv.id, "kind": inv.kind, "party": inv.party, "date": inv.date.isoformat(), "due": inv.due.isoformat(),
                "amount": _money(inv.amount), "outstanding": _money(L.outstanding(b, inv))}

    def get_sales_and_expenses(self, period: str = "today", start_date: str | None = None, end_date: str | None = None) -> dict[str, Any]:
        from app.ledger import book as L
        out = L.sales_and_expenses(self._book(), **self._days(period, start_date, end_date))
        if not out["counts"]["returns"]:                 # nothing came back: no zero lines to explain
            del out["returned_total"], out["sales_after_returns"], out["counts"]["returns"]
        if not out["counts"]["taken_home"]:
            del out["taken_home"], out["counts"]["taken_home"]
        return out

    def prepare_entry(self, action: str, item: str = "", quantity: float | None = None,
                      unit: str | None = None, party: str = "", amount: float | None = None,
                      rate: float | None = None, invoice: str | None = None,
                      date: str | None = None, method: str | None = None,
                      category: str = "", kind: str = "", phone: str = "", direction: str = "owes_you",
                      entry: str = "", reason: str = "", reorder: float | None = None,
                      unit_note: str = "", total: float | None = None, damaged: bool = False,
                      no_money: bool = False, advance: bool = False) -> dict[str, Any]:
        from app.ledger import book as L
        b = self._book()
        if action in ("receive_goods", "sell_goods"):
            if quantity is None:
                raise ValueError("How many? Please give the quantity.")
            fn = L.prepare_receive if action == "receive_goods" else L.prepare_sale
            p = fn(b, item or "", quantity, party, unit, rate, date, total)
        elif action in ("payment_in", "payment_out"):
            if amount is None:
                raise ValueError("How much was paid? Please give the amount in rupees.")
            if not party:
                raise ValueError("Who was the payment " + ("from?" if action == "payment_in" else "to?"))
            p = L.prepare_payment(b, party, amount, "in" if action == "payment_in" else "out", invoice, date, method, bool(advance))
        elif action == "cash_sale":
            p = L.prepare_cash_sale(b, amount, item or "", quantity, unit, rate, method or "cash", party, date)
        elif action == "add_item":
            p = L.prepare_add_item(b, item, unit or "", quantity or 0, reorder or 0, unit_note, date)
        elif action == "add_party":
            p = L.prepare_add_party(b, party, kind, phone)
        elif action == "opening_due":
            if amount is None:
                raise ValueError("How much do they owe? Please give the amount in rupees.")
            p = L.prepare_opening_due(b, party, amount, direction, phone, date)
        elif action == "correction":
            if not entry:
                last = L.last_correctable(self.store.book)
                if last is None:
                    raise ValueError("There's no entry to cancel yet.")
                entry = last.id
            p = L.prepare_correction(self.store.book, entry, reason)
        elif action in ("sales_return", "purchase_return"):
            p = L.prepare_return(b, action, party, item or "", quantity, unit, rate, total if total is not None else amount,
                                 method, bool(damaged), bool(no_money), date)
        elif action == "stock_loss":
            p = L.prepare_loss(b, item or "", quantity, unit, reason, date)
        elif action == "own_use":
            p = L.prepare_own_use(b, item or "", quantity, unit, amount, method or "cash", date)
        elif action == "owner_in":
            p = L.prepare_owner_in(b, amount, method or "cash", date)
        elif action == "expense":
            if amount is None:
                raise ValueError("How much was the expense? Please give the amount in rupees.")
            p = L.prepare_expense(b, amount, category, method or "cash", "", date)
        else:
            raise ValueError(f"Unknown action {action}.")
        if self.one_slip and self.pending is not None and self.pending.fingerprint != p.fingerprint:
            self.left_out = True                 # an AI that prepares two: the first stays, and the owner is told
            return {"error": "Only one entry at a time. Show the first one and ask the user to tell you the other after confirming it."}
        self.pending = p
        return {"status": "waiting_for_confirmation", "summary": p.lines,
                "instruction": "Not saved yet. Show this summary and ask the user to press Confirm."}
