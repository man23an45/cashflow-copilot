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
from app.engine.summary import inr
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
    r"\b(should|can|shall|could) (i|we)\b.{0,25}\b(take|get|apply for|borrow)\b.{0,12}\bloans?\b|"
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


SETUP_HELP = (
    "Let's set up your shop. Tell me what you have, the way you'd say it; each step shows a slip "
    "and nothing is saved until you press Confirm:\n"
    "- **Add item Sugar, 50 kg bags, 14 in stock, reorder at 10** (one line per item)\n"
    "- **Add customer Sharma Stores 98765 43210** or **Add supplier Patel Traders**\n"
    "- **Sharma Stores owes me ₹12,000 from before** for money owed from before\n"
    "Have a list already? Use **Records → Import from a spreadsheet**. Then record sales, payments and "
    "expenses in plain words or Hinglish, like **aaj 8500 ki bikri hui UPI se**."
)


def ledger_help(book) -> str:
    if not book.items or not book.parties:
        return SETUP_HELP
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


# A name written after from/to/by, e.g. "from Gupta Traders at ₹1,800" -> "Gupta Traders".
NAMED = re.compile(r"\b(?:from|to|by)\s+([A-Z][\w&.'-]*(?:\s+(?:[A-Z][\w&.'-]*|&))*)")
# Questions and plans, not things that happened: these never become entries.
HYPOTHETICAL = re.compile(r"\b(can|could|should|shall|may) (i|we)\b|\bafford\b|\bwhat if\b|\bif (i|we)\b|"
                          r"\bagar\b|\bsakta\b|\bsakti\b|\bchahiye\b|\b(doon|dun|mangwaun|karun)\b|\bya nahi\b|"
                          r"\bsuppose\b|\bplanning to\b|\bthinking of\b|\bshould\b", re.IGNORECASE)
OWES_CLAIM = re.compile(r"^\s*([a-z][\w .&'-]{0,40}?)\s+owes\s+(?:me|us)\b", re.IGNORECASE)
PLAIN_NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)")


def _unknown_name(book, question: str) -> str | None:
    """The party the owner named, if it isn't one we know (so a look-alike isn't used instead)."""
    m = NAMED.search(question)
    if not m:
        return None
    n = m.group(1).strip().lower()
    if re.fullmatch(r"(upi|cash|card|bank|neft|rtgs|imps|cheque|gpay|g pay|google pay|phonepe|phone pe|paytm|bhim|"
                    r"qr|today|yesterday)( \w+)?", n):
        return None                       # "by UPI", "by Cash": how it was paid, not who
    for p in book.parties:
        name = p.name.lower()
        if name == n or name.startswith(n + " ") or n.startswith(name):
            return None
    return m.group(1).strip()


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
    unknown = _unknown_name(book, question)
    if unknown:   # "Gupta Traders" must not turn into "Gupta Kirana"
        parties = [p for p in parties if p.name.lower() in t]

    # ---- "X owes me 8,000": a claim to check, not a question about everyone ----------
    def _slip(args: dict) -> Reply:
        out = run("prepare_entry", args)
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)

    def _num_after(pos: int) -> Decimal | None:
        if money is not None:
            return money
        m = PLAIN_NUMBER.search(question[pos:])
        return Decimal(m.group(1).replace(",", "")) if m else None

    asking = HYPOTHETICAL.search(question) or "?" in question

    # ---- corrections: "cancel E0003", "undo the last entry", "galti ho gayi, last entry hatao" ------
    ent = re.search(r"\b(e\d{1,5})\b", t)
    last_word = re.search(r"\b(last|pichli|pichhli|previous|aakhri|akhri) (entry|one|wali)\b|\blast entry\b", t)
    if re.search(r"\b(cancel|undo|reverse|delete|remove|hatao|hata do|mita do|galat|galti|wrong|mistake)\b", t) \
            and (ent or last_word):
        if asking:
            return Reply("Yes. Say **Cancel E0003** (use the entry number from Records → Entries) or **Undo the "
                         "last entry**. I'll show what changes before anything is saved, and the old entry stays "
                         "in your records, marked as cancelled.", calls)
        return _slip({"action": "correction", "entry": ent.group(1).upper() if ent else "",
                      "reason": ""})

    # ---- a new item with its stock in hand: "Add item Sugar, 50 kg bags, 14 in stock, reorder at 10" ----
    newi = re.search(r"\badd\s+(.+?)\s+as\s+(?:a\s+)?new\s+item\b(.*)$", question, re.IGNORECASE) or \
        re.search(r"\b(?:add|new|naya|nayi|nya)\b.{0,10}?\bitem\b[\s:,-]*(.*)$", question, re.IGNORECASE)
    if newi and not asking and money is None:
        rest = " ".join(g for g in newi.groups() if g)
        units = UNITS + r"|bottles?|dozens?|jars?|pouch(?:es)?|bundles?|rolls?|trays?"
        note_m = re.search(r"(\d+(?:\.\d+)?\s*(?:kg|kgs|g|gm|gms|grams?|l|litres?|liters?|ml))\s*(?:each\s+)?"
                           rf"(?=({units})\b)", rest, re.IGNORECASE)
        unit_note = f"{note_m.group(1).replace('kgs', 'kg')} each" if note_m else ""
        scan = rest[:note_m.start()] + " " * (note_m.end() - note_m.start()) + rest[note_m.end():] if note_m else rest
        name = re.split(rf"[,:;(]|\s+-\s+|\s\d|\s(?:{units})\b|\s(?:hai|hain)\b", " " + scan.strip(), maxsplit=1,
                        flags=re.IGNORECASE)[0].strip()
        reorder_m = re.search(r"reorder\s*(?:at|level|when below|below|point)?\s*(?:is|of|:)?\s*(\d+(?:\.\d+)?)", scan, re.IGNORECASE)
        scan2 = scan[:reorder_m.start()] + scan[reorder_m.end():] if reorder_m else scan
        unit_m = re.search(rf"\b({units})\b", scan2, re.IGNORECASE)
        qty_m2 = re.search(rf"(\d+(?:\.\d+)?)\s*(?:{units})?\s*(?:in stock|stock|hai|hain|have|left|in hand|opening)?",
                           scan2[len(name):] if scan2.strip().startswith(name) else scan2, re.IGNORECASE)
        if not name:
            return Reply("What's the item called? For example **Add item Sugar, 50 kg bags, 14 in stock, reorder at 10**.",
                         calls, confident=False)
        if not unit_m:
            return Reply(f"What do you count {name} in: bags, cartons, tins, kg, pieces? For example **Add item {name}, "
                         f"cartons, 20 in stock, reorder at 5**.", calls, confident=False)
        return _slip({"action": "add_item", "item": name, "unit": unit_m.group(1),
                      "quantity": float(qty_m2.group(1)) if qty_m2 else 0,
                      "reorder": float(reorder_m.group(1)) if reorder_m else 0, "unit_note": unit_note})

    # ---- a new customer or supplier: "Add customer Ramesh Kumar 98765 43210" ----------------------
    newp = re.search(r"\b(add|new|naya|nayi|nya)\b.{0,12}?\b(customer|supplier|grahak|vendor|party)\b"
                     r"(?:\s+(?:called|named|hai|is))?[\s:,-]*(.*)$", question, re.IGNORECASE)
    if newp and not asking and money is None:
        kind = "supplier" if newp.group(2).lower() in ("supplier", "vendor") else "customer"
        rest = newp.group(3)
        ph = re.search(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}", rest)
        name = re.split(r",|\bphone\b|\bmobile\b|\bno\.?\b|\bnumber\b", rest[:ph.start()] if ph else rest,
                        flags=re.IGNORECASE)[0].strip(" .:-")
        if not name:
            return Reply(f"What's the new {kind}'s name? For example **Add {kind} Ramesh Kumar 98765 43210**.",
                         calls, confident=False)
        return _slip({"action": "add_party", "party": name, "kind": kind, "phone": ph.group(0) if ph else ""})

    # ---- money owed from before: "Ramesh owes me 8,000", "I owe Patel Traders 12,000",
    #      "Add ₹8,000 old dues for Ramesh", "Patel ka 12000 dena hai", "Ramesh se 8000 lene hain" ----
    claim = OWES_CLAIM.match(question)
    i_owe = re.match(r"^\s*(?:i|we)\s+owe\s+(.+?)\s+(?:₹|rs\.?\s*)?\d", question, re.IGNORECASE)
    hi_due = re.search(r"^\s*(.+?)\s+(ka|ke|ki|se)\s+(?:₹|rs\.?\s*)?(\d[\d,]*)\s*(?:rupaye|rs)?\s*"
                       r"(dena|dene|lena|lene)\s*(hai|hain|baki|baaki)?\b", question, re.IGNORECASE)
    old_word = re.search(r"\b(old dues|old balance|opening balance|from before|purana|purane|pichla|pichhla|"
                         r"baki|baaki|udhaar|udhar)\b", t)
    if not asking and (claim or i_owe or hi_due or (old_word and (money is not None or PLAIN_NUMBER.search(question)))):
        if claim or i_owe:
            m = claim or i_owe
            name, direction = m.group(1).strip(), "owes_you" if claim else "you_owe"
            num = _num_after(m.end(1))
        elif hi_due:
            name = hi_due.group(1).strip()
            direction = "you_owe" if hi_due.group(4).lower().startswith("de") else "owes_you"
            num = Decimal(hi_due.group(3).replace(",", ""))
        else:
            direction = "you_owe" if re.search(r"\b(i owe|we owe|to pay|dena|supplier)\b", t) else "owes_you"
            fm = re.search(r"\b(?:for|from|of|to|with)\s+([A-Za-z][\w&.'-]*(?:\s+(?!old\b|dues\b|balance\b)"
                           r"[A-Za-z][\w&.'-]*){0,3})", question)
            name = fm.group(1).strip() if fm else (parties[0].name if parties else "")
            num = _num_after(0)
        if num is None:
            return Reply(f"How much {'does ' + name + ' owe you' if direction == 'owes_you' else 'do you owe ' + name}?",
                         calls, confident=False)
        if not name:
            return Reply("Who owes the money? For example **Ramesh owes me ₹8,000 from before**.", calls, confident=False)
        known = next((p for p in parties if p.kind == ("customer" if direction == "owes_you" else "supplier")), None)
        if known and claim and not old_word:
            # a known customer: check the book first instead of adding to what they owe
            out = run("get_balances", {"party": known.name})
            owed = Decimal(out["owes_you"]["value"])
            head = f"Your book shows **{known.name}** owes you **{out['owes_you']['display']}**"
            if num == owed:
                return Reply(head + ", which matches what you said.", calls)
            return Reply(head + f", not {inr(num)}. I haven't changed anything. If a sale or payment is missing, "
                         f"tell me what happened (for example **Received ₹5,000 from {known.name}**). If it's money "
                         f"from before you started, say **Add {inr(num)} old dues for {known.name}**.", calls)
        return _slip({"action": "opening_due", "party": known.name if known else name, "amount": float(num),
                      "direction": direction, "date": when})

    # ---- Hinglish, first slice (#37): "Sharma ne 5000 diye", "kitna sugar bacha hai" ----------
    hi_paid = re.search(r"^\s*(.+?)\s+ne\s+(?:₹|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:rupaye|rupees|rs)?\s*"
                        r"(diye|diya|de diye|de diya|bheje|bheja|jama kiye|jama kiya|lautaye|chukaye)\b", t)
    if hi_paid and not HYPOTHETICAL.search(question):
        who = next((p for p in parties if p.kind == "customer"), None)
        name = question[hi_paid.start(1):hi_paid.end(1)].strip()
        out = run("prepare_entry", {"action": "payment_in", "party": who.name if who else name,
                                    "amount": float(Decimal(hi_paid.group(2).replace(",", ""))), "date": when})
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
    if items and re.search(r"\bkitn[ae]\b.*\b(bacha|bachi|bache|hai|hain|pada|padi|stock)\b|\b(bacha|bachi|bache) (hai|hain|kitna)", t):
        out = run("get_stock", {"item": items[0].name})
        line = f"**{out['item']}**: {out['quantity']} {out['unit']} in stock"
        if out["unit_note"]:
            line += f" ({out['unit_note']})"
        if out["below_reorder_level"]:
            line += f". ⚠ Below the reorder level of {out['reorder_level']}"
        return Reply(line + ".", calls)

    # ---- recording ------------------------------------------------------------
    record_word = re.search(r"\b(record|add|enter|log|note|book)\b", t)
    hypo = HYPOTHETICAL.search(question) and not record_word
    goods_in_words = r"\b(received|receive|arrived|delivered by|delivery from|came in|got|purchased|bought|stock in|inward)\b"
    unit_given = any(m.group(2) for m in QTY.finditer(question))
    if hypo:
        if money is not None:
            return None          # "can I afford to pay ₹50,000": the what-if tool answers this
        if items and unit_given and re.search(goods_in_words + r"|\b(buy|order|stock up)\b", t):
            out = run("get_stock", {"item": items[0].name})
            return Reply("That's a question, so I haven't made an entry. "
                         f"**{out['item']}**: {out['quantity']} {out['unit']} in stock now. To see whether "
                         "you can afford it, tell me what it will cost, for example **Can I afford to "
                         "spend ₹ (cost) next week?**", calls)
    if not hypo and money is not None and not items and not unit_given and (
            re.search(r"\b(bought|purchased|purchase)\b", t)
            or re.search(r"\b(spent|spend|kharch\w*)\b.*\b(stock|maal|goods|items?)\b", t)):
        return Reply(f"Which items did you buy for {inr(money)}, and how many of each? I need the items "
                     "to keep your stock right. For example: **Bought 20 bags of sugar from Shree Sugar Co "
                     "at ₹1,800 each**. Nothing has been recorded yet.", calls, confident=False)
    goods_with_price = RATE.search(question) or (items and unit_given)
    is_question = "?" in question or re.match(r"\s*(how|what|show|tell|kitn|kya|which|did|do|have)\b", t)

    # ---- shop expenses: "Paid ₹2,000 electricity bill", "Rent 15000 diya" -----------------
    cat = L.expense_category(t)
    spend_verb = re.search(r"\b(spent|spend|expenses?|kharch\w*|paid|pay|gave|diya|diye|bill|bhara)\b", t)
    if not hypo and not is_question and not (items and (unit_given or cat == L.OTHER_EXPENSE)) \
            and not RATE.search(question) and not parties and not unknown \
            and spend_verb and (cat != L.OTHER_EXPENSE or re.search(r"\b(spent|expenses?|kharch\w*)\b", t)) \
            and not re.search(r"\b(stock|maal|goods)\b", t):
        amount = money
        if amount is None and cat != L.OTHER_EXPENSE:
            nums = [Decimal(n.replace(",", "")) for n in PLAIN_NUMBER.findall(question)]
            amount = max(nums) if nums else None
        if amount is not None:
            out = run("prepare_entry", {"action": "expense", "amount": float(amount), "category": cat,
                                        "method": L.payment_method(t), "date": when})
            return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
        return Reply(f"How much was the {cat.lower()} expense? For example **Paid ₹2,000 electricity bill**.",
                     calls, confident=False)

    # ---- counter sales without items: "Today's cash sales ₹8,500", "aaj 8500 ki bikri" ---------
    if not hypo and not is_question and not items and not unit_given and \
            not any(p.kind == "customer" for p in parties) and \
            re.search(r"\b(sold|sales?|bikri|becha|counter|galla)\b", t):
        amount = money
        if amount is None and re.search(r"\b(sales?|bikri|galla|counter)\b", t):
            nums = [Decimal(n.replace(",", "")) for n in PLAIN_NUMBER.findall(question)]
            amount = max(nums) if nums else None
        if amount is not None:
            out = run("prepare_entry", {"action": "cash_sale", "amount": float(amount),
                                        "method": L.payment_method(t), "date": when})
            return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
    # ---- payments in plain English with a known name: "Sharma paid 4000 in cash", "I paid 8000 to Patel" ----
    pay_words = r"\b(paid|pays|transferred)\b"          # money only; "received 5,000" could be goods, so that asks
    if not hypo and not is_question and money is None and parties and not goods_with_price and not unit_given \
            and re.search(pay_words, t):
        nums = [Decimal(n.replace(",", "")) for n in PLAIN_NUMBER.findall(question)]
        if len(nums) == 1 and nums[0] > 0:
            cust = next((p for p in parties if p.kind == "customer"), None)
            supp = next((p for p in parties if p.kind == "supplier"), None)
            we_paid = re.search(r"\b(i|we)\s+(paid|gave|sent|transferred)\b|\b(paid|gave|sent|transferred)\s+(to)\b", t)
            if cust and not we_paid:
                out = run("prepare_entry", {"action": "payment_in", "party": cust.name, "amount": float(nums[0]),
                                            "method": L.payment_method(t), "date": when})
                return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
            if supp and (we_paid or not cust):
                out = run("prepare_entry", {"action": "payment_out", "party": supp.name, "amount": float(nums[0]),
                                            "method": L.payment_method(t), "date": when})
                return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
    if not hypo and money is not None and not goods_with_price and re.search(r"\b(received|got|collected|came in|deposited|paid (me|us)|payment from|from)\b", t) \
            and not re.search(r"\b(paid to|pay to|payment to|gave to|sent to)\b", t):
        who = next((p for p in parties if p.kind == "customer"), parties[0] if parties else None)
        out = run("prepare_entry", {"action": "payment_in", "party": who.name if who else (unknown or ""),
                                    "amount": float(money), "date": when})
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
    if not hypo and money is not None and not goods_with_price and re.search(r"\b(paid|pay|payment to|gave|sent|transferred)\b", t):
        who = next((p for p in parties if p.kind == "supplier"), parties[0] if parties else None)
        out = run("prepare_entry", {"action": "payment_out", "party": who.name if who else (unknown or ""),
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
    goods_in = re.search(goods_in_words, t)
    goods_out = re.search(r"\b(sold|sell|sale|dispatched|delivered to|supplied to|gave|issued|outward)\b", t)
    if not hypo and qty_m and (goods_in or goods_out) and (record_word or items or parties):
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
        if not items and not unit and goods_in and not is_sale and money is None and \
                (not parties or any(p.kind == "customer" for p in parties)):
            # "Received 5,000 from Sharma Stores": rupees or goods? Ask rather than guess.
            raw = PLAIN_NUMBER.search(question[qty_m.start():])
            n = raw.group(1) if raw else qty
            frm = parties[0].name if parties else (unknown or "them")
            return Reply(f"Is that a payment or goods? If {frm} paid you, say **Received ₹{n} from {frm}**. "
                         f"If goods arrived, tell me the item and unit, for example **Received 20 bags of "
                         f"sugar**. Nothing has been recorded yet.", calls, confident=False)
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
        method_said = L.payment_method(t, default="")
        if is_sale and items and ((who is None and not unknown and (rate is not None or money is not None))
                                  or method_said):
            out = run("prepare_entry", {"action": "cash_sale", "item": item_name, "quantity": float(qty),
                                        "unit": unit, "rate": rate,
                                        "amount": float(money) if (money is not None and rate is None) else None,
                                        "method": method_said or "cash",
                                        "party": who.name if who else "", "date": when})
            return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
        out = run("prepare_entry", {"action": "sell_goods" if is_sale else "receive_goods",
                                    "item": item_name, "quantity": float(qty),
                                    "unit": unit, "party": who.name if who else (unknown or ""), "rate": rate,
                                    "date": when})
        return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)

    # ---- sales and expenses questions ------------------------------------------------
    sales_q = re.search(r"\b(sell|sold|sales?|bikri|becha|bika|kamai|income today)\b", t)
    exp_q = re.search(r"\b(expenses?|kharch\w*|spent|spend)\b", t) and book.expenses
    if is_question and money is None and (sales_q or exp_q) and not items:
        period = ("yesterday" if re.search(r"yesterday|\bkal\b", t) else
                  "last_week" if re.search(r"last week|pichhle hafte|pichle hafte", t) else
                  "this_week" if re.search(r"this week|is hafte|week", t) else
                  "last_month" if re.search(r"last month|pichhle mahine|pichle mahine", t) else
                  "this_month" if re.search(r"this month|is mahine|month", t) else "today")
        out = run("get_sales_and_expenses", {"period": period})
        lines = []
        if sales_q:
            lines.append(f"Sales {out['period']}: **{out['sales_total']['display']}**")
            lines.append(f"- Paid on the spot: {out['sales_paid_now']['display']}"
                         + ("" if not out["paid_by_method"] else " (" + ", ".join(
                             f"{L.METHOD_WORD[k]} {v['display']}" for k, v in out["paid_by_method"].items()) + ")"))
            lines.append(f"- On credit (invoices): {out['sales_on_credit']['display']}")
        if exp_q or (sales_q and out["counts"]["expenses"]):
            lines.append(f"Expenses {out['period']}: **{out['expenses_total']['display']}**")
            lines += [f"- {r['category']}: {r['amount']['display']}" for r in out["expenses_by_category"]]
        if not any(out["counts"].values()):
            lines = [f"Nothing recorded {out['period']} yet. Record a sale like **Sold ₹4,500 cash** or an "
                     f"expense like **Paid ₹2,000 electricity bill**."]
        else:
            lines.append("These are from entries saved in your book; bank-statement spending is separate.")
        return Reply("\n".join(lines), calls)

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
