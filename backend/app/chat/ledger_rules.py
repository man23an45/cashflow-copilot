"""Free-mode understanding of stock and payment questions (no AI needed).

Handles the everyday phrasings: "How much Basmati rice is left?", "Which items are
running low?", "Record 20 cartons received from Patel Traders", "Record ₹15,000
received from Sharma Stores", "Who has unpaid invoices?", "Who should I follow up
with today?", "Draft a reminder for Reddy Supermart".
Recording only *prepares* an entry; saving needs the user's Confirm.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from app.engine.summary import inr
from typing import Any

from app.chat.agent import Reply
from app.chat import careful, reading
from app.chat.adjust_rules import adjustment_reply
from app.chat.names import Shield

UNITS = reading.UNIT
QTY = re.compile(rf"(?<![₹\d,.])(\d[\d,]*(?:\.\d+)?)\s*({UNITS})?\b", re.IGNORECASE)
MONEY = re.compile(r"(?:₹|rs\.?|inr|rupees?)\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|l\b|k\b|thousand)?|"
                   r"(\d[\d,]*(?:\.\d+)?)\s*(?:rupees|rs\b|/-)", re.IGNORECASE)
_FIG = r"(\d[\d,]*(?:\.\d+)?)"
_RS = r"(?:₹|rs\.?|inr|rupees?)?\s*"
# A price for each: "at ₹2,100 each", "₹2100 per bag", "2100/bag", "@2100", "at 2100", "rate 2100"
RATE = re.compile(rf"(?:\bat|@|\bfor|\brate(?:\s+of)?)?\s*{_RS}{_FIG}\s*(?:rupees|rs\.?)?\s*(?:\bper\b|/(?!-)|\beach\b)\s*\w*|"
                  rf"(?:\bat|@|\bfor)\s*{_RS}{_FIG}\s*a\s+\w+|"
                  rf"(?:\bat|@|\brate(?:\s+of)?)\s*{_RS}{_FIG}(?![\d.,]*\d)(?!\s*(?:{UNITS}|am|pm|baje|%)\b)", re.IGNORECASE)
# One price for the lot: "for ₹10,500", "total 10500"
TOTAL = re.compile(rf"\b(?:for|total(?:\s+of)?|worth)\s*{_RS}{_FIG}(?![\d.,]*\d)(?!\s*(?:{UNITS}|days?|weeks?|months?)\b)", re.IGNORECASE)


def _fig(m: re.Match | None) -> Decimal | None:
    return Decimal(next(g for g in m.groups() if g).replace(",", "")) if m else None


OUT_OF_SCOPE = re.compile(
    r"\b(file|filing|return|itr|deduct\w*|claim|save)\b.{0,30}\b(tax|gst|tds)\b|"
    r"\b(?:gst|tax|tds)\b.{0,25}\b(?:do\s+(?:i|we)\s+owe|bharna|to\s+pay)\b(?!.*\d)|\b(?:how\s+much|kitna)\s+(?:gst|tax|tds)\b(?!.*\b(?:paid|spent|diya|bhara|did)\b)|"
    r"\b(tax|gst|tds)\b.{0,20}\b(advice|filing|return|rate|slab|rules?|law|planning)\b|"
    r"\b(legal|lawyer|advocate|court|sue|lawsuit|notice|contract|agreement|police)\b|"
    r"\b(should|can|shall|could) (i|we)\b.{0,25}\b(take|get|apply for|borrow)\b.{0,12}\bloans?\b|"
    r"\b(invest\w*|stock market|shares?|sensex|nifty|mutual funds?|crypto|bitcoin|gold rate|fd rates?)\b|"
    r"\b(joke|weather|mausam|baa?rish|rain(?:ing)?|news|cricket|ipl|movie|film|song|poem|recipe|horoscope|girlfriend|boyfriend)\b|"
    r"\b(who (made|built|created) you|are you (?:a |an )?(?:human|real|chatgpt|ai|robot|bot|computer|machine|person)[\w ]*)\b",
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


SHOP_HELP = "I can help with your stock and payments. Try:"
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
        SHOP_HELP + "\n"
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


def _confirm_text(out: dict) -> str:
    return ("Please check this entry. **Nothing is saved until you press Confirm.**\n"
            + "\n".join(f"- {line}" for line in out["summary"]))


def _err(out: dict) -> Reply:
    return Reply(out["error"], [])


# Questions and plans, not things that happened: these never become entries.
HYPOTHETICAL = re.compile(r"^\s*if\b|\b(can|could|should|shall|may) (i|we)\b|\bafford\b|\bwhat if\b|\bif (i|we)\b|"
                          r"\bagar\b|\bsakta\b|\bsakti\b|\bchahiye\b|\b(doon|dun|mangwaun|karun)\b|\bya nahi\b|"
                          r"\bsuppose\b|\bsocha hai\b|\bplanning to\b|\bthinking of\b|\bshould\b", re.IGNORECASE)
OWES_CLAIM = re.compile(r"^\s*(?!who\b|kaun\b|how\b|what\b)([a-z][\w .&'-]{0,40}?)\s+owes\s+(?:me|us)\b", re.IGNORECASE)
PLAIN_NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)")


# ---- the name the owner used, known to us or not ------------------------------------------
_JOIN = "\ue000"                                   # holds "Gupta & Sons" together as one word while names are read
_WORD = rf"[A-Za-z][\w&.'{_JOIN}-]*"
_ENDS_NAME = re.compile(r"^(?:at|for|by|on|in|with|and|aur|yesterday|today|each|per|rate|rs|inr|cash|upi|card|bank|cheque|check|neft|"
                        r"rtgs|imps|gpay|phonepe|paytm|online|old|dues|balance|before|paid|received|against|total|only|as|via|hai|hain|"
                        r"ne|ko|se|ka|ke|ki|wala|wali|this|last|full|credit|udhaar|worth|of|from|to|bill|invoice|advance|owe|owes|have|still|today|now|need|cost|it|this|that)$", re.IGNORECASE)
_NOT_A_NAME = re.compile(r"^(?:me|us|i|we|he|she|they|him|her|them|home|counter|galla|customers?|suppliers?|walk-?in|the|a|an|my|our|your|"
                         r"shop|dukaan|someone|somebody|everyone|everybody|anyone|anybody|nobody|all|any|each|new|date|cash|upi|card|bank|online|cheque|goods|stock|maal|saman|items?|grahak|"
                         r"payments?|amount|money|paise|paisa|rupees?|rs|today'?s?|yesterday'?s?|aaj|kal|total|sales?|bikri|record|add|enter|"
                         r"log|note|please|sold|bought|got|gave|paid|received|receive|purchased|expenses?|delivery|bill|just|also|have|"
                         r"pay|buy|sell|spend|get|be|do|expand|collect|see|call|follow|reorder|order|keep|make|stop|lend|hire|know|check|"
                         r"remind|run|what|who|how|which|when|why|kya|can|should|will|misc|other|nahi|ab|dr|cr|not|has|did|does|is|are|if|no|yes)$",
                         re.IGNORECASE)
_SUBJECT = re.compile(rf"^\s*({_WORD}(?:\s+{_WORD}){{0,3}}?)\s+(?:has\s+)?(?:paid|gave|sent|transferred|bought|took|purchased|received|"
                      r"returned|deposited)\b", re.IGNORECASE)
_OBJECT = re.compile(rf"\b(?:from|to|does|do i owe|reminder for)\s+(?:the\s+)?(?:new\s+)?(?:(?:customer|supplier)\s+)?((?:{_WORD})(?:\s+{_WORD}){{0,4}})", re.IGNORECASE)
_VERB_OBJECT = re.compile(rf"\b(?:paid|gave|sent|transferred)\s+(?!to\b)((?:{_WORD})(?:\s+{_WORD}){{0,2}})\s+(?:₹|rs\.?\s*)?\d", re.IGNORECASE)


def _said_name(raw: str) -> str:
    out: list[str] = []
    for w in raw.split():
        if _ENDS_NAME.match(w) or (not out and _NOT_A_NAME.match(w)):
            break
        out.append(w)
    return " ".join(out).strip(" .,'")


def _unknown_name(book, question: str) -> str | None:
    """The party the owner named, if it isn't one we know (so a look-alike isn't used instead)."""
    from app.ledger import book as L
    whole = re.sub(r"(?<=[\w.]) *& *(?=\w)", f"{_JOIN}&{_JOIN}", question)
    whole = re.sub(r"(?<=[\w.]) (and|aur|n) (?=(?:sons?|co|company|brothers|bros|daughters?)\b)", rf"{_JOIN}\1{_JOIN}", whole, flags=re.IGNORECASE)
    for rx in (_OBJECT, _SUBJECT, _VERB_OBJECT):
        for m in rx.finditer(whole):
            name = _said_name(m.group(1)).replace(_JOIN, " ")
            if len(name) < 2:
                continue
            if not re.search(rf"\b(?:{L._BUSINESS})$", name, re.IGNORECASE) and (
                    L.items_in_text(book, name) or L.expense_category(name) != L.OTHER_EXPENSE):
                continue
            if re.fullmatch(r"light|water|pani|paani", name, re.IGNORECASE) and re.search(rf"\b{name}\s+(?:ka\s+|ke\s+)?bill\b", whole, re.IGNORECASE):
                continue                                   # "light bill 2418 bhara": a bill, not somebody called Light
            try:
                L.find_party(book, name)
            except L.LedgerError as exc:
                if not str(exc).startswith("Which ") and not L.parties_in_text(book, name):
                    return name
    return None


class _Ask(Exception):
    """Stop: this message can't safely become an entry. Carries the reply to show instead."""
    def __init__(self, text: str):
        self.text = text


_ENTRY_ACTIONS = ("payment_in", "payment_out", "expense", "cash_sale", "sell_goods", "receive_goods", "opening_due",
                  "sales_return", "purchase_return", "stock_loss", "own_use", "owner_in")
_NOT_HAPPENED = {
    "negative": "You said this hasn't happened, so I haven't made an entry.",
    "plan": "That sounds like something still to come, so I haven't made an entry. Tell me once it's done.",
    "wrong": "If a saved entry is wrong, cancel it first: say **Cancel E0003** with its number from Records → Entries, then "
             "tell me the right one. I haven't made an entry.",
    "unpaid": "A bill that isn't paid yet isn't an expense entry. When you pay it, tell me, for example **Paid ₹2,000 "
              "electricity bill**. Nothing has been recorded.",
}


_TWO_THINGS = re.compile(r"\b(?:paid|gave|received|collected)\b[^.?]*?\d[\d,.]*\s+(?:(?:by|in|from|to)\s+\w+\s+){0,2}(?:and|aur|&)\s+(?:then\s+)?"
                         r"(?:sold|bought|took|returned|bech\w*|le\s+ga\w+)\b", re.IGNORECASE)


def _check_before_slip(book, args: dict, question: str, no_names: str, kind: str, parties, items) -> None:
    """The last check before any slip: it happened, it is one entry, and every number has a place."""
    from app.ledger import book as L
    action = args.get("action")
    if action not in _ENTRY_ACTIONS:
        return
    if kind == "unpaid" and action != "expense":
        kind = "happened"
    if kind == "plan" and action == "opening_due" and re.search(r"\b(?:dena|dene|lena|lene)\b", question, re.IGNORECASE):
        kind = "happened"                                # "Ramesh se 8000 lene hain" is what he owes, not a plan
    if kind == "question":
        who = next(iter(parties), None)
        extra = ""
        if who is not None:
            bal = L.party_balance(book, who)
            extra = (f" Your book shows **{who.name}** owes you **{bal['owes_you']['display']}**." if who.kind == "customer"
                     else f" Your book shows you owe **{who.name}** **{bal['you_owe']['display']}**.")
        raise _Ask("That's a question, so I haven't made an entry." + extra
                   + " Records → Entries lists everything you have saved.")
    if kind != "happened":
        raise _Ask(_NOT_HAPPENED[kind])
    if _TWO_THINGS.search(question):                     # "paid 10 and sold 1 pack at 10": the two figures being equal hides one
        raise _Ask("That's two entries in one message. Please tell me one at a time, so each one is saved correctly. "
                   "Nothing has been recorded yet.")
    for _, _, group in L.party_mentions(book, question):
        for k in ("customer", "supplier"):
            same = [p for p in group if p.kind == k]
            if len(same) > 1:
                raise _Ask(f"Which one do you mean: {' or '.join(p.name for p in same)}? Please say the full name. "
                           "Nothing has been recorded yet.")
    for k in ("customer", "supplier"):
        same = [p.name for p in parties if p.kind == k]
        if len(same) > 1:
            raise _Ask(f"You named {' and '.join(same)}. Please tell me one entry at a time, so each one is saved "
                       "correctly. Nothing has been recorded yet.")
    if action in ("sell_goods", "receive_goods", "cash_sale", "sales_return", "purchase_return", "stock_loss", "own_use") \
            and args.get("item"):
        if (other := wrong_kind(book, no_names)):
            raise _Ask(other)
        for _, _, group in L.item_mentions(book, no_names):
            if len(group) > 1:
                raise _Ask(f"Which item do you mean: {' or '.join(i.name for i in group)}? Nothing has been recorded yet.")
        if len(items) > 1:
            raise _Ask(f"You named {' and '.join(i.name for i in items)}. Please tell me one item at a time, so your stock "
                       "stays right. Nothing has been recorded yet.")
    used = [args.get(k) for k in ("amount", "quantity", "rate", "total")]
    left = reading.leftover_numbers(question, used)
    if args.get("quantity") and args.get("rate"):        # "5 bags at 2100, total 10500"
        worth = Decimal(str(args["quantity"])) * Decimal(str(args["rate"]))
        left = [n for n in left if n != worth]
    if left:
        raise _Ask(_about_leftover(args, left[0], question))


def _many(unit: str, q: Any) -> str:
    """"2 tin" -> "2 tins"; units that don't change (kg, pcs) stay."""
    return unit + ("es" if unit.endswith("x") else "s") if q != 1 and unit in ("bag", "tin", "box", "carton", "packet", "crate", "tray", "bottle", "piece", "sack", "case") else unit


def _about_leftover(args: dict, n: Decimal, question: str) -> str:
    shown = inr(n).removesuffix(".00")
    q, item, who = args.get("quantity"), args.get("item"), args.get("party")
    if args["action"] == "cash_sale" and not item:
        return ("I see more than one amount. If part was cash and part UPI, please tell me each one separately, for example "
                f"**Sold ₹5,000 cash** and then **Sold {shown} by UPI**. Nothing has been recorded yet.")
    if args["action"] in ("sales_return", "purchase_return") and q and item and not args.get("rate"):
        what = f"{q:g} {_many(args['unit'], q)} of {item}" if args.get("unit") else f"{q:g} {item}"
        said = f"{who or 'Customer'} returned {what}" if args["action"] == "sales_return" else f"Returned {what} to {who}"
        return (f"Is {shown} the price for each, or the total? Please say it like **{said} at {shown} each** or **{said} "
                f"for {shown}**. Nothing has been recorded yet.")
    if q and item and args.get("rate"):
        if n < Decimal(str(q)) * Decimal(str(args["rate"])) and who:
            return (f"I also see {shown}. If that's a part payment, please record the sale first, then **Received {shown} "
                    f"from {who}**. Nothing has been recorded yet.")
    elif q and item:
        verb = "Sold" if args["action"] != "receive_goods" else "Received"
        what = f"{q:g} {_many(args['unit'], q)} of {item}" if args.get("unit") else f"{q:g} {item}"
        return (f"Is {shown} the price for each, or the total? Please say it like **{verb} {what} at {shown} each** or "
                f"**{verb} {what} for {shown}**. Nothing has been recorded yet.")
    return (f"I also see {shown.removeprefix('₹')} in your message and I'm not sure what it's for. Please tell me one entry at a "
            "time, so each one is saved correctly. Nothing has been recorded yet.")


# Kinds of oil, dal, rice and flour: "mustard oil" is never the shop's "Sunflower oil", wherever it is said.
_KINDS = re.compile(r"\b(mustard|sarson|sarso|groundnut|peanut|moongfali|mungfali|coconut|nariyal|palm|soya(?:bean)?|olive|sunflower|til|sesame|"
                    r"moong|mung|masoor|masur|chana|channa|urad|udad|rajma|toor|tur|arhar|kolam|sona masoori|masoori|brown|poha|sella|"
                    r"basmati|besan|maida|sooji|suji|ragi|jowar|bajra|makka|maize|jaggery|gud)\s+$", re.IGNORECASE)


def wrong_kind(book, no_names: str) -> str | None:
    from app.ledger import book as L
    for a, b, group in L.item_mentions(book, no_names):
        m = _KINDS.search(no_names[:a])
        if m and all(m.group(1).lower() not in " ".join([i.name.lower(), *i.aliases]) for i in group):
            named = f"{m.group(1).lower()} {no_names[a:b].lower()}"
            return (f"I couldn't find an item called “{named}”. {L._item_list(book)} If {named} is new, say "
                    f"**Add item {named.title()}, {group[0].unit}, 0 in stock**. Nothing has been recorded.")
    return None


def other_item(book, no_names: str, after: int) -> str | None:
    """"2 tins mustard oil" isn't Sunflower oil: a word we don't know before the item name."""
    from app.ledger import book as L
    t = no_names.lower()
    spot = next(((a, b, g) for a, b, g in L.item_mentions(book, no_names) if a >= after), None)
    if not spot:
        return None
    between = re.sub(rf"\b({UNITS}|of|the|new|more|fresh|loose|wala|wale|wali|ka|ki|ke|sold|received|bought|purchased|"
                     r"arrived|came|in|good|best|quality|packed|returned|damaged|expired|broken|spoil(?:ed|t)|rotten|leaked|"
                     r"lost|stolen|missing)\b", " ", t[after:spot[0]])
    known = " ".join([spot[2][0].name.lower(), *spot[2][0].aliases])
    odd = [w for w in re.findall(r"[a-z]{3,}", between) if w not in known]
    if not odd or not re.fullmatch(r"[\sa-z]*", between) or t[spot[0]:spot[1]] == spot[2][0].name.lower():
        return None
    named = f"{' '.join(odd)} {t[spot[0]:spot[1]]}"
    return (f"I couldn't find an item called “{named}”. {L._item_list(book)} If {named} is new, say "
            f"**Add item {named.title()}, {spot[2][0].unit}, 0 in stock**. Nothing has been recorded.")


def ledger_reply(provider, question: str, original: str, shield: Shield) -> Reply | None:
    """Answer a stock/payment question, or None if it isn't one. An entry slip is only
    prepared when the whole message is accounted for; otherwise the reply asks."""
    calls: list[dict[str, Any]] = []
    try:
        r = _ledger_reply(provider, question, original, calls, shield)
    except _Ask as stop:
        provider.tools.pending = None
        r = Reply(stop.text, calls)
    if r is not None:
        r.text = shield.open(r.text)
    return r


_N = r"(?:₹\s*|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:rs|rupees|/-)?"


def _plain_price(text: str) -> str:
    """"at 7500 total" and "7500 altogether" are for the lot; "for 1500 apiece" and "each for 1500" are for each."""
    text = re.sub(rf"(?:\b(?:at|for)\s+|@\s*)?{_N}\s+(?:in\s+total|total|in\s+all|for\s+all|for\s+the\s+lot|altogether|all\s+together|kul)\b(?!\s*(?:sales?|cash|bikri|stock))", r"for ₹\1", text, flags=re.IGNORECASE)
    text = re.sub(rf"\beach\s+(?:for|at|@)\s*{_N}", r"at ₹\1 each", text, flags=re.IGNORECASE)
    text = re.sub(r"^(\s*(?:i\s+|we\s+)?(?:sold|made|got)(?:\s+(?:for|worth))?)\s+(\d[\d,]*(?:\.\d+)?)\s+((?:in\s+|by\s+|on\s+|via\s+)?(?:cash|upi|card))(?=\s*[.!]?\s*(?:$|today\b|on\b))", r"\1 ₹\2 \3", text, flags=re.IGNORECASE)      # "sold 5000 cash"
    return re.sub(rf"(?:\b(?:at|for)\s+|@\s*)?{_N}\s+(?:only\s+each|a\s?piece|per\s+(?:piece|pc|pcs)|every\s+(?:{UNITS})|rate)\b(?!\s*(?:of|is|hai))", r"at ₹\1 each", text, flags=re.IGNORECASE)


_YEAR_SAID = re.compile(rf"(?:{reading._MON})\W{{0,3}}(?:\d{{1,2}}\W{{1,3}})?20\d\d\b|\d[./-]\d{{1,2}}[./-]\d|['’]\d\d\b|\b20\d\d-\d", re.IGNORECASE)


def _sort_of(book, t: str) -> list:
    """"How much oil is left?" in a shop with three oils: all three."""
    for w in re.findall(r"[a-z]{3,}", t):
        w = w[:-1] if w.endswith("s") and len(w) > 4 else w
        if w in ("stock", "left", "much", "many", "pack", "loose", "what", "have", "item", "kg", "how", "the", "are", "available", "remaining", "good", "fabric", "cloth", "kapda", "total"):
            continue
        hits = [i for i in book.items if re.search(rf"\b{re.escape(w)}s?\b", i.name.lower())]
        if hits:
            return hits
    return []


def dues_of(run, name: str, calls: list) -> Reply:
    """What one customer or supplier owes, bill by bill."""
    out = run("get_balances", {"party": name})
    if "error" in out:
        return Reply(out["error"], calls)
    key = "owes_you" if "owes_you" in out else "you_owe"
    total = out[key]["display"]
    if not out["open_invoices"]:
        held = out.get("advance")
        return Reply(f"**{name}** has nothing outstanding." + (f" An advance of **{held['display']}** is still with {'them' if out.get('kind') == 'supplier' else 'you'}." if held else ""), calls)
    head = (f"**{name}** owes you **{total}**:" if key == "owes_you"
            else f"You owe **{name}** **{total}**:")
    rows = [f"- {r['invoice']} ({date.fromisoformat(r['date']):%d %b}): {r['outstanding']['display']} "
            f"of {r['amount']['display']}, due {date.fromisoformat(r['due']):%d %b}"
            + (f" · {r['days_overdue']} day{'' if r['days_overdue'] == 1 else 's'} overdue" if r["days_overdue"] else "")
            for r in out["open_invoices"]]
    return Reply("\n".join([head] + rows), calls)


def _only_kind(book, t: str) -> list:
    hits = _sort_of(book, t)
    from app.chat.item_facts import SUPPLIER
    return hits if len(hits) == 1 or SUPPLIER.search(t) else []


_ADVANCE = re.compile(r"\b(?:advance|peshgi|bayana)\b", re.IGNORECASE)
_MINE = re.compile(r"\b(?:own\s+money|my\s+(?:own\s+)?(?:money|pocket|savings)|owner(?:'s)?\s+(?:money|added|put|contribut\w*)|apn[aei]\s+(?:paise|paisa|jeb|taraf|₹|rs|\d)|capital\s+(?:added|introduced)|apne\s+\d)", re.IGNORECASE)
_INTO = re.compile(r"\b(?:put|added|add|invested|introduced|contribut\w*|brought|daal\w*|dale|lagay\w*|lagaa?ye|jama)\b", re.IGNORECASE)


def _ahead(book, question: str, typed: str, parties, unknown, items, asking, when, slip) -> Reply | None:
    """"Mehta gave 7,500 advance" and "I put 15,000 of my own money into the shop"."""
    from app.ledger import book as L
    both = f"{typed} {question}"
    nums = reading.numbers_in(question)
    if asking or len(nums) != 1 or items or re.search(r"\b(?:how|what|who|which|kitn[aei]|kya|did|salary|staff|helper)\b", both, re.IGNORECASE):
        return None
    method = L.payment_method(both, default="") or None
    if _ADVANCE.search(both) and (parties or unknown) and not re.search(r"\b(?:nahi|not|no|will|return\w*|wapas|adjust\w*|chahiye|wants?|maang\w*)\b", both, re.IGNORECASE):
        who = parties[0] if parties else None
        out = who.kind == "supplier" if who else bool(re.search(r"\b(?:i|we|maine|humne)\b.*\b(?:paid|gave|diya)\b|\bpaid\b.*\bto\b", both, re.IGNORECASE))
        return slip({"action": "payment_out" if out else "payment_in", "party": who.name if who else unknown, "amount": float(nums[0]),
                     "advance": True, "date": when, **({"method": method} if method else {})})
    if _MINE.search(both) and _INTO.search(both) and not parties and not re.search(r"\b(?:sold|sale|bikri|expense|kharch\w*|ghar|home|withdr\w*|took|nikal\w*)\b", both, re.IGNORECASE):
        return slip({"action": "owner_in", "amount": float(nums[0]), "method": method or "cash", "date": when})
    return None


def _ledger_reply(provider, question: str, original: str, calls: list[dict[str, Any]], shield: Shield) -> Reply | None:
    from app.chat.hinglish import transliterate
    from app.ledger import book as L

    book = shield.book                                   # names swapped for stand-ins; cancelled entries left out
    nameless = lambda x: careful._cut_names(x, [n for p in L.parties_in_text(shield.book, x) for n in (p.name, p.name.split()[0])], "Qzname")  # noqa: E731
    kind = reading.event_kind(nameless(transliterate(original)), nameless(question))
    named_day, question = reading.find_date(question)
    when = named_day.isoformat() if named_day else None
    question = _plain_price(question)
    t = question.lower()
    parties = L.parties_in_text(book, question)
    unknown = _unknown_name(book, question)
    if unknown:   # "Gupta Traders" must not turn into "Gupta Kirana"
        parties = [p for p in parties if p.name.lower() in t]
    no_names = question
    for a, b, _ in reversed(L.party_mentions(book, question)):
        name_at = next((p for p in parties if t[a:].startswith(p.name.lower())), None)
        if name_at:                               # "Shree Sugar Co" doesn't mention the item Sugar
            no_names = no_names[:a] + " " * len(name_at.name) + no_names[a + len(name_at.name):]
    if unknown and unknown in no_names:
        no_names = no_names.replace(unknown, " " * len(unknown))
    items = L.items_in_text(book, no_names)
    money = _money(question)

    typed = transliterate(original)

    def run(name: str, args: dict) -> dict:
        if name != "prepare_entry" or args.get("action") not in _ENTRY_ACTIONS:
            return provider._run(name, shield.open(args), calls)
        _check_before_slip(book, args, question, no_names, kind, parties, items)
        ask = careful.doubt(book, args, typed, question, parties, items, bool(when), bool(_YEAR_SAID.search(typed)))
        if ask:
            raise _Ask(ask)
        out = provider._run(name, shield.open(args), calls)
        if (p := provider.tools.pending) is not None and "error" not in out:
            known = [x for q in parties for x in (q.name, *q.name.split())] + [x for i in items for x in (i.name, *i.aliases)] + list(shield.names)
            words = careful.unused(typed, known, " ".join([*p.lines, *(str(v) for v in args.values())]))
            if (other := careful.other_name(book, question, words, parties, items, bool(args.get("item")))):
                raise _Ask(other)
            if args["action"] == "receive_goods" and re.search(r"\b(?:paid|cash|upi|cheque|neft|gpay|phonepe|paytm|nakad)\b", typed, re.IGNORECASE) and args.get("party") and (p.data.get("rate") or p.data.get("total")):
                p.lines.append(f"This saves the bill as unpaid. After Confirm, tell me the payment: Paid (amount) to {args['party']}")
                out["summary"] = p.lines
            if (far := careful.odd_price(book, p)):
                p.lines.append(far)
                out["summary"] = p.lines
            if words:                                     # said, but not on the slip: the owner sees it before Confirm
                p.lines.append(f"Not used from your message: {', '.join(words)}")
                out["summary"] = p.lines
        return out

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

    # ---- a customer's phone number: only what the owner saved, and never an address --------
    if parties and not re.search(r"\d|\b(add|save|new|naya|change|update|bill|recharge|paid|sold|due|dues|remind\w*)\b", t) \
            and re.search(r"\b(phone|mobile|contact|address|pata)\b", t):
        who = parties[0]
        return Reply((f"**{who.name}**: {who.phone}, as saved in your book." if who.phone else f"No phone number is saved for **{who.name}**.")
                     + " I only know what you've added yourself: a name and a phone number, never an address.", calls)

    if not HYPOTHETICAL.search(question):
        from app.chat import item_facts
        if (done := item_facts.reply(book, f"{typed}" if typed == question else f"{typed} {question}", items or _only_kind(book, t), run, calls)):
            return done
    if re.search(r"\b(?:advance|peshgi|bayana)\b", typed, re.IGNORECASE) and (asking or re.search(r"\b(?:list|show|dikhao|batao|kitn[aei]|kis\w*)\b", typed, re.IGNORECASE)) and not reading.numbers_in(question):
        rows = [r for r in run("get_advances", {})["advances"] if not parties or r["party"] in {shield.open(p.name) for p in parties} | {p.name for p in parties}]
        if not rows:
            return Reply("No advance is held " + (f"for {' and '.join(p.name for p in parties)} " if parties else "") + "right now.", calls)
        return Reply("\n".join(["Advances not yet used against a bill:", *[f"- **{r['party']}**: {r['amount']['display']}, {'paid by them to you' if r['kind'] == 'customer' else 'paid by you to them'}" for r in rows]]), calls)
    if _MINE.search(typed) and _INTO.search(typed) and not reading.numbers_in(question) and re.search(r"\b(?:how\s+much|kitn[aei])\b", typed, re.IGNORECASE):
        return Reply(f"Your own money put into the shop so far: **{run('get_advances', {})['owner_put_in']['display']}**\nFrom entries saved in your book.", calls)
    # ---- money before there is a bill for it, and the owner's own money ------------------------
    if (done := _ahead(book, question, typed, parties, unknown, items, asking, when, _slip)):
        return done

    # ---- how much in December, on 22 Dec, in the last 30 days -------------------------------
    if not HYPOTHETICAL.search(question):
        from app.chat import asks
        from app.chat.hinglish import normalise
        if (done := asks.answer(provider, book, question, typed, lambda x: _unknown_name(book, normalise(x)), lambda x: L.items_in_text(book, x), run, calls)):
            return done
        from app.chat.period_rules import period_reply
        done = period_reply(book, question, original, lambda x: L.parties_in_text(book, x), lambda x: _unknown_name(book, normalise(x)),
                            lambda x: L.items_in_text(book, normalise(x)), run, bool(provider.tools.store.transactions), calls)
        if done:
            return done

    # ---- corrections: "cancel E0003", "undo the last entry", "galti ho gayi, last entry hatao" ------
    ent = re.search(r"\b(e\d{1,5})\b", t)
    last_word = re.search(r"^\s*undo\s*(that|it|this)?\s*[.!]*\s*$|\b(last|pichli|pichhli|previous|aakhri|akhri) (entry|one|wali|sale|bikri|payment|expense|kharcha|return)\b|\blast entry\b", t)
    if re.search(r"\b(cancel|undo|reverse|delete|remove|hatao|hata do|mita do|galat|galti|wrong|mistake)\b", t) \
            and (ent or last_word):
        if asking:
            return Reply("Yes. Say **Cancel E0003** (use the entry number from Records → Entries) or **Undo the "
                         "last entry**. I'll show what changes before anything is saved, and the old entry stays "
                         "in your records, marked as cancelled.", calls)
        which = {"sale": ("sell_goods", "cash_sale"), "bikri": ("sell_goods", "cash_sale"), "payment": ("payment_in", "payment_out"),
                 "expense": ("expense",), "kharcha": ("expense",),
                 "return": ("sales_return", "purchase_return")}.get(last_word.group(3) or "" if last_word and not ent else "")
        if which:
            gone = L.reversed_by(book)
            hit = next((e for e in reversed(book.log) if e.action in which and e.id not in gone), None)
            if hit is None:
                return Reply("There's no entry to cancel yet.", calls)
            return _slip({"action": "correction", "entry": hit.id, "reason": ""})
        return _slip({"action": "correction", "entry": ent.group(1).upper() if ent else "",
                      "reason": ""})

    # ---- a new item with its stock in hand: "Add item Sugar, 50 kg bags, 14 in stock, reorder at 10" ----
    newi = re.search(r"\badd\s+(.+?)\s+as\s+(?:a\s+)?new\s+item\b(.*)$", question, re.IGNORECASE) or \
        re.search(r"\b(?:add|new|naya|nayi|nya)\b.{0,10}?\bitem\b[\s:,-]*(.*)$", question, re.IGNORECASE)
    if newi and not asking and money is None:
        rest = re.sub(rf"\b(?:unit|counted\s+in)\s*:?\s+(?=(?:{UNITS})\b)", "", " ".join(g for g in newi.groups() if g), flags=re.IGNORECASE)      # "unit packs"
        # "Add item Tissue roll, pieces, 36 in stock": a unit on its own after the comma, so all before it is the name
        whole = re.match(rf"\s*([A-Za-z][^,]*?)\s*,(\s*(?:{UNITS})\s*(?:,.*)?)$", rest, re.IGNORECASE)
        # "Add item Milk 500 ml, packs, 40 in stock": before the first comma is the name, size and all
        sized = whole or re.match(r"\s*([A-Za-z][^,]*\d+(?:\.\d+)?\s*(?:kgs?|gms?|g|ml|l|ltrs?|litres?|pages|pcs)?)\s*,(.*)$", rest, re.IGNORECASE)
        if sized and not whole and re.search(rf"\b(?:{UNITS.replace('|grams?|gms?|g|ml', '').replace('kgs?|', '').replace('litres?|', '')})\b", sized.group(1), re.IGNORECASE):
            sized = None
        if sized:
            rest = sized.group(2)
        units = UNITS.replace("|grams?|gms?|g|ml", "")
        note_m = re.search(r"(\d+(?:\.\d+)?\s*(?:kg|kgs|g|gm|gms|grams?|l|litres?|liters?|ml))\s*(?:each\s+)?"
                           rf"(?=(?:\d+(?:\.\d+)?\s*)?({units})\b)", rest, re.IGNORECASE)      # "10 kg bags", "10 kg 5 bags"
        unit_note = f"{note_m.group(1).replace('kgs', 'kg')} each" if note_m else ""
        scan = rest[:note_m.start()] + " " * (note_m.end() - note_m.start()) + rest[note_m.end():] if note_m else rest
        name = re.split(rf"[,:;(]|\s+-\s+|\s\d|\s(?:{units})\b|\s(?:hai|hain)\b", " " + scan.strip(), maxsplit=1,
                        flags=re.IGNORECASE)[0].strip()
        if sized:
            name = sized.group(1).strip()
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
    if newp and not asking and money is None and not re.search(r"\b(sold|bought|received|paid)\b", t[:newp.start()]):
        new_kind = "supplier" if newp.group(2).lower() in ("supplier", "vendor") else "customer"
        rest = newp.group(3)
        ph = re.search(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}", rest)
        name = re.split(r",|\bphone\b|\bmobile\b|\b(?:no\.?|number)(?=\s*(?:hai\s*)?$|\s*[+\d][\d\s-]{5,})", rest[:ph.start()] if ph else rest,
                        flags=re.IGNORECASE)[0].strip(" .:-")
        if not name:
            return Reply(f"What's the new {new_kind}'s name? For example **Add {new_kind} Ramesh Kumar 98765 43210**.",
                         calls, confident=False)
        if len(re.findall(r"\d", name)) > 4 or not re.search(r"[A-Za-z]{2}", name) or re.fullmatch(r"(jodna|jodo|add|banana|banao|karna|karo|daalna|dalna)( (hai|he|do|dijiye))?", name, re.IGNORECASE):
            return Reply(f"What's the new {new_kind}'s name? For example **Add {new_kind} Ramesh Kumar 98765 43210**. "
                         "A mobile number needs 10 digits.", calls, confident=False)
        return _slip({"action": "add_party", "party": name, "kind": new_kind, "phone": ph.group(0) if ph else ""})

    # ---- returns, damaged goods, home use -------------------------------------------------------
    if not asking and reading.numbers_in(question) and not re.match(r"\s*(how|what|show|tell|kitn|kya|which|did|do|have)\b", t):
        done = adjustment_reply(book, question, no_names, parties, unknown, items, when, _slip, _Ask)
        if done is not None:
            return done

    # ---- money owed from before: "Ramesh owes me 8,000", "I owe Patel Traders 12,000",
    #      "Add ₹8,000 old dues for Ramesh", "Patel ka 12000 dena hai", "Ramesh se 8000 lene hain" ----
    claim = OWES_CLAIM.match(question)
    i_owe = re.match(r"^\s*(?:i|we)\s+owe\s+(.+?)\s+(?:₹|rs\.?\s*)?\d", question, re.IGNORECASE)
    hi_due = re.search(r"^\s*(.+?)\s+(ka|ke|ki|se)\s+(?:₹|rs\.?\s*)?(\d[\d,]*)\s*(?:rupaye|rs)?\s*"
                       r"(dena|dene|lena|lene)\s*(hai|hain|baki|baaki)?\b", question, re.IGNORECASE)
    old_word = re.search(r"\b(old dues|old balance|opening balance|from before|purana|purane|pichla|pichhla|"
                         r"baki|baaki|udhaar|udhar)\b", t)
    pay_verb = re.search(r"\b(paid|received|got|collected|gave|sent|transferred|diye|diya|mile|mila)\b", t)
    if not asking and (claim or i_owe or hi_due or (old_word and not pay_verb and (money is not None or PLAIN_NUMBER.search(question)))):
        if claim or i_owe:
            m = claim or i_owe
            name, direction = m.group(1).strip(), "owes_you" if claim else "you_owe"
            num = _num_after(m.end(1))
        elif hi_due:
            name = hi_due.group(1).strip()
            direction = "you_owe" if hi_due.group(4).lower().startswith("de") else "owes_you"
            num = Decimal(hi_due.group(3).replace(",", ""))
        else:
            direction = "you_owe" if re.search(r"\b(i owe|we owe|to pay|dena|supplier)\b", t) or (
                parties and all(p.kind == "supplier" for p in parties)) else "owes_you"
            fm = re.search(r"\b(?:for|from|of|to|with)\s+(?:supplier\s+|customer\s+)?(?!before\b)([A-Za-z][\w&.'-]*(?:\s+(?!old\b|dues\b|balance\b)"
                           r"[A-Za-z][\w&.'-]*){0,3})", question)
            name = fm.group(1).strip() if fm else (parties[0].name if parties else "")
            num = _num_after(0)
        if num is None:
            return Reply(f"How much {'does ' + name + ' owe you' if direction == 'owes_you' else 'do you owe ' + name}?",
                         calls, confident=False)
        if not name:
            return Reply("Who owes the money? For example **Ramesh owes me ₹8,000 from before**.", calls, confident=False)
        if items and any(m.group(2) and Decimal(m.group(1).replace(",", "")) == num for m in QTY.finditer(question)):
            # "Sharma ko 2 bori cheeni di, ab kitna baaki": the 2 is bags, not ₹2 of old dues
            return Reply("That's goods and a balance in one message. Please tell me one at a time, so each one is saved "
                         "correctly. Nothing has been recorded yet.", calls, confident=False)
        known = next((p for p in parties if p.kind == ("customer" if direction == "owes_you" else "supplier")), None)
        before = re.search(r"\b(old|opening|before|purana|purane|pichla|pichhla|pehle|add)\b", t) or re.search(r"\b(purana|purane|pichla|pichhla|pehle)\b", typed, re.IGNORECASE)
        if known and not before and L._owed(book, known) > 0:
            # already in the book with dues: check first instead of adding to them
            side = "owes_you" if direction == "owes_you" else "you_owe"
            out = run("get_balances", {"party": known.name})
            owed = Decimal(out[side]["value"])
            head = (f"Your book shows **{known.name}** owes you **{out[side]['display']}**" if side == "owes_you"
                    else f"Your book shows you owe **{known.name}** **{out[side]['display']}**")
            if num == owed:
                return Reply(head + ", which matches what you said.", calls)
            if side == "you_owe":
                return Reply(head + f", not {inr(num)}. I haven't changed anything. If a purchase or payment is missing, "
                             f"tell me what happened (for example **Paid ₹5,000 to {known.name}**). If it's money from "
                             f"before you started, say **Add {inr(num)} old dues to supplier {known.name}**.", calls)
            return Reply(head + f", not {inr(num)}. I haven't changed anything. If a sale or payment is missing, "
                         f"tell me what happened (for example **Received ₹5,000 from {known.name}**). If it's money "
                         f"from before you started, say **Add {inr(num)} old dues for {known.name}**.", calls)
        return _slip({"action": "opening_due", "party": known.name if known else name, "amount": float(num),
                      "direction": direction, "date": when})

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
    goods_in_words = r"\b(received|receive|arrived|delivered by|delivery from|came in|got|purchased|purchase|bought|stock in|inward)\b"
    unit_given = any(m.group(2) for m in QTY.finditer(question))
    if hypo:
        if money is not None:
            return None          # "can I afford to pay ₹50,000": the what-if tool answers this
        if items and unit_given and re.search(r"\b(sell|sold|selling|bech\w*)\b", t):
            out = run("get_stock", {"item": items[0].name})
            return Reply("That's a what-if, so I haven't made an entry. "
                         f"**{out['item']}**: {out['quantity']} {out['unit']} in stock now. To see what it does to your cash, "
                         "add the total, for example **What if I sell goods for ₹10,000 next week?**", calls)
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
    is_question = kind == "question" or "?" in question or re.match(r"\s*(how|what|show|tell|kitn|kya|which|did|do|have)\b", t)
    has_figure = bool(reading.numbers_in(question))
    invoice_m = re.search(r"\b(?:INV|BILL|OB\d*|BAL\d*)-[\w-]*\w", question, re.IGNORECASE)
    invoice = invoice_m.group(0).upper() if invoice_m else None

    # ---- shop expenses: "Paid ₹2,000 electricity bill", "Rent 15000 diya" -----------------
    cat = L.expense_category(t)
    if unknown and L.expense_category(t.replace(unknown.lower(), " ")) == L.OTHER_EXPENSE:
        cat = L.OTHER_EXPENSE                      # "Patel Electricals" is a name, not an electricity bill
    spend_verb = re.search(r"\b(spent|spend|expenses?|kharch\w*|paid|pay|gave|diya|diye|bill|bhara)\b", t)
    short = re.fullmatch(r"\s*[a-z][a-z ]{2,30}?\s+(?:₹|rs\.?\s*)?\d[\d,]*(?:\.\d+)?\s*(?:rs|rupees|rupaye)?\s*[.!]*\s*", t)
    if not hypo and not is_question and not (items and (unit_given or cat == L.OTHER_EXPENSE)) \
            and not RATE.search(question) and not parties and (not unknown or cat != L.OTHER_EXPENSE) \
            and (spend_verb or (short and cat not in (L.OTHER_EXPENSE, "Taxes, licences & fees"))) and (cat != L.OTHER_EXPENSE or re.search(r"\b(spent|expenses?|kharch\w*)\b", t)) \
            and not re.search(r"\b(stock|maal|goods)\b(?! lane)", t):
        amount = money
        if amount is None and (cat != L.OTHER_EXPENSE or re.search(r"\b(spent|kharch\w*)\b", t)):
            nums = [Decimal(n.replace(",", "")) for n in PLAIN_NUMBER.findall(question)]
            amount = max(nums) if nums else None
        if amount is not None:
            out = run("prepare_entry", {"action": "expense", "amount": float(amount), "category": cat,
                                        "method": L.payment_method(t), "date": when})
            return Reply(_confirm_text(out) if "error" not in out else out["error"], calls)
        if cat != L.OTHER_EXPENSE:
            return Reply(f"How much was the {cat.lower()} expense? For example **Paid ₹2,000 electricity bill**.",
                         calls, confident=False)

    # ---- counter sales without items: "Today's cash sales ₹8,500", "aaj 8500 ki bikri" ---------
    if not hypo and not is_question and not items and not unit_given and not unknown and \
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
    # ---- payments: who gave money to whom ------------------------------------------------------
    pay_words = r"\b(paid|pays|pay|payment|gave|sent|transferred|deposited)\b"   # "received 5,000" could be goods, so that asks
    took_in = r"\b(received|got|collected|came in|deposited|paid (me|us)|payment from|from)\b"
    by_us = re.search(r"\b(was|were) paid\b|\b(i|we)\s+(have\s+)?(paid|gave|sent|transferred)\b|\b(paid|gave|sent|transferred|payment)\b(?!\s+(by|me|us|from)\b)"
                      r"[^.]{0,30}?\bto\b(?!\s+(me|us)\b)", t)
    first = L.party_mentions(book, question)
    verb = re.search(pay_words + r"|\b(received|got|collected)\b", t)
    subject = None                                  # the party who did it: "Sharma paid", "Patel received"
    if first and verb and first[0][0] < verb.start() and not re.search(
            r"\b(from|to|by|se|ko)\s+$", t[:first[0][0]]) and any(p in parties for p in first[0][2]):
        subject = next(p for p in first[0][2] if p in parties)
    paid_name = first and verb and first[0][0] >= verb.end() and verb.group(0) in ("paid", "gave", "sent", "transferred") and \
        re.fullmatch(r"\s*", t[verb.end():first[0][0]])                   # "paid Sharma 5000"
    amount = money
    if amount is None and re.search(pay_words, t) and not re.search(r"\b(received|got)\b", t):
        nums = reading.numbers_in(question)
        amount = nums[0] if nums else None
    if amount is None and subject and subject.kind == "supplier" and not items and not unit_given and \
            re.search(r"\breceived\b", t) and has_figure:      # "Patel received 5000"
        amount = reading.numbers_in(question)[0]
    said_how = L.payment_method(t, default="") or None
    if not hypo and kind == "happened" and money is not None and items and not unit_given and not goods_with_price \
            and re.search(goods_in_words, t) and any(p.kind == "supplier" for p in parties):
        return Reply(f"How many {items[0].unit} of {items[0].name}?", calls, confident=False)      # "₹1,500 ki cheeni aayi"
    if not hypo and amount is not None and not goods_with_price and not unit_given \
            and (parties or unknown or money is not None) and (subject or re.search(pay_words + "|" + took_in, t)):
        got = re.search(r"\b(received|got|collected)\b", t)
        if subject and by_us and len(parties) > 1:       # "Sharma paid 5000 to Patel": not our entry to guess
            raise _Ask(f"You named {' and '.join(p.name for p in parties)}. Please tell me one entry at a time, so each one "
                       "is saved correctly. Nothing has been recorded yet.")
        if re.search(r"\bpaid by\b", t):
            direction = "payment_in"
        elif by_us or paid_name or (subject and got):   # "Patel received 5000": we paid them
            direction = "payment_out"
        elif subject or re.search(took_in, t) or (unknown and t.lstrip().startswith(unknown.lower())):
            direction = "payment_in"
        else:
            direction = "payment_out"
        want = "customer" if direction == "payment_in" else "supplier"
        who = next((p for p in parties if p.kind == want), parties[0] if parties else None)
        return _slip({"action": direction, "party": who.name if who else (unknown or ""), "amount": float(amount),
                      "date": when, **({"invoice": invoice} if invoice else {}), **({"method": said_how} if said_how else {})})

    # ---- goods in and out ------------------------------------------------------------------
    rate_m = RATE.search(question)
    rate = _fig(rate_m)
    rest = question[:rate_m.start()] + " " * (rate_m.end() - rate_m.start()) + question[rate_m.end():] if rate_m else question
    total_m = TOTAL.search(rest)
    total = _fig(total_m) if rate is None else None
    if total_m:
        rest = rest[:total_m.start()] + " " * (total_m.end() - total_m.start()) + rest[total_m.end():]
    counts = [m for m in QTY.finditer(rest) if not re.search(r"(-|no\.?\s?|#)$", rest[max(0, m.start() - 4):m.start()].lower())]
    qty_m = next((m for m in counts if m.group(2)), counts[0] if counts else None)
    counts = [m for m in counts if not re.match(r"\s*(?:rs|rupees?|rupaye|/-)", rest[m.end():], re.IGNORECASE)
              and not re.search(r"\b(?:rs\.?|rupees?)\s*$", rest[:m.start()], re.IGNORECASE)]
    if qty_m and not counts and items and money is not None and not hypo and kind == "happened" and re.search(goods_in_words + r"|\b(?:sold|gave)\b", t):
        return Reply(f"How many {items[0].unit} of {items[0].name}? Please say it like **Sold 2 {items[0].unit} of {items[0].name} for {inr(money)}**. "
                     "Nothing has been recorded yet.", calls, confident=False)
    qty_m = next((m for m in counts if m.group(2)), counts[0] if counts else None)
    goods_in = re.search(goods_in_words, t)
    goods_out = re.search(r"\b(sold|sell|sale|dispatched|delivered to|supplied to|gave|issued|outward)\b", t)
    took = re.search(r"\b(bought|purchased|took|taken|received|got)\b", t)
    buyer = None                                     # "Sharma bought 5 bags": a sale to Sharma
    if first and took and first[0][0] < took.start() and not re.search(r"\b(from|to|by|se)\s+$", t[:first[0][0]]):
        buyer = next((p for p in first[0][2] if p.kind == "customer" and p in parties), None)
    if not hypo and qty_m and (goods_in or goods_out or buyer) and (record_word or items or parties):
        qty, unit = qty_m.group(1).replace(",", ""), qty_m.group(2)
        is_sale = bool(goods_out) and not (goods_in and goods_in.start() < goods_out.start()
                                            and "from" in t)
        if goods_out and any(p.kind == "customer" for p in parties):
            is_sale = True
        if goods_in and any(p.kind == "supplier" for p in parties):
            is_sale = False
        if buyer:
            is_sale = True
        party_kind = "customer" if is_sale else "supplier"
        who = next((p for p in parties if p.kind == party_kind), None)
        if not items and not unit and goods_in and not is_sale and money is None and \
                (not parties or any(p.kind == "customer" for p in parties)):
            # "Received 5,000 from Sharma Stores": rupees or goods? Ask rather than guess.
            raw = PLAIN_NUMBER.search(question[qty_m.start():])
            n = raw.group(1) if raw else qty
            frm = parties[0].name if parties else (unknown or "them")
            return Reply(f"Is that a payment or goods? If {frm} paid you, say **Received ₹{n} from {frm}**. "
                         f"If goods arrived, tell me the item and unit, for example **Received 20 bags of "
                         f"sugar**. Nothing has been recorded yet.", calls, confident=False)
        # the item named right after the quantity, not just any item in the message
        after = [i for i in items if any(a >= qty_m.end() for a, _, g in L.item_mentions(book, no_names) if i in g)]
        item_name = (after or items)[0].name if items else ""
        lead = re.match(rf"\s*(?:{UNITS})?\s*(?:of\s+)?(.*?)$", no_names[qty_m.end():], re.IGNORECASE)
        if items and lead:
            if (other := other_item(book, no_names, qty_m.end())):
                return Reply(other, calls)
        if not items:
            # an item the user named but we don't stock -> let validation say so
            m = re.search(rf"{re.escape(qty_m.group(1))}\s*(?:(?:{UNITS})\b)?\s*(?:of\s+)?([a-z][a-z ]{{1,30}}?)\s+"
                          r"(?:received|arrived|from|sold|to|delivered|came|bought|purchased|at|for|@)\b", t)
            cand = m.group(1).strip() if m else ""
            verbs = r"\b(received|arrived|from|sold|to|delivered|came|bought|purchased|record|of)\b"
            if cand and not re.search(verbs, cand) and cand not in ("goods", "stock", "items", "material",
                                                                    "more", "new", "the") \
                    and not re.fullmatch(UNITS, cand):
                item_name = cand
        method_said = L.payment_method(re.sub(r"\bon credit\b", "", t), default="")
        on_credit = re.search(r"\b(on credit|udhaar|udhar|udhari)\b", t)
        # one more amount: the lot's price when it can't be anything else, otherwise ask (checkpoint)
        if rate is None and total is None:
            others = reading.leftover_numbers(question, [Decimal(qty)])
            if len([m for m in QTY.finditer(question) if m.group(2)]) > 1:
                others = []                                # "1 carton and 5 packets": the 5 is not a price
            if len(others) == 1 and (Decimal(qty) == 1 or (money == others[0] and is_sale and method_said)):
                total = others[0]
            elif len(others) == 1 and is_sale and items:    # the price on record says which it is; the slip shows both sums
                from app.chat.item_facts import each_or_total
                meant = each_or_total(book, (after or items)[0], Decimal(qty), others[0])
                total, rate = (others[0], None) if meant == "total" else (None, others[0]) if meant == "each" else (None, None)
        num = lambda v: float(v) if v is not None else None  # noqa: E731
        part_paid = rate is not None and bool(reading.leftover_numbers(question, [Decimal(qty), rate, Decimal(qty) * rate]))
        if is_sale and items and not on_credit and not part_paid and (
                (who is None and not unknown and (rate is not None or total is not None)) or method_said):
            return _slip({"action": "cash_sale", "item": item_name, "quantity": float(qty), "unit": unit, "rate": num(rate),
                          "amount": num(total), "method": method_said or "cash",
                          "party": who.name if who else (unknown or ""), "date": when})
        if is_sale and on_credit and who is None and not unknown:
            return Reply("Who took it on credit? For example **Sold 2 bags of sugar to Ramesh at ₹2,100 each on credit**. "
                         "Nothing has been recorded yet.", calls, confident=False)
        return _slip({"action": "sell_goods" if is_sale else "receive_goods", "item": item_name, "quantity": float(qty),
                      "unit": unit, "party": who.name if who else (unknown or ""), "rate": num(rate), "total": num(total),
                      "date": when})

    # ---- sales and expenses questions ------------------------------------------------
    sales_q = re.search(r"\b(sell|sold|sales?|bikri|becha|bika|kamai|income today)\b", t)
    near = re.search(r"\b(today|today's|yesterday|yesterday's|this week|aaj|kal|is hafte)\b", t)
    no_bank = not provider.tools.store.transactions
    exp_q = re.search(r"\b(expenses?|kharch\w*|spent|spend)\b", t) and (book.expenses or near or no_bank)
    profit_q = near and re.search(r"\b(profit|munafa|kamai|earn(ed|ing)?s?)\b", t)
    if profit_q:
        sales_q = exp_q = True
    asked = reading.find_period(original)               # a past month the book has nothing for isn't today either
    elsewhen = asked and "start_date" in asked[0] and asked[0]["start_date"] != asked[0]["end_date"]
    if (profit_q or not has_figure) and not elsewhen and not hypo and money is None and (sales_q or exp_q) and not items \
            and not (parties or unknown):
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
            if out["counts"].get("returns"):
                lines.append(f"- Returned by customers: {out['returned_total']['display']}")
                lines.append(f"Sales after returns: **{out['sales_after_returns']['display']}**")
        if exp_q or (sales_q and out["counts"]["expenses"]):
            lines.append(f"Expenses {out['period']}: **{out['expenses_total']['display']}**")
            lines += [f"- {r['category']}: {r['amount']['display']}" for r in out["expenses_by_category"]]
            if out["counts"].get("taken_home"):
                lines.append(f"Taken for home, not counted as an expense: {out['taken_home']['display']}")
        if not any(out["counts"].values()):
            lines = [f"Nothing recorded {out['period']} yet. Record a sale like **Sold ₹4,500 cash** or an "
                     f"expense like **Paid ₹2,000 electricity bill**."]
        else:
            lines.append("These are from entries saved in your book; bank-statement spending is separate.")
        if profit_q:
            lines.append("I can't work out profit yet, because I don't know what your goods cost you.")
        return Reply("\n".join(lines), calls)

    # ---- who is this about? "Sharma" may be two people, and "Ramesh Yadav" none of ours ----------
    if re.search(r"\b(remind\w*|draft|owes?|dues?|balance|overdue|pending|unpaid|outstanding)\b", t):
        from app.chat import asks
        w = asks.who(book, re.sub(r"\b(?:draft|write|a|send|reminder|message|polite)\b", " ", typed, flags=re.IGNORECASE), "customer" if re.search(r"\bremind", t) else None)
        if w.unsure:
            return Reply(asks._unsure(w.unsure), calls, confident=False)
        if w.unknown:
            return Reply(asks._nobody(w.unknown), calls, confident=False)
        if w.parties:
            parties, unknown = w.parties, None
    # ---- collections ------------------------------------------------------------
    if re.search(r"\b(draft|write|prepare|make|create|send)\b.{0,30}\b(reminder|message|msg|whatsapp|sms|note)\b", t):
        who = next((p for p in parties if p.kind == "customer"), None)
        if who is None and unknown:
            return Reply(f"I couldn't find anyone called “{unknown}” in your book. Records → Customers and suppliers lists "
                         f"everyone. If they're new, say **Add customer {unknown}**.", calls)
        if who is None:
            return Reply("Which customer should the reminder be for?", calls, confident=False)
        out = run("draft_reminder", {"party": who.name})
        if "error" in out:
            return Reply(out["error"], calls)
        return Reply(f"Here's a reminder for **{who.name}** you can copy and send yourself "
                     f"(I never send messages):\n\n{out['draft']}", calls)
    if re.search(r"follow ?up|\bchase\b|\bcollect\w*\b(?!.*\b(?:gst|tax)\b)(?<!gst)|who should i (call|remind|contact|ask)|overdue|who to call", t):
        out = run("get_follow_ups", {})
        rows = out["follow_ups"]
        if not rows:
            return Reply("Nobody needs a follow-up today: no invoices are overdue or due in the next 2 days.", calls)
        lines = [f"Follow up with these customers today ({out['total_to_collect']['display']} in total):"]
        for r in rows:
            when_txt = (f"{r['days_overdue']} day{'' if r['days_overdue'] == 1 else 's'} overdue" if r["days_overdue"] else
                        f"due {date.fromisoformat(r['due']):%d %b}")
            lines.append(f"- **{r['party']}**: {r['outstanding']['display']} on {r['invoice']} ({when_txt})")
        lines.append("Say **draft a reminder for <name>** and I'll write a polite message for you to send.")
        return Reply("\n".join(lines), calls)

    # ---- stock ------------------------------------------------------------------
    if re.search(r"running low|low stock|low on|\b(?:are|is) low\b|going low|\breorder|re-order|need to (buy|order|restock)|out of stock|"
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
    if items and re.search(r"\b(spent|spend|spending|expenses?|kharch\w*|cost)\b", t):
        return None                                       # "how much did I spend on tea": not the tea in stock
    if items and "?" in question + "?" and (other := wrong_kind(book, no_names)) and re.search(r"\bstock\b|\bleft\b|how (much|many)|available", t):
        return Reply(other, calls)
    if items and re.search(r"\bstock\b|\bleft\b|remaining|how (much|many)|available|in hand|have (i|we) got|do (i|we) have", t):
        lines = []
        for it in items[:3]:
            out = run("get_stock", {"item": it.name})
            last = out["last_movement"]
            line = f"**{out['item']}**: {out['quantity']} {out['unit']} in stock"
            if L.size_unsaid(out["item"], out["unit_note"]):
                line += f" ({out['unit_note']})"
            line += "."
            if last:
                verb = {"sold": "sold to", "received": "received from"}.get(last["type"], last["type"])
                if not last["party"] and last["type"] in ("sold", "received"):       # a counter sale has no name to give
                    verb, last = ("sold at the counter" if last["type"] == "sold" else "received"), last | {"type": "taken home"}
                name = last["party"] or ("a customer" if last["type"] == "returned by" else "—")
                line += (f" Last movement: {last['quantity']} {out['unit']} {verb}"
                         f"{'' if last['type'] in ('damaged or lost', 'taken home') or 'stock update' in last['type'] else ' ' + name} on {date.fromisoformat(last['date']):%d %b %Y}.")
            if out["below_reorder_level"]:
                line += f" ⚠ Below the reorder level of {out['reorder_level']}."
            lines.append(line)
        return Reply("\n\n".join(lines), calls)
    if not items and (kinds := _sort_of(book, t)) and re.search(r"\bstock\b|\bleft\b|remaining|how (much|many)|available|in hand|do (i|we) have", t) and not re.search(r"\b(sold|sell|bought|owe|spent|paid)\b", t):
        rows = [run("get_stock", {"item": i.name}) for i in kinds[:8]]
        together = ""
        if re.search(r"\b(?:total|altogether|in all|kul|sab)\b", t) and len({r["unit"] for r in rows}) == 1 and len(rows) == len(kinds) > 1:
            together = f"\nTogether: **{L._num(sum((Decimal(r['quantity']) for r in rows), Decimal(0)))} {rows[0]['unit']}**"
        return Reply("\n".join(["Current stock:", *[f"- {r['item']}: {r['quantity']} {r['unit']}{' ⚠ low' if r['below_reorder_level'] else ''}" for r in rows]]) + together, calls)
    if not book.items and re.search(r"\bstock\b|\binventory\b", t):
        return Reply(ledger_help(book), calls, confident=False)
    if re.search(r"\bwhat stock\b|\b(all|full|current|whole|total) stock\b|stock (list|position|report|summary)|\binventory\b|"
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
                             r"receivables?|\bdues?\b|due from|(?<!bank )(?<!cash )balance(?! in (the |my )?(bank|account))|"
                             r"(how much|what) (does|do|is) .* (owe|due|pending)", t):
        if unknown and not parties:
            return Reply(f"I couldn't find anyone called “{unknown}” in your book. Records → Customers and suppliers lists "
                         f"everyone. If they're new, say **Add customer {unknown}**.", calls)
        if parties:
            return dues_of(run, parties[0].name, calls)
        out = run("get_balances", {})
        if payables:
            rows = out["unpaid_purchase_bills"]
            if not rows:
                return Reply("You have no unpaid supplier bills.", calls)
            lines = [f"You owe suppliers **{out['you_owe_suppliers']['display']}**:"]
            lines += [f"- {r['party']}: {r['outstanding']['display']} on {r['invoice']}, due "
                      f"{date.fromisoformat(r['due']):%d %b}" + (f" · {r['days_overdue']} day{'' if r['days_overdue'] == 1 else 's'} overdue"
                                                                 if r["days_overdue"] else "") for r in rows]
            return Reply("\n".join(lines), calls)
        rows = out["unpaid_sales_invoices"]
        if not rows:
            return Reply("No customer has unpaid invoices.", calls)
        lines = [f"Customers owe you **{out['customers_owe_you']['display']}** across {len(rows)} unpaid invoices:"]
        lines += [f"- **{r['party']}**: {r['outstanding']['display']} on {r['invoice']}, due "
                  f"{date.fromisoformat(r['due']):%d %b}" + (f" · {r['days_overdue']} day{'' if r['days_overdue'] == 1 else 's'} overdue"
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
    if re.fullmatch(r"\s*(cancel|stop|no|nahi|rehne do|cancel (it|this|karo|kar do))\s*[.!]*\s*", t):
        return Reply("Nothing is saved until you press Confirm. To drop a slip, press **Cancel** on it. To undo a saved entry, say **Cancel E0003** with its number.", calls)
    if re.match(r"\s*(help|what can you do|how do i (use|start|add|record)\b.*|kaise (use )?kar\w*.*|kya kar sakte ho.*)\s*\??\s*$", t):
        return Reply(ledger_help(book), calls)
    return None
