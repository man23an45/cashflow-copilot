"""The likely next words under an answer, as buttons: "Paid cash" on an udhaar sale, last time's price, which Gupta was meant.

A button only says something in the chat, as if the owner had typed it. Nothing is saved without Confirm, and every figure on a
button comes from the shop's own book."""
from __future__ import annotations

import re
from decimal import Decimal

from app.chat import reading

I = re.IGNORECASE
_WORDS = {
    "en": {"cash": "Paid cash", "upi": "Paid by UPI", "udhaar": "On credit",
           "sold": "Sold {}", "got": "Received {}"},
    "hinglish": {"cash": "Cash mila", "upi": "UPI se mila", "udhaar": "Udhaar",
                 "sold": "{} becha", "got": "{} aaya"},
}
SOLD_OR_GOT = "Did you sell it or did it come in? Nothing has been recorded yet."


def last_price(book, sku: str) -> str | None:
    """What one was sold for the last time, from the bill or the counter sale; None when it doesn't come out in whole paise."""
    from app.ledger import book as L
    b = L.effective(book)
    bills = {i.id: i for i in b.invoices if i.kind == "sale"}
    counter = {c.id: c for c in b.cash_sales}
    for m in reversed(b.movements):
        if m.type != "sold" or m.sku != sku or not m.qty:
            continue
        paid = bills.get(f"INV-{m.id}") or counter.get(m.id)
        if paid is None:
            continue
        each = Decimal(str(paid.amount)) / Decimal(str(m.qty))
        return L._num(each) if each > 0 and each == each.quantize(Decimal("0.01")) else None
    return None


def bare_goods(text: str, book) -> str | None:
    """"2 curd": an item and a count with no word for what happened to it."""
    from app.chat.names import Shield
    from app.chat.phrases import latin
    from app.ledger import book as L
    if book is None or len(text.split()) > 8:
        return None
    shield = Shield(book, latin(text, book))
    book, t = shield.book, reading.expand_numbers(shield.text).strip(" .!")
    goods = L.item_mentions(book, t)
    if len(goods) != 1:
        return None
    a, b, _ = goods[0]
    return shield.open(t) if re.fullmatch(rf"\d+(?:\.\d+)?\s*(?:{reading.UNIT}|bori|peti|katta|dabba|cups?)?\s*(?:of\s+)?", t[:a], I) and not t[b:].strip() else None


def taps(out, book, message: str, lang: str) -> list[dict[str, str]]:
    w = _WORDS.get(lang, _WORDS["en"])
    p = out.pending
    if p is not None and book is not None:
        if p.action == "sell_goods":
            if any("₹" in line for line in p.lines if not line.startswith("⚠")):
                return [{"label": w["cash"], "say": "paid cash"}, {"label": w["upi"], "say": "paid by UPI"}]
            each = last_price(book, p.data.get("sku", ""))
            if not each:
                return []
            on_udhaar = [{"label": w["udhaar"], "say": f"at ₹{each} each"}] if p.data.get("party") else []
            return [*on_udhaar, {"label": "Cash", "say": f"at ₹{each} each cash"}, {"label": "UPI", "say": f"at ₹{each} each by UPI"}]
        if p.action in ("payment_in", "payment_out") and not p.data.get("method"):
            return [{"label": k, "say": f"by {k}"} for k in ("Cash", "UPI")]
        return []
    if (m := re.search(r"(?:Which\s+(?:one|item)\s+do\s+you\s+mean|Aap\s+kiski\s+baat\s+kar\s+rahe\s+hain):\s*(.+?)\?", out.reply, I)):
        names = [n.strip(" *") for n in re.split(r"\s+or\s+|,\s*", m[1])]
        known = {x.name for x in (*book.parties, *book.items)} if book is not None else set()
        return [{"label": n, "say": n} for n in names][:4] if all(n in known for n in names) else []
    if (m := re.search(r"say \*\*(.+ paid ₹[\d,.]+|Paid ₹[\d,.]+ to .+?)\*\*\. Nothing has been recorded yet", out.reply)):
        return [{"label": m[1], "say": m[1]}]
    if out.reply == SOLD_OR_GOT and (goods := bare_goods(message, book)):
        return [{"label": w["sold"].format(goods), "say": f"Sold {goods}"}, {"label": w["got"].format(goods), "say": f"Received {goods}"}]
    return []
