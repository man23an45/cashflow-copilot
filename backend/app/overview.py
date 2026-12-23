"""The "Today" overview: what needs attention, what happened, and cash position.

Composed only from the tested ledger and cash-engine functions; it adds no new
arithmetic beyond counting, summing already-computed outstanding amounts and
date differences. Stateless: the browser sends the book and statements.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.chat.tools import _forecast_json
from app.engine.forecast import forecast
from app.ledger import book as ledger
from app.models import Transaction

RECENT_ENTRIES = 5
ATTENTION_LIMIT = 5


def _days_since(d: date | None, as_of: date) -> int | None:
    return None if d is None else (as_of - d).days


def _stock_attention(book: ledger.Book, as_of: date) -> list[dict[str, Any]]:
    rows = []
    for r in ledger.low_stock(book):
        item = ledger.find_item(book, r["item"])
        last_in = max((m.date for m in book.movements if m.sku == item.sku and m.type == "received"),
                      default=None)
        rows.append({**r, "days_since_stock_in": _days_since(last_in, as_of)})
    return rows


def _dues(book: ledger.Book, as_of: date) -> dict[str, Any]:
    summary = ledger.balances_summary(book, as_of)
    overdue_in = [r for r in summary["unpaid_sales_invoices"] if r["days_overdue"] > 0]
    overdue_out = [r for r in summary["unpaid_purchase_bills"] if r["days_overdue"] > 0]
    total = lambda rows: ledger._money(sum((Decimal(r["outstanding"]["value"]) for r in rows), Decimal("0")))
    return {
        "to_collect": summary["customers_owe_you"],
        "to_collect_overdue": total(overdue_in),
        "to_collect_overdue_count": len(overdue_in),
        "to_pay": summary["you_owe_suppliers"],
        "to_pay_overdue": total(overdue_out),
        "to_pay_overdue_count": len(overdue_out),
        "largest_customer_dues": summary["by_customer"][:3],
    }


def _follow_ups(book: ledger.Book, as_of: date) -> list[dict[str, Any]]:
    by_party: dict[str, dict[str, Any]] = {}
    for r in ledger.follow_ups(book, as_of):
        p = by_party.setdefault(r["party"], {"party": r["party"], "invoices": [], "days_overdue": 0,
                                             "outstanding": Decimal("0")})
        p["invoices"].append(r["invoice"])
        p["days_overdue"] = max(p["days_overdue"], r["days_overdue"])
        p["outstanding"] += Decimal(r["outstanding"]["value"])
    rows = sorted(by_party.values(), key=lambda p: (-p["days_overdue"], -p["outstanding"]))
    return [{**p, "outstanding": ledger._money(p["outstanding"])} for p in rows]


def _cash(txs: list[Transaction], min_balance: Decimal | None) -> dict[str, Any] | None:
    if not txs:
        return None
    f = forecast(txs, days=30, min_balance=min_balance)
    data = _forecast_json(f)
    return {
        "balance": data["start_balance"],
        "balance_on": data["as_of"],
        "forecast_days": 30,
        "end_balance": data["end_balance"],
        "lowest_balance": data["lowest_balance"],
        "lowest_on": data["lowest_on"],
        "goes_negative": f.lowest_balance < 0,
        "min_balance_alert": data["min_balance_alert"] if min_balance is not None else None,
        "first_breach_on": data["first_date_below_alert"],
        "chart": data["chart"],
        "assumptions": data.get("assumptions", []),
    }


def _entries(book: ledger.Book) -> list[dict[str, Any]]:
    """Newest first; a cancelled entry says which correction cancelled it."""
    marks = ledger.reversed_by(book)
    return [{**e.model_dump(mode="json", exclude={"fingerprint", "pending_id"}), "reversed_by": marks.get(e.id)}
            for e in reversed(book.log)]


def build_overview(book: ledger.Book | None, txs: list[Transaction], as_of: date | None = None,
                   min_balance: Decimal | None = None) -> dict[str, Any]:
    as_of = as_of or date.today()
    book = ledger.effective(book) if book is not None else None     # corrections applied
    out: dict[str, Any] = {"as_of": as_of.isoformat(), "business": None, "attention": None,
                           "recent_entries": [], "cash": _cash(txs, min_balance),
                           "has_book": book is not None, "has_statements": bool(txs)}
    if book is None:
        return out
    stock = _stock_attention(book, as_of)
    follow = _follow_ups(book, as_of)
    out["business"] = book.business
    out["attention"] = {
        "low_stock": stock[:ATTENTION_LIMIT], "low_stock_count": len(stock),
        "dues": _dues(book, as_of),
        "follow_ups": follow[:ATTENTION_LIMIT], "follow_up_count": len(follow),
    }
    day = ledger.sales_and_expenses(book, "today", today=as_of)
    out["today"] = {"sales_total": day["sales_total"], "sales_paid_now": day["sales_paid_now"],
                    "sales_on_credit": day["sales_on_credit"], "expenses_total": day["expenses_total"],
                    "counts": day["counts"]}
    out["recent_entries"] = _entries(book)[:RECENT_ENTRIES]
    out["counts"] = {"items": len(book.items), "parties": len(book.parties),
                     "invoices": len(book.invoices), "entries": len(book.log)}
    return out


# ---- Records views: the evidence behind any answer --------------------------------

def build_records(book: ledger.Book | None, store, as_of: date | None = None,
                  min_balance: Decimal | None = None) -> dict[str, Any]:
    """Stock, parties and dues, entries log, and statements/cash, from tested functions only."""
    from app.chat.tools import ToolRunner  # local import: tools imports the store

    as_of = as_of or date.today()
    book = ledger.effective(book) if book is not None else None     # corrections applied
    out: dict[str, Any] = {"as_of": as_of.isoformat(), "stock": [], "parties": [], "entries": [],
                           "dues": None, "cash": None}
    if book is not None:
        out["stock"] = [ledger.stock_report(book, i) for i in book.items]
        parties = []
        for p in book.parties:
            bal = ledger.party_balance(book, p, as_of)
            total = bal.get("owes_you") or bal.get("you_owe")
            parties.append({"party": p.name, "kind": p.kind, "phone": p.phone,
                            "balance": total, "open_invoices": bal["open_invoices"],
                            "days_overdue": max((r["days_overdue"] for r in bal["open_invoices"]), default=0)})
        out["parties"] = sorted(parties, key=lambda r: (r["kind"], -Decimal(r["balance"]["value"]), r["party"]))
        out["dues"] = _dues(book, as_of)
        out["entries"] = _entries(book)
    if store.transactions:
        run = ToolRunner(store)
        out["cash"] = {
            "position": run.get_cash_position(),
            "summary": run.get_cashflow_summary(),
            "recurring": run.get_recurring_items(),
            "forecast": run.get_forecast(days=30, min_balance=float(min_balance) if min_balance is not None else None),
            "largest_out": run.get_largest_transactions("outflow", n=5),
            "largest_in": run.get_largest_transactions("inflow", n=5),
        }
    return out
