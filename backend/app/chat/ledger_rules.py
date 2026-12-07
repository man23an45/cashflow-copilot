"""Free-mode understanding of stock and payment questions (no AI needed).

Handles the everyday phrasings: "How much Basmati rice is left?", "Which items are
running low?", "Record 20 cartons received from Patel Traders", "Record ₹15,000
received from Sharma Stores", "Who has unpaid invoices?", "Who should I follow up
with today?", "Draft a reminder for Reddy Supermart".
Recording only *prepares* an entry; saving needs the user's Confirm.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.chat.agent import Reply

UNITS = r"cartons?|bags?|tins?|packs?|packets?|boxes?|cases?|sacks?|kgs?|kilos?|kilograms?|litres?|liters?|ltrs?|units?|pieces?|pcs|nos"
QTY = re.compile(rf"(?<![₹\d,.])(\d+(?:\.\d+)?)\s*({UNITS})?\b", re.IGNORECASE)
MONEY = re.compile(r"(?:₹|rs\.?|inr|rupees?)\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|l\b|k\b|thousand)?|"
                   r"(\d[\d,]*(?:\.\d+)?)\s*(?:rupees|rs\b|/-)", re.IGNORECASE)
RATE = re.compile(r"(?:at|@|for)\s*(?:₹|rs\.?)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:per|/|each|a)\s*\w*", re.IGNORECASE)

OUT_OF_SCOPE = re.compile(
    r"\b(file|filing|return|itr|deduct\w*|claim|save)\b.{0,30}\b(tax|gst|tds)\b|"
    r"\b(tax|gst|tds)\b.{0,20}\b(advice|filing|return|rate|slab|rules?|law|planning)\b|"
    r"\b(legal|lawyer|advocate|court|sue|lawsuit|notice|contract|agreement|police)\b|"
    r"\b(invest\w*|stock market|shares?|sensex|nifty|mutual funds?|crypto|bitcoin|gold rate|fd rates?)\b|"
    r"\b(joke|weather|news|cricket|ipl|movie|film|song|poem|recipe|horoscope|girlfriend|boyfriend)\b|"
    r"\b(who (made|built|created) you|are you (human|real|chatgpt|an ai))\b",
    re.IGNORECASE,
)
GREETING = re.compile(r"^\s*(hi|hello|hey|namaste|namaskar|good (morning|afternoon|evening)|hii+)\b[\s!.?]*$",
                      re.IGNORECASE)

REDIRECT = (
    "That's outside what I can help with. I stick to your stock, payments and cash flow, and I don't "
    "give tax, legal or investment advice (for those, please check with your CA or advisor).\n\n"
    "Here's what I can do:\n"
    "- **Stock:** “How much Basmati rice is left?”, “Which items are running low?”\n"
    "- **Record entries:** “Record 20 cartons received from Patel Traders”, “Record ₹15,000 received "
    "from Sharma Stores”\n"
    "- **Payments:** “Who has unpaid invoices?”, “Who should I follow up with today?”"
)


def ledger_help(book) -> str:
    item = book.items[0].name if book.items else "rice"
    cust = next((p.name for p in book.parties if p.kind == "customer"), "a customer")
    sup = next((p.name for p in book.parties if p.kind == "supplier"), "a supplier")
    return (
        "I can help with your stock and payments. Try:\n"
        f"- **How much {item} is left?**\n"
        "- **Which items are running low?**\n"
        f"- **Record 20 cartons received from {sup}**\n"
        f"- **Record ₹15,000 received from {cust}**\n"
        "- **Who has unpaid invoices?** / **Who should I follow up with today?**\n"
        f"- **Draft a reminder for {cust}**\n"
        "Upload a bank statement too if you want cash-flow forecasts."
    )


def _money(text: str) -> Decimal | None:
    m = MONEY.search(text)
    if not m:
        return None
    num, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), None)
    v = Decimal(num.replace(",", ""))
    unit = (unit or "").lower()
    if unit.startswith(("lakh", "lac")) or unit == "l":
        v *= 100000
    elif unit in ("k", "thousand"):
        v *= 1000
    return v


def _date(text: str) -> str | None:
    t = text.lower()
    if "yesterday" in t:
        return (date.today() - timedelta(days=1)).isoformat()
    if "today" in t:
        return date.today().isoformat()
    m = re.search(r"\bon\s+(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})", t)
    if m:
        import calendar
        months = {n.lower(): i for i, n in enumerate(calendar.month_abbr) if n}
        months.update({n.lower(): i for i, n in enumerate(calendar.month_name) if n})
        mon = months.get(m.group(2))
        if mon:
            y = date.today().year if mon <= date.today().month else date.today().year - 1
            return date(y, mon, int(m.group(1))).isoformat()
    return None


def _confirm_text(out: dict) -> str:
    return ("Please check this entry. **Nothing is saved until you press Confirm.**\n"
            + "\n".join(f"- {line}" for line in out["summary"]))


def _err(out: dict) -> Reply:
    return Reply(out["error"], [])


def ledger_reply(provider, question: str) -> Reply | None:
    """Answer a stock/payment question, or None if it isn't one."""
    from app.ledger import book as L

    book = provider.tools.store.book
    t = question.lower()
    calls: list[dict[str, Any]] = []
    run = lambda name, args: provider._run(name, args, calls)  # noqa: E731
    parties = L.parties_in_text(book, question)
    items = L.items_in_text(book, question)
    money = _money(question)
    when = _date(question)

    # ---- recording ------------------------------------------------------------
    record_word = re.search(r"\b(record|add|enter|log|note|book)\b", t)
    if money is not None and re.search(r"\b(received|got|collected|came in|deposited|paid (me|us)|payment from|from)\b", t) \
            and not re.search(r"\b(paid to|pay to|payment to|gave to|sent to)\b", t):
        who = next((p for p in parties if p.kind == "customer"), parties[0] if parties else None)
        out = run("prepare_entry", {"action": "payment_in", "party": who.name if who else "",
                                    "amount": float(money), "date": when})
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
    if money is not None and re.search(r"\b(paid|pay|payment to|gave|sent|transferred)\b", t):
        who = next((p for p in parties if p.kind == "supplier"), parties[0] if parties else None)
        out = run("prepare_entry", {"action": "payment_out", "party": who.name if who else "",
                                    "amount": float(money), "date": when})
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)

    qty_m = None
    for m in QTY.finditer(question):
        # skip numbers that are part of dates ("on 3 Dec") or invoice ids
        tail = question[m.end():m.end() + 5].lower()
        head = question[max(0, m.start() - 4):m.start()].lower()
        if re.match(r"\s*(st|nd|rd|th)?\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", tail) or "-" in head:
            continue
        qty_m = m
        break
    goods_in = re.search(r"\b(received|receive|arrived|delivered by|delivery from|came in|got|purchased|bought|stock in|inward)\b", t)
    goods_out = re.search(r"\b(sold|sell|sale|dispatched|delivered to|supplied to|gave|issued|outward)\b", t)
    if qty_m and (goods_in or goods_out) and (record_word or items or parties):
        qty, unit = qty_m.group(1), qty_m.group(2)
        rate_m = RATE.search(question)
        rate = float(rate_m.group(1).replace(",", "")) if rate_m else None
        is_sale = bool(goods_out) and not (goods_in and goods_in.start() < goods_out.start()
                                            and "from" in t)
        if goods_out and any(p.kind == "customer" for p in parties):
            is_sale = True
        if goods_in and any(p.kind == "supplier" for p in parties):
            is_sale = False
        kind = "customer" if is_sale else "supplier"
        who = next((p for p in parties if p.kind == kind), None)
        item_name = items[0].name if items else ""
        if not items:
            # an item the user named but we don't stock -> let validation say so
            m = re.search(rf"{re.escape(qty)}\s*(?:{UNITS})?\s*(?:of\s+)?([a-z][a-z ]{{1,30}}?)\s+"
                          r"(?:received|arrived|from|sold|to|delivered|came|bought|purchased)\b", t)
            cand = m.group(1).strip() if m else ""
            verbs = r"\b(received|arrived|from|sold|to|delivered|came|bought|purchased|record|of)\b"
            if cand and not re.search(verbs, cand) and cand not in ("goods", "stock", "items", "material",
                                                                    "more", "new", "the"):
                item_name = cand
        out = run("prepare_entry", {"action": "sell_goods" if is_sale else "receive_goods",
                                    "item": item_name, "quantity": float(qty),
                                    "unit": unit, "party": who.name if who else "", "rate": rate,
                                    "date": when})
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)

    # ---- collections ------------------------------------------------------------
    if re.search(r"\b(draft|write|prepare|make|create|send)\b.{0,30}\b(reminder|message|msg|whatsapp|sms|note)\b", t):
        who = next((p for p in parties if p.kind == "customer"), None)
        if who is None:
            return Reply("Which customer should the reminder be for?", calls, confident=False)
        out = run("draft_reminder", {"party": who.name})
        if "error" in out:
            return Reply(out["error"], calls)
        return Reply(f"Here's a reminder for **{who.name}** you can copy and send yourself "
                     f"(I never send messages):\n\n{out['draft']}", calls)
    if re.search(r"follow ?up|\bchase\b|\bcollect\w*\b|who should i (call|remind|contact|ask)|overdue|who to call", t):
        out = run("get_follow_ups", {})
        rows = out["follow_ups"]
        if not rows:
            return Reply("Nobody needs a follow-up today: no invoices are overdue or due in the next 2 days.", calls)
        lines = [f"Follow up with these customers today ({out['total_to_collect']['display']} in total):"]
        for r in rows:
            when_txt = (f"{r['days_overdue']} days overdue" if r["days_overdue"] else
                        f"due {date.fromisoformat(r['due']):%d %b}")
            lines.append(f"- **{r['party']}**: {r['outstanding']['display']} on {r['invoice']} ({when_txt})")
        lines.append("Say **draft a reminder for <name>** and I'll write a polite message for you to send.")
        return Reply("\n".join(lines), calls)

    # ---- stock ------------------------------------------------------------------
    if re.search(r"running low|low stock|low on|\breorder|re-order|need to (buy|order|restock)|out of stock|"
                 r"what should i (buy|order)|restock", t):
        out = run("get_low_stock", {})
        rows = out["low_stock"]
        if not rows:
            return Reply("Nothing is below its reorder level right now.", calls)
        lines = [f"{len(rows)} item{'s are' if len(rows) > 1 else ' is'} below the reorder level:"]
        for r in rows:
            sup = f" · usually from {r['usual_supplier']}" if r["usual_supplier"] else ""
            lines.append(f"- **{r['item']}**: {r['quantity']} {r['unit']} left "
                         f"(reorder at {r['reorder_level']}){sup}")
        return Reply("\n".join(lines), calls)
    if items and re.search(r"\bstock\b|\bleft\b|remaining|how (much|many)|available|in hand|have (i|we) got|do (i|we) have", t):
        lines = []
        for it in items[:3]:
            out = run("get_stock", {"item": it.name})
            last = out["last_movement"]
            line = f"**{out['item']}**: {out['quantity']} {out['unit']} in stock"
            if out["unit_note"]:
                line += f" ({out['unit_note']})"
            line += "."
            if last:
                verb = {"sold": "sold to", "received": "received from"}.get(last["type"], last["type"])
                line += (f" Last movement: {last['quantity']} {out['unit']} {verb} "
                         f"{last['party'] or '—'} on {date.fromisoformat(last['date']):%d %b %Y}.")
            if out["below_reorder_level"]:
                line += f" ⚠ Below the reorder level of {out['reorder_level']}."
            lines.append(line)
        return Reply("\n\n".join(lines), calls)
    if re.search(r"\b(all|full|current|whole|total) stock\b|stock (list|position|report|summary)|\binventory\b|"
                 r"^\s*stock\s*\??$", t):
        out = run("get_stock", {})
        lines = ["Current stock:"]
        for r in out["items"]:
            flag = " ⚠ low" if r["below_reorder_level"] else ""
            lines.append(f"- {r['item']}: {r['quantity']} {r['unit']}{flag}")
        return Reply("\n".join(lines), calls)

    # ---- balances -----------------------------------------------------------------
    payables = re.search(r"\b(do i owe|do we owe|i owe|we owe|payables?|suppliers? (dues|bills)|bills? (due|pending))\b", t)
    if payables or re.search(r"unpaid|outstanding|who owes|owes? (me|us)|owe me|pending (payments?|invoices?|amount)|"
                             r"receivables?|\bdues?\b|due from|balance|how much (does|do|is) .* (owe|due|pending)", t):
        if parties:
            out = run("get_balances", {"party": parties[0].name})
            key = "owes_you" if parties[0].kind == "customer" else "you_owe"
            total = out[key]["display"]
            if not out["open_invoices"]:
                return Reply(f"**{parties[0].name}** has nothing outstanding.", calls)
            head = (f"**{parties[0].name}** owes you **{total}**:" if key == "owes_you"
                    else f"You owe **{parties[0].name}** **{total}**:")
            rows = [f"- {r['invoice']} ({date.fromisoformat(r['date']):%d %b}): {r['outstanding']['display']} "
                    f"of {r['amount']['display']}, due {date.fromisoformat(r['due']):%d %b}"
                    + (f" · {r['days_overdue']} days overdue" if r["days_overdue"] else "")
                    for r in out["open_invoices"]]
            return Reply("\n".join([head] + rows), calls)
        out = run("get_balances", {})
        if payables:
            rows = out["unpaid_purchase_bills"]
            if not rows:
                return Reply("You have no unpaid supplier bills.", calls)
            lines = [f"You owe suppliers **{out['you_owe_suppliers']['display']}**:"]
            lines += [f"- {r['party']}: {r['outstanding']['display']} on {r['invoice']}, due "
                      f"{date.fromisoformat(r['due']):%d %b}" + (f" · {r['days_overdue']} days overdue"
                                                                 if r["days_overdue"] else "") for r in rows]
            return Reply("\n".join(lines), calls)
        rows = out["unpaid_sales_invoices"]
        if not rows:
            return Reply("No customer has unpaid invoices.", calls)
        lines = [f"Customers owe you **{out['customers_owe_you']['display']}** across {len(rows)} unpaid invoices:"]
        lines += [f"- **{r['party']}**: {r['outstanding']['display']} on {r['invoice']}, due "
                  f"{date.fromisoformat(r['due']):%d %b}" + (f" · {r['days_overdue']} days overdue"
                                                             if r["days_overdue"] else "") for r in rows]
        lines.append(f"You owe suppliers {out['you_owe_suppliers']['display']}.")
        return Reply("\n".join(lines), calls)

    if re.search(r"activity|\blog\b|recent entries|what (have|did) (i|we) (record|save|enter)|entries (saved|made)", t):
        out = run("get_activity_log", {"limit": 10})
        if not out["entries"]:
            return Reply("No entries have been saved through the chat yet.", calls)
        lines = ["Recently saved entries:"]
        lines += [f"- {e['id']} · {e['summary'].split(';')[0]}" for e in out["entries"]]
        return Reply("\n".join(lines), calls)
    return None
