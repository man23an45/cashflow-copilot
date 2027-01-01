"""Questions about a stretch of time: "How much did I sell in December?", "22 dec ko kitni bikri hui",
"How much sugar did I sell last month?", "How much did I pay suppliers in the last 30 days?".

They used to be answered for today, whatever day was asked. Here the period is read first and said back in
the answer; a question whose period or subject can't be read is left to the other rules."""
from __future__ import annotations

import re

from app.chat import reading
from app.chat.agent import Reply

_SOLD = re.compile(r"\b(?:sell|sold|sales?|bikri|becha|beche|bechi|bika|biki|bike)\b", re.IGNORECASE)
_SPENT = re.compile(r"\b(?:expenses?|kharch\w*|spent|spend|spending)\b", re.IGNORECASE)
_SUPPLIERS = re.compile(r"\bsuppliers?\b", re.IGNORECASE)
_PAID = re.compile(r"\b(?:paid|pay|payments?|spent|spend|diye|diya|kharch\w*)\b", re.IGNORECASE)
_BOUGHT = re.compile(r"\b(?:buy|bought|take|took|purchased?|liya|liye|li|kharid[aei]?)\b", re.IGNORECASE)
_ASKS = re.compile(r"\?|\b(?:how much|how many|what|show|tell|total|which|kitn[aei]|kya)\b|"
                   r"^\s*(?:my\s+|meri\s+|mera\s+)?(?:sales?|expenses?|bikri|kharch\w*)\b|\b(?:sales?|expenses?|bikri|kharcha)\s*$", re.IGNORECASE)
_NOT_THIS = re.compile(r"\b(?:owes?|owed|due|dues|baaki|baki|left|bach[aei]|stock|profit|munafa|earn\w*|kamai|if|agar|best|most|highest|lowest|"
                       r"compare\w*|than|vs|why|kyun?|average|per day|every)\b", re.IGNORECASE)


_QTY = re.compile(rf"\b\d[\d,.]*\s*(?:{reading.UNIT})\b(?:\s+of\b)?", re.IGNORECASE)


def when(label: str) -> str:
    """'December 2026' → 'in December 2026', '22 Dec 2026' → 'on 22 Dec 2026', 'today' stays."""
    if re.match(r"\d{1,2} [A-Z]", label) and " to " not in label:
        return "on " + label
    if re.match(r"\d{2} [A-Z].* to ", label):
        return "from " + label
    return "in " + label if re.match(r"[A-Z]|20\d\d|the last", label) else label


_TOP = re.compile(r"\bwhat\s+(?:items?\s+|goods\s+)?sells?\s+(?:the\s+)?(?:most|best|more|fastest)\b|"
                  r"\b(?:best|top|highest|fastest|most)[\s-]+(?:sell(?:ing|ers?)|sold)\b|\bsold\s+(?:the\s+)?most\b|\bsell(?:s|ing)?\s+(?:the\s+)?most\b|"
                  r"\b(?:sabse|sab\s+se)\s+(?:zyada|jyada|jada)\s+(?:kya\s+|kaun\s?sa\s+(?:\w+\s+)?|kaunsi\s+(?:\w+\s+)?)?(?:bik\w*|becha|bechi|beche|sale)\b|"
                  r"\b(?:kya|kaun\s?sa\s+\w+|kaunsi\s+\w+)\s+(?:sabse|sab\s+se)\s+(?:zyada|jyada|jada)\s+(?:bik\w*|becha|bechi|sale)\b", re.IGNORECASE)


def _best_sellers(original: str, run, calls: list) -> Reply:
    found = reading.find_period(original)
    out = run("get_best_sellers", found[0] if found else _last_30())
    if "error" in out:
        return Reply(out["error"], calls)
    at = when(out["period"])
    if not out["items"]:
        return Reply(f"No item sales are recorded in your book {at}. Counter totals don't say which items were sold.", calls)
    return Reply("\n".join([f"Sold most {at}:", *[f"- {r['item']}: **{r['sold']} {r['unit']}** sold, {r['in_stock']} left" for r in out["items"]],
                            "By quantity, from sales recorded with an item. Counter totals don't say which items were sold."]), calls)


def period_reply(book, question: str, original: str, parties_in, unknown_in, items_in, run, has_bank: bool, calls: list) -> Reply | None:
    if _TOP.search(original) and not items_in(original) and not parties_in(original):
        return _best_sellers(original, run, calls)
    both = f"{question} {original}"
    found = reading.find_period(original) or reading.find_period(question)
    span, rest = found if found else (None, original)
    long = bool(span) and ("period" in span or span["start_date"] != span["end_date"])      # nobody records "sugar sold in December"
    if not (_ASKS.search(original) or long) or _NOT_THIS.search(both) or reading.event_kind(original, original) in ("negative", "plan", "wrong"):
        return None
    sold, spent = _SOLD.search(original), _SPENT.search(original)
    suppliers = _SUPPLIERS.search(original) and _PAID.search(original)
    if not sold and _BOUGHT.search(original) and any(p.kind == "customer" for p in parties_in(rest)):
        sold = True                                   # "How much sugar did Lakshmi Mess buy": sold, from this side of the counter
    if not (sold or spent or suppliers):
        return None
    if long and sold and "?" in original and (amount := _QTY.search(rest)):       # "Sold 20 bags in December?": how much was it, then?
        rest = rest[:amount.start()] + " " + rest[amount.end():]
        if not items_in(rest):
            return Reply("Which item? For example **How much sugar did I sell in December?** Nothing has been recorded.", calls, confident=False)
    if reading.numbers_in(rest):
        return None                                   # some other figure is in it: "sold 20 bags in December?"
    items, parties = items_in(rest), parties_in(rest)
    if sold and not suppliers and (items or any(p.kind == "customer" for p in parties)):
        args = span or _last_30()
        who = next((p.name for p in parties if p.kind == "customer"), "")
        lines = []
        for it in items[:3] or [None]:
            out = run("get_sold", {**({"item": it.name} if it else {}), **({"party": who} if who else {}), **args})
            if "error" in out:
                return Reply(out["error"], calls)
            to, at = f" to **{who}**" if who else "", when(out["period"])
            if it:
                none = out["quantity_sold"] == "0"
                lines.append(f"**{out['item']}**: " + (f"none sold{to} {at}." if none else f"{out['quantity_sold']} {out['unit']} sold{to} {at}.")
                             + (f" {out['quantity_returned']} {out['unit']} came back." if out["quantity_returned"] != "0" else ""))
            else:
                lines.append(f"Sales to **{who}** {at}: **{out['sales_total']['display']}**")
                if float(out["returned_total"]["value"]):
                    lines.append(f"- Returned by customers: {out['returned_total']['display']}")
        return Reply("\n".join([*lines, "From entries saved in your book."]), calls)
    if sold and not items and (name := unknown_in(rest)):
        return Reply(f"I couldn't find anyone called “{name}” in your book. Records → Customers and suppliers lists "
                     f"everyone. If they're new, say **Add customer {name}**.", calls)
    if suppliers:
        out = run("get_supplier_payments", span or _last_30())
        if "error" in out:
            return Reply(out["error"], calls)
        if not out["suppliers"] and has_bank:
            calls.pop()
            return None
        return Reply("\n".join([f"Paid to suppliers {when(out['period'])}: **{out['paid_total']['display']}**",
                                *[f"- {r['party']}: {r['paid']['display']}" for r in out["suppliers"]],
                                "These are from entries saved in your book; bank-statement spending is separate."]), calls)
    if span is None or parties or items:
        return None                                   # no day or month in it: the usual rules answer for today
    return _shop_total(book, original, span, bool(sold), bool(spent), run, has_bank, calls)


def _last_30() -> dict[str, str]:
    from datetime import timedelta
    from app.clock import today
    return {"start_date": (today() - timedelta(days=29)).isoformat(), "end_date": today().isoformat()}


def _shop_total(book, original: str, span: dict, sold: bool, spent: bool, run, has_bank: bool, calls: list) -> Reply | None:
    from app.ledger import book as L
    out = run("get_sales_and_expenses", span)
    if "error" in out:
        return Reply(out["error"], calls)
    at = when(out["period"])
    n = out["counts"]
    if spent and not sold and not n["expenses"] and has_bank and "today" not in at and "yesterday" not in at:
        calls.pop()                                   # the bank statement may know a month from before the book began
        return None
    if not any(n.values()):
        if at in ("today", "yesterday", "this week", "this month"):
            return Reply(f"Nothing recorded {at} yet. Record a sale like **Sold ₹4,500 cash** or an expense like **Paid ₹2,000 electricity bill**.", calls)
        return Reply(f"No sales or expenses are recorded in your book {at}.", calls)
    lines = []
    if sold:
        lines.append(f"Sales {at}: **{out['sales_total']['display']}**")
        lines.append(f"- Paid on the spot: {out['sales_paid_now']['display']}" + ("" if not out["paid_by_method"] else " (" + ", ".join(
            f"{L.METHOD_WORD[k]} {v['display']}" for k, v in out["paid_by_method"].items()) + ")"))
        lines.append(f"- On credit (invoices): {out['sales_on_credit']['display']}")
        if n.get("returns"):
            lines.append(f"- Returned by customers: {out['returned_total']['display']}")
            lines.append(f"Sales after returns: **{out['sales_after_returns']['display']}**")
    if spent or n["expenses"]:
        cat = L.expense_category(original)
        one = next((r for r in out["expenses_by_category"] if r["category"] == cat), None) if cat != L.OTHER_EXPENSE else None
        if spent and cat != L.OTHER_EXPENSE and not sold:
            lines.append(f"{cat} {at}: **{one['amount']['display'] if one else '₹0.00'}**")
        lines.append(f"Expenses {at}: **{out['expenses_total']['display']}**")
        lines += [f"- {r['category']}: {r['amount']['display']}" for r in out["expenses_by_category"]]
        if n.get("taken_home"):
            lines.append(f"Taken for home, not counted as an expense: {out['taken_home']['display']}")
    lines.append("These are from entries saved in your book; bank-statement spending is separate.")
    return Reply("\n".join(lines), calls)
