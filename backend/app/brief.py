"""Morning summary: what needs the owner today, as one message they can read or share to themselves.

Every figure comes from the same tested functions as Today (app/overview.py and app/ledger/book.py).
This module only chooses which ones to show and words them, in English or respectful Hinglish (aap).
It never sends anything: the owner reads it in the app or shares it from their own phone.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.clock import today as _today
from app.ledger import book as ledger
from app.models import Transaction
from app.overview import _cash, _follow_ups, _stock_attention

SHOW = 3               # items per part; the rest are counted
STALE_DAYS = 7         # a bank balance older than this is flagged


def _d(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d %b}"


def _w(lang: str, en: str, hi: str) -> str:
    return hi if lang == "hinglish" else en


def morning_brief(book: ledger.Book | None, txs: list[Transaction], as_of: date | None = None,
                  lang: str = "en", min_balance: Decimal | None = None) -> dict[str, Any]:
    as_of = as_of or _today()
    parts: list[dict[str, Any]] = []
    name = book.business if book else None

    if book is not None:
        book = ledger.effective(book)
        # 1. money to collect: the most overdue and largest first (same order as Today)
        follow = _follow_ups(book, as_of)
        if follow:
            total = sum((Decimal(f["outstanding"]["value"]) for f in follow), Decimal("0"))
            lines = []
            for f in follow[:SHOW]:
                late = f["days_overdue"]
                lines.append(f"{f['party']}: {f['outstanding']['display']} · " + (
                    _w(lang, f"{late} days late", f"{late} din der") if late else _w(lang, "due soon", "jaldi dena hai")))
            if len(follow) > SHOW:
                lines.append(_w(lang, f"…and {len(follow) - SHOW} more", f"…aur {len(follow) - SHOW}"))
            parts.append({"key": "collect", "title": _w(lang, f"Collect today: {ledger.inr(total)}",
                                                         f"Aaj lene hain: {ledger.inr(total)}"), "lines": lines})

        # 2. supplier bills overdue or due within a week
        bills = [r for r in ledger.open_invoices(book, "purchase", as_of=as_of)
                 if date.fromisoformat(r["due"]) <= as_of + timedelta(days=7)]
        if bills:
            total = sum((Decimal(r["outstanding"]["value"]) for r in bills), Decimal("0"))
            lines = []
            for r in bills[:SHOW]:
                late = r["days_overdue"]
                when = (_w(lang, f"{late} days late", f"{late} din der") if late
                        else _w(lang, f"due {_d(r['due'])}", f"{_d(r['due'])} tak"))
                lines.append(f"{r['party']}: {r['outstanding']['display']} · {when}")
            if len(bills) > SHOW:
                lines.append(_w(lang, f"…and {len(bills) - SHOW} more", f"…aur {len(bills) - SHOW}"))
            parts.append({"key": "pay", "title": _w(lang, f"To pay this week: {ledger.inr(total)}",
                                                     f"Is hafte dene hain: {ledger.inr(total)}"), "lines": lines})

        # 3. stock to reorder
        low = _stock_attention(book, as_of)
        if low:
            lines = []
            for s in low[:SHOW]:
                frm = (_w(lang, f" · usually from {s['usual_supplier']}", f" · aam taur par {s['usual_supplier']} se")
                       if s.get("usual_supplier") else "")
                lines.append(f"{s['item']}: {s['quantity']} {s['unit']} "
                             + _w(lang, f"(reorder at {s['reorder_level']})", f"(reorder {s['reorder_level']} par)") + frm)
            if len(low) > SHOW:
                lines.append(_w(lang, f"…and {len(low) - SHOW} more", f"…aur {len(low) - SHOW}"))
            parts.append({"key": "stock", "title": _w(lang, f"Running low: {len(low)} items",
                                                       f"Mangwana hai: {len(low)} items"), "lines": lines})

        # 4. yesterday at the counter (only when something was recorded)
        y = ledger.sales_and_expenses(book, "yesterday", today=as_of)
        if any(y["counts"].values()):
            parts.append({"key": "yesterday", "title": _w(lang, "Yesterday", "Kal"), "lines": [
                _w(lang, f"Sales {y['sales_total']['display']} · expenses {y['expenses_total']['display']}",
                   f"Bikri {y['sales_total']['display']} · kharcha {y['expenses_total']['display']}")]
                + ([_w(lang, f"Returned by customers {y['returned_total']['display']}",
                       f"Grahakon ne wapas kiya {y['returned_total']['display']}")] if y["counts"]["returns"] else [])})

    # 5. cash, with how old the bank figure is
    cash = _cash(txs, min_balance)
    if cash:
        on = date.fromisoformat(cash["balance_on"])
        lines = [_w(lang, f"Bank balance {cash['balance']['display']} on {on:%d %b}",
                    f"{on:%d %b} ko bank balance {cash['balance']['display']}"),
                 _w(lang, f"Lowest in the next {cash['forecast_days']} days: about {cash['lowest_balance']['display']}"
                          f" around {_d(cash['lowest_on'])}",
                    f"Agle {cash['forecast_days']} din mein sabse kam: lagbhag {cash['lowest_balance']['display']},"
                    f" {_d(cash['lowest_on'])} ke aas-paas")]
        if cash["goes_negative"]:
            lines.append(_w(lang, "⚠ The forecast goes below zero. Check before big payments.",
                            "⚠ Andaaze mein balance zero se neeche ja raha hai. Bade bhugtaan se pehle dekh lijiye."))
        if cash.get("first_breach_on"):
            lines.append(_w(lang, f"⚠ Below your alert level from about {_d(cash['first_breach_on'])}",
                            f"⚠ Lagbhag {_d(cash['first_breach_on'])} se aapke alert level se neeche"))
        age = (as_of - on).days
        stale = age > STALE_DAYS
        if stale:
            lines.append(_w(lang, f"This is from a statement {age} days old. Add a newer one for a fresh forecast.",
                            f"Ye {age} din purane statement se hai. Naya andaaza chahiye to naya statement jodiye."))
        parts.append({"key": "cash", "title": _w(lang, "Cash", "Cash"), "lines": lines, "stale": stale})

    head = (_w(lang, f"Good morning! {name}, {as_of:%a %d %b}", f"Namaste! {name} ka aaj ka hisaab, {as_of:%a %d %b}")
            if name else _w(lang, f"Good morning! {as_of:%a %d %b}", f"Namaste! Aaj ka hisaab, {as_of:%a %d %b}"))
    if not parts:
        parts.append({"key": "calm", "title": _w(lang, "Nothing needs you this morning.",
                                                 "Aaj subah koi zaroori kaam nahi hai."), "lines": []})
    text = "\n\n".join([head] + ["*" + p["title"] + "*" + "".join("\n- " + ln for ln in p["lines"]) for p in parts])
    text += "\n\n" + _w(lang, "From Cashflow Copilot (figures from your own book)",
                        "Cashflow Copilot se (aapke apne khaate ke figures)")
    return {"as_of": as_of.isoformat(), "heading": head, "parts": parts, "text": text}
