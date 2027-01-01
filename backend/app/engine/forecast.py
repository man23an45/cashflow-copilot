"""Phase 2 cashflow engine: recurring items, forecasts and what-if scenarios.

Everything here is deterministic and uses Decimal, so the chatbot can quote
results exactly. The forecast has two parts:

1. Recurring items (rent, salaries, EMIs, retainers...) detected from history
   and scheduled forward on their usual dates.
2. Everything else ("irregular" money in and out), averaged per day over the
   history and spread evenly. In conservative mode irregular income is left
   out, so the forecast shows the cash position if no new clients pay.
"""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from app.engine.summary import inr
from app.models import Transaction

CADENCES = {  # name: (min_gap_days, max_gap_days)
    "weekly": (5, 9),
    "monthly": (25, 35),
    "quarterly": (80, 100),
}

_STOPWORDS = {
    "NEFT", "RTGS", "IMPS", "UPI", "ACH", "NACH", "POS", "BBPS", "CR", "DR", "D", "C", "P2A",
    "PAYMENT", "BILL", "TO", "FROM", "BY", "INV", "ORDER", "REF", "TXN", "THE", "AND", "FOR",
    "PVT", "LTD", "LIMITED", "INDIA", "PRIVATE", "OFFICE", "SPACE", "XXXX",
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
}


# Categories where the narration makes a poor name; use a plain label instead.
FRIENDLY_NAMES = {
    "Interest income": "Bank interest",
    "Taxes & GST": "GST payment",
    "Cash withdrawal": "ATM cash withdrawal",
    "Bank charges": "Bank charges",
}


_SHORT = {"EMI", "FMCG", "UPI", "ATM", "GST", "LIC", "LLP", "SBI", "HDFC", "ICICI", "PNB", "IDFC", "BSNL", "LPG", "BPCL", "HPCL", "IOCL", "SIP",
          "FD", "RD", "PF", "EPF", "CC", "OD", "POS", "TDS", "CA", "PG", "DTH", "TV", "AC"}


def payee_name(key: str) -> str:
    """'CITY FMCG DISTRIBUTORS' -> 'City FMCG Distributors': short forms stay in capitals."""
    return " ".join(w if w in _SHORT or (len(w) <= 4 and not re.search(r"[AEIOUY]", w)) else w.capitalize() for w in key.upper().split())


def counterparty_key(description: str) -> str:
    """A rough 'who' for a transaction, stable across months.

    'IMPS-P2A-SALARY NOV-RAHUL SHARMA' -> 'SALARY RAHUL SHARMA'
    'RENT SEP 2026 OFFICE SPACE KORAMANGALA' -> 'RENT KORAMANGALA'
    """
    tokens = re.split(r"[^A-Z0-9]+", description.upper())
    words = [w for w in tokens
             if w and not re.search(r"\d", w)       # refs, dates, IFSC codes
             and "XX" not in w                      # masked card/account numbers
             and w not in _STOPWORDS and len(w) > 1]
    return " ".join(words[:3]) or description.upper()[:20]


def _q(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _add_months(d: date, months: int, day: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(day, calendar.monthrange(y, m)[1]))


@dataclass
class RecurringItem:
    name: str
    category: str
    direction: str            # inflow | outflow
    cadence: str              # weekly | monthly | quarterly
    amount: Decimal           # typical signed amount (median)
    day_of_month: int | None  # usual day for monthly/quarterly
    last_date: date
    occurrences: int
    amount_varies: bool
    key: str = ""             # counterparty key used for matching

    def next_dates(self, after: date, until: date) -> list[date]:
        out: list[date] = []
        if self.cadence == "weekly":
            d = self.last_date + timedelta(days=7)
            while d <= until:
                if d > after:
                    out.append(d)
                d += timedelta(days=7)
            return out
        step = 1 if self.cadence == "monthly" else 3
        k = 1
        while True:
            d = _add_months(self.last_date, step * k, self.day_of_month or self.last_date.day)
            if d > until:
                return out
            if d > after:
                out.append(d)
            k += 1


def find_recurring(txs: list[Transaction], min_occurrences: int = 2) -> list[RecurringItem]:
    groups: dict[tuple[str, str], list[Transaction]] = defaultdict(list)
    for t in txs:
        groups[(t.direction, counterparty_key(t.description))].append(t)

    items: list[RecurringItem] = []
    for (direction, key), group in groups.items():
        group.sort(key=lambda t: t.date)
        if len(group) < min_occurrences:
            continue
        gaps = [(b.date - a.date).days for a, b in zip(group, group[1:])]
        gap = median(gaps)
        cadence = next((c for c, (lo, hi) in CADENCES.items() if lo <= gap <= hi), None)
        if cadence is None or any(g < CADENCES[cadence][0] * 0.6 for g in gaps):
            continue
        amounts = [abs(t.amount) for t in group]
        lo, hi = min(amounts), max(amounts)
        if hi > lo * Decimal("1.5"):          # too different to call it the same payment
            continue
        typical = _q(Decimal(median(amounts)))
        sign = 1 if direction == "inflow" else -1
        items.append(RecurringItem(
            name=FRIENDLY_NAMES.get(group[-1].category, payee_name(key)),
            category=group[-1].category,
            direction=direction,
            cadence=cadence,
            amount=sign * typical,
            day_of_month=int(median(t.date.day for t in group)) if cadence != "weekly" else None,
            last_date=group[-1].date,
            occurrences=len(group),
            amount_varies=hi != lo,
            key=key,
        ))
    items.sort(key=lambda i: i.amount)       # biggest outflows first
    return items


@dataclass
class ScheduledFlow:
    date: date
    name: str
    amount: Decimal
    kind: str   # recurring | one_off


@dataclass
class Forecast:
    as_of: date
    start_balance: Decimal
    end_date: date
    end_balance: Decimal
    lowest_balance: Decimal
    lowest_date: date
    min_balance_alert: Decimal | None
    first_breach_date: date | None
    recurring_in: Decimal
    recurring_out: Decimal
    irregular_in: Decimal
    irregular_out: Decimal
    daily: list[tuple[date, Decimal]]
    scheduled: list[ScheduledFlow]
    assumptions: list[str] = field(default_factory=list)


@dataclass
class Change:
    """A what-if adjustment.

    kind: one_off (add amount on date), delay (move a recurring item by days),
          remove (drop a recurring item), set_amount (change a recurring item's amount)
    """
    kind: str
    name: str = ""
    amount: Decimal | None = None
    on: date | None = None
    days: int = 0


def _match(item: RecurringItem, name: str) -> bool:
    n = name.lower()
    return n in item.name.lower() or n in item.category.lower() or n in item.key.lower()


def closing_balance(txs: list[Transaction]) -> Decimal | None:
    """The latest balance, added up over bank accounts; None when no statement shows a balance."""
    last = {t.account: t.balance for t in sorted(txs, key=lambda t: t.date) if t.balance is not None}
    return sum(last.values(), Decimal("0")) if last else None


def forecast(txs: list[Transaction], days: int = 30, min_balance: Decimal | None = None,
             conservative: bool = False, changes: list[Change] | None = None,
             recurring: list[RecurringItem] | None = None) -> Forecast:
    if not txs:
        raise ValueError("No transactions to forecast from.")
    if not 1 <= days <= 366:
        raise ValueError("Forecast horizon must be between 1 and 366 days.")
    txs = sorted(txs, key=lambda t: t.date)
    as_of = txs[-1].date
    end = as_of + timedelta(days=days)
    last_bal = closing_balance(txs)
    start = last_bal if last_bal is not None else sum((t.amount for t in txs), Decimal("0"))

    items = list(recurring if recurring is not None else find_recurring(txs))
    changes = changes or []
    delays: dict[int, int] = {}
    one_offs: list[ScheduledFlow] = []
    applied: list[str] = []
    for ch in changes:
        if ch.kind == "one_off":
            if ch.amount is None or ch.on is None:
                raise ValueError("A one-off change needs an amount and a date.")
            one_offs.append(ScheduledFlow(ch.on, ch.name or "One-off", _q(ch.amount), "one_off"))
            applied.append(f"Added {(ch.name or 'a one-off').lower()} of {inr(abs(ch.amount))} "
                           f"on {ch.on:%d %b %Y}")
            continue
        hits = [i for i, it in enumerate(items) if _match(it, ch.name)]
        if not hits:
            raise ValueError(f"No recurring item matches '{ch.name}'.")
        for i in hits:
            if ch.kind == "remove":
                applied.append(f"Removed {items[i].name}")
                items[i] = replace(items[i], amount=Decimal("0"))
            elif ch.kind == "set_amount":
                if ch.amount is None:
                    raise ValueError("set_amount needs an amount.")
                sign = 1 if items[i].direction == "inflow" else -1
                items[i] = replace(items[i], amount=sign * abs(_q(ch.amount)))
                applied.append(f"Set {items[i].name} to {inr(abs(ch.amount))}")
            elif ch.kind == "delay":
                delays[i] = delays.get(i, 0) + ch.days
                applied.append(f"Delayed {items[i].name} by {ch.days} days")
            else:
                raise ValueError(f"Unknown change kind '{ch.kind}'.")

    # 1. scheduled recurring flows
    scheduled: list[ScheduledFlow] = []
    for i, it in enumerate(items):
        if it.amount == 0:
            continue
        shift = timedelta(days=delays.get(i, 0))
        for d in it.next_dates(as_of - shift, end + shift):  # dates before the shift
            moved = d + shift
            if as_of < moved <= end:
                scheduled.append(ScheduledFlow(moved, it.name, it.amount, "recurring"))
    scheduled += [f for f in one_offs if as_of < f.date <= end]
    scheduled.sort(key=lambda f: (f.date, f.amount))

    # 2. irregular activity: history minus recurring matches, as a daily average
    recurring_keys = {(it.direction, it.key) for it in find_recurring(txs)}
    irregular = [t for t in txs if (t.direction, counterparty_key(t.description)) not in recurring_keys]
    span_days = max((as_of - txs[0].date).days + 1, 1)
    irr_in_total = sum((t.amount for t in irregular if t.amount > 0), Decimal("0"))
    irr_out_total = sum((t.amount for t in irregular if t.amount < 0), Decimal("0"))
    daily_in = Decimal("0") if conservative else irr_in_total / span_days
    daily_out = irr_out_total / span_days

    # 3. walk day by day
    by_day: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))
    for f in scheduled:
        by_day[f.date] += f.amount
    bal = start
    lowest, lowest_date = start, as_of
    breach = None
    daily: list[tuple[date, Decimal]] = []
    for n in range(1, days + 1):
        d = as_of + timedelta(days=n)
        bal += by_day[d] + daily_in + daily_out
        daily.append((d, _q(bal)))
        if bal < lowest:
            lowest, lowest_date = bal, d
        if min_balance is not None and breach is None and bal < min_balance:
            breach = d

    assumptions = [
        f"Starts from the balance of {_q(start)} on {as_of}.",
        f"{len([i for i in items if i.amount != 0])} recurring items are scheduled on their usual dates.",
        ("Irregular income is left out (conservative view)." if conservative else
         f"Irregular income and spending are averaged from {span_days} days of history."),
    ] + applied
    rec = [f for f in scheduled if f.kind == "recurring"]
    return Forecast(
        as_of=as_of, start_balance=_q(start), end_date=end, end_balance=_q(bal),
        lowest_balance=_q(lowest), lowest_date=lowest_date,
        min_balance_alert=min_balance, first_breach_date=breach,
        recurring_in=_q(sum((f.amount for f in rec if f.amount > 0), Decimal("0"))),
        recurring_out=_q(-sum((f.amount for f in rec if f.amount < 0), Decimal("0"))),
        irregular_in=_q(daily_in * days), irregular_out=_q(-daily_out * days),
        daily=daily, scheduled=scheduled, assumptions=assumptions,
    )
