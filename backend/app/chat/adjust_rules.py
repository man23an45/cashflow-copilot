"""Returns, damaged goods and home use, in the owner's own words (free mode).

"Sharma returned 2 bags of sugar at 2100 each", "Refunded 500 cash", "3 tins of oil damaged",
"Took 2000 from galla for home". Each becomes a slip only when it is clear who, what and how much;
otherwise the app asks. Hinglish arrives here already rewritten by hinglish.normalise().
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Callable

RETURN = re.compile(r"\b(returned|return|returns|sent back|gave back|took back|came back|brought back|refund\w*)\b", re.IGNORECASE)
REFUND = re.compile(r"\brefund\w*\b|\bmoney back\b|\bgave (?:him |her |them )?back\b.*₹|\bgave (?:him|her|them)\b", re.IGNORECASE)
LOSS = re.compile(r"\b(damaged?|spoil(?:ed|t)|expired?|broken?|rotten|leak(?:ed|ing)?|wasted?|stolen|lost|missing)\b", re.IGNORECASE)
HOME = re.compile(r"\b(?:for|my|our)\s+(?:my\s+|our\s+|the\s+)?(?:home|house|family|self|personal)\b(?!\s+delivery)|\bpersonal\b|\bghar\b|"
                  r"\b(?:took|taken|take)\b.*\bhome\b(?!\s+delivery)|\b(?:my|our)self\b|\b(?:own|home) use\b", re.IGNORECASE)
TILL = re.compile(r"\b(took|taken|withdrew|withdraw|nikala|nikale|nikaale)\b.*\b(galla|galle|counter|till|drawer)\b|"
                  r"\b(galla|galle|counter|till|drawer)\b.*\b(took|taken|withdrew|nikala|nikale|nikaale)\b", re.IGNORECASE)
ON_DUES = re.compile(r"\b(adjust\w*|dues|balance|khat[ae]|account|on credit|udhaar|udhar)\b", re.IGNORECASE)
NO_MONEY = re.compile(r"\bno money\b|\bwithout money\b|\bexchang\w*\b|\breplac\w*\b", re.IGNORECASE)
_FIG = r"(\d[\d,]*(?:\.\d+)?)"
_RS = r"(?:₹|rs\.?|rupees?)?\s*"
_NOT_UNIT = r"(?![\d.,]*\d)(?!\s*(?:bags?|tins?|cartons?|packs?|packets?|boxes?|cases?|sacks?|kgs?|litres?|units?|pieces?|pcs)\b)"
# the money handed over: "refund 4200", "gave him 4200", "4200 cash back"
HANDED = re.compile(rf"\brefund(?:ed)?(?:\s+(?:of|him|her|them))?\s*{_RS}{_FIG}{_NOT_UNIT}|"
                    rf"\bgave\s+(?:him|her|them|back)\s*(?:back\s*)?{_RS}{_FIG}{_NOT_UNIT}|"
                    rf"{_RS}{_FIG}\s*(?:rupees|rs)?\s*(?:(?:in |by )?(?:cash|upi|card|bank))?\s*(?:refund(?:ed)?|given back|back)\b",
                    re.IGNORECASE)
WHO = ("Who returned it? If a customer brought it back, say **Sharma returned 2 bags of sugar at ₹2,100 each**. If you sent it "
       "back to a supplier, say **Returned 2 bags of sugar to Patel Traders at ₹1,800 each**. Nothing has been recorded yet.")
FOR_WHAT = ("Was that for home, or for the shop? For home, say **Took ₹2,000 for home**. For a shop expense, say what it was, for "
            "example **Paid ₹2,000 electricity bill**. Moving cash to your own bank needs no entry. Nothing has been recorded yet.")
BOUGHT_FOR_HOME = ("Did it come out of your stock, or did you pay for it with shop money? For stock, say **Took 2 bags of sugar "
                   "home**. For money, say **Took ₹2,000 for home**. Nothing has been recorded yet.")
ARRIVED_BAD = ("Please tell me in two steps: first what arrived, for example **Received 20 bags of sugar from Patel Traders**, then "
               "**2 bags of sugar damaged**. Nothing has been recorded yet.")


def _cut(text: str, m: re.Match | None) -> str:
    return text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():] if m else text


def adjustment_reply(book, question: str, no_names: str, parties: list, unknown: str | None, items: list, when: str | None,
                     slip: Callable[[dict], Any], ask: type[Exception]) -> Any | None:
    """A slip or a question back, or None when the message is about something else."""
    from app.chat import reading
    from app.chat.ledger_rules import QTY, RATE, TOTAL, _fig, other_item
    from app.ledger import book as L

    t = question.lower()
    returned, lost, home = RETURN.search(t), LOSS.search(t), HOME.search(t)
    unit_given = any(m.group(2) for m in QTY.finditer(question))
    goods = bool(items) or unit_given
    refund = REFUND.search(t)

    def count(text: str) -> tuple[float | None, str | None]:
        found = [m for m in QTY.finditer(text) if not re.search(r"(-|no\.?\s?|#)$", text[max(0, m.start() - 4):m.start()].lower())]
        m = next((m for m in found if m.group(2)), found[0] if found else None)
        if m and items and (other := other_item(book, no_names, m.end())):
            raise ask(other)
        return (float(m.group(1).replace(",", "")), m.group(2)) if m else (None, None)

    # ---- goods or money going back -------------------------------------------------------
    if returned and (goods or refund or re.search(r"\bsales? returns?\b", t)):
        if goods and not items:
            raise ask("Which item? " + L._item_list(book))
        handed = HANDED.search(question)
        rest = _cut(question, handed)
        rate_m = RATE.search(rest)
        rest = _cut(rest, rate_m)
        total_m = TOTAL.search(rest) if not rate_m and not handed else None
        rest = _cut(rest, total_m)
        qty, unit = count(rest) if goods else (None, None)
        total = _fig(handed) or _fig(total_m)
        if not goods and total is None:
            nums = reading.numbers_in(question)
            total = nums[0] if nums else None
        if goods and qty == 1 and total is None and rate_m is None:
            others = reading.leftover_numbers(question, [Decimal(1)])
            total = others[0] if len(others) == 1 else None
        customer = next((p for p in parties if p.kind == "customer"), None)
        supplier = next((p for p in parties if p.kind == "supplier"), None)
        sent = re.search(r"\b(?:returned|return|sent back|gave back)\b.*\bto\s+(?!me\b|us\b|shop\b)", t) and not refund
        if supplier or (sent and (customer or unknown)):
            action, who = "purchase_return", (supplier or customer).name if (supplier or customer) else unknown
        elif customer or unknown:
            action, who = "sales_return", customer.name if customer else unknown
        elif re.search(r"\bsuppliers?\b", t):
            action, who = "purchase_return", ""
        elif refund or re.search(r"\b(customers?|grahak|walk-?in|sales? returns?)\b", t):
            action, who = "sales_return", ""
        else:
            raise ask(WHO)
        how = L.payment_method(t, default="cash" if refund or handed else "")
        if ON_DUES.search(t) and not handed:
            how = ""
        return slip({"action": action, "item": items[0].name if items else "", "quantity": qty, "unit": unit, "party": who,
                     "rate": float(_fig(rate_m)) if rate_m else None, "total": float(total) if total is not None else None,
                     "damaged": bool(lost), "no_money": bool(NO_MONEY.search(t)), "date": when, **({"method": how} if how else {})})

    if returned and parties and not goods and re.search(r"\breturned|gave back|sent back\b", t):
        who = parties[0]
        n = L.inr(reading.numbers_in(question)[0]).removesuffix(".00") if reading.numbers_in(question) else "₹5,000"
        raise ask(f"Is that money or goods? For money, say **Received {n} from {who.name}** or **Paid {n} to {who.name}**. For "
                  "goods, name the item and how many. Nothing has been recorded yet.")

    # ---- damaged, expired or lost goods -----------------------------------------------------
    if lost and goods and not re.search(r"\b(sold|sell|sale)\b", t):
        if re.search(r"\b(received|arrived|bought|purchased|got|delivered)\b", t):
            raise ask(ARRIVED_BAD)
        if not items:
            raise ask("Which item? " + L._item_list(book))
        qty, unit = count(question)
        return slip({"action": "stock_loss", "item": items[0].name, "quantity": qty, "unit": unit, "reason": lost.group(0),
                     "date": when})

    # ---- goods or money taken for home -------------------------------------------------------
    if home:
        if any(p.kind == "customer" for p in parties) and goods:
            return None                                   # "Sharma took 5 bags home" is a sale to Sharma
        if goods:
            if re.search(r"\b(bought|purchased|ordered|received)\b", t) or parties:
                raise ask(BOUGHT_FOR_HOME)
            if not items:
                raise ask("Which item? " + L._item_list(book))
            qty, unit = count(question)
            return slip({"action": "own_use", "item": items[0].name, "quantity": qty, "unit": unit, "date": when})
        if parties or re.search(r"\b(sold|sales?|received)\b", t):
            raise ask(FOR_WHAT)
        nums = reading.numbers_in(question)
        if nums:
            return slip({"action": "own_use", "amount": float(nums[0]), "method": L.payment_method(t), "date": when})
    if TILL.search(t) and not goods and not parties and L.expense_category(t) == L.OTHER_EXPENSE:
        raise ask(FOR_WHAT)
    return None
