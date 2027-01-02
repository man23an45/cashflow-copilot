"""What the shop's own stock report says about an item: its price, cost, supplier and rack, and what the stock is worth.

Only what the owner's file or entries hold. Where a price or cost was never given, the answer says so."""
from __future__ import annotations

import re
from decimal import Decimal as D

from app.chat.agent import Reply

I = re.IGNORECASE
WORTH = re.compile(r"\b(?:stock|inventory|maal|goods)\b.*\b(?:value|worth|keemat|kimat|cost)\b|\b(?:value|worth)\b.*\b(?:stock|inventory|maal|goods)\b|\bkitne\s+ka\s+(?:maal|stock)\b|\b(?:maal|stock)\s+kitne\s+ka\b", I)
COST = re.compile(r"\b(?:cost\s*(?:price)?|purchase\s+(?:price|rate)|buying\s+price|kharid\s+(?:bhav|rate|daam|price)|lagat)\b", I)
PRICE = re.compile(r"\b(?:selling\s+(?:price|rate)|sale\s+price|price|rate|mrp|daam|bhaa?v|kitne\s+(?:ka|ki|mein))\b", I)
MARGIN = re.compile(r"\b(?:margins?|munafa|profit)\b", I)
SUPPLIER = re.compile(r"\b(?:who\s+(?:supplies|supply|gives|sells\s+us)|supplier|supplied\s+by|kaun\s+(?:deta|dete|bhejta)|kis\s*se\s+(?:aata|aati|lete|mangate|mangwate)|kahan\s+se\s+(?:aata|aati|lete))\b", I)
PLACE = re.compile(r"\b(?:where\s+(?:is|are|do|did)|kahan|kaha|rack|shelf|kept|rakh\w*)\b", I)
LOW = re.compile(r"\b(?:below|above|under)\b.*\breorder|\breorder\b|\brunning\s+low\b|\blow\b|\bkam\s+(?:hai|ho|pad)\w*|\bkhatam\b", I)
CLOTH = re.compile(r"\b(?:fabrics?|cloths?|kapd[aeo]n?)\b", I)
BEST = re.compile(r"\b(?:best|most|highest|sabse\s+(?:zyada|accha|achha))\b", I)


def _per(it) -> str:
    from app.ledger import book as L
    return L._one_unit(it.unit)


def _n(x: D) -> str:
    from app.ledger import book as L
    return L._num(x)


def reply(book, text: str, items: list, run, calls: list) -> Reply | None:
    from app.chat.lengths import by_length
    from app.engine.summary import inr
    from app.ledger import book as L
    say = lambda s, sure=True: Reply(s, calls, confident=sure)  # noqa: E731
    asked = re.search(r"\?|\b(?:what|which|who|where|how|is|are|kitn[aei]|kya|kaun|kahan|kaha|show|tell|batao|total|my)\b", text, I) or len(text.split()) <= 6
    if not asked or re.search(r"\b(?:sold|sell|bought|paid|received|becha|bik\w*|liya|diya|owes?|dues?|return\w*|damaged)\b", re.sub(r"\bselling\s+(?:price|rate)\b|\bsells\s+us\b", " ", text, flags=I), I):
        return None
    if WORTH.search(text) and not items:
        out = run("get_stock_value", {})
        if not out["items_with_cost"]:
            return say("I can't work out what your stock is worth, because no cost prices are saved. Import your stock report with a **cost price** column "
                       "(Records → Stock → Import) and I can.", True)
        left = out["items_without_cost"]
        return say(f"Your stock is worth **{out['value']['display']}** at cost, for {out['items_with_cost']} items." + (f" {left} item{'s have' if left != 1 else ' has'} no cost price saved, so {'they are' if left != 1 else 'it is'} not counted." if left else ""))
    if items and LOW.search(text) and not re.search(r"\b(?:which|all|list)\b", text, I):
        rows = [run("get_stock", {"item": i.name}) for i in items[:4]]
        return say("\n".join(f"**{r['item']}**: {r['quantity']} {r['unit']} in stock. " + (
            "No reorder level is set for it." if r["reorder_level"] == "0" else f"That's below its reorder level of {r['reorder_level']}." if r["below_reorder_level"]
            else f"That's above its reorder level of {r['reorder_level']}, so it isn't running low.") for r in rows))
    if not items and CLOTH.search(text) and LOW.search(text) and (goods := by_length(book)):
        names = {i.name for i in goods}
        rows = [r for r in run("get_low_stock", {})["low_stock"] if r["item"] in names]
        return say("\n".join([f"{len(rows)} fabric{'s are' if len(rows) > 1 else ' is'} below the reorder level:", *[f"- **{r['item']}**: {r['quantity']} {r['unit']} left (reorder at {r['reorder_level']})" for r in rows]])
                   if rows else f"No fabric is below its reorder level right now. I checked {len(goods)}.")
    from app.chat.ledger_rules import _sort_of
    if not items and CLOTH.search(text) and not _sort_of(book, text.lower()) and re.search(r"\bstock\b|\bleft\b|\bkitn[aei]\b|how\s+(?:much|many)|bach[aei]", text, I) and (goods := by_length(book)):
        rows = [run("get_stock", {"item": i.name}) for i in goods]
        return say("\n".join([f"**{_n(sum((D(r['quantity']) for r in rows), D(0)))} {goods[0].unit}** of fabric in stock, across {len(rows)}:", *[f"- {r['item']}: {r['quantity']} {r['unit']}{' ⚠ low' if r['below_reorder_level'] else ''}" for r in rows]]))
    known = [i for i in book.items if i.cost and i.price]
    if MARGIN.search(text) and (items or BEST.search(text) and re.search(r"\b(?:fabric|item|product|kapda|goods|which|kis)\b", text, I)):
        group = [i for i in items if i.cost and i.price] if items else sorted(known, key=lambda i: -(i.price - i.cost))[:3]
        if not group:
            return say("I can't work that out, because I don't have both a cost price and a selling price. Import your stock report with both columns and I can.") if items or not book.items else None
        rows = [run("get_item_details", {"item": i.name}) for i in group]
        return say("\n".join([*([] if items else ["Biggest difference between selling and cost price:"]),
                              *[f"- **{r['item']}**: sells at {r['price']['display']}, costs {r['cost']['display']}, so {r['difference']['display']} on each {_per(i)}" for r, i in zip(rows, group)],
                              "From the prices in your stock report, before rent and other expenses."]))
    if not items:
        return None
    want = "cost" if COST.search(text) else "supplier" if SUPPLIER.search(text) else "place" if PLACE.search(text) and not re.search(r"\bdeliver|\bfrom\b", text, I) else "price" if PRICE.search(text) else None
    if want is None or re.search(r"\d", L_cut(text, items)):
        return None
    lines, blank = [], 0
    for i in items[:4]:
        r = run("get_item_details", {"item": i.name})
        if want in ("cost", "price"):
            label = "costs you" if want == "cost" else "sells at"
            if r[want]:
                lines.append(f"**{i.name}** {label} **{r[want]['display']}** a {_per(i)}, from your stock report.")
            elif (last := L.last_price(book, i.sku, "", want == "cost")):
                lines.append(f"**{i.name}**: you last {'bought' if want == 'cost' else 'sold'} it at {inr(last[0])} a {_per(i)}, on {last[1]:%d %b %Y}.")
            else:
                blank += 1
        elif r[want]:
            lines.append(f"**{i.name}** comes from **{r['supplier']}**." if want == "supplier" else f"**{i.name}** is kept at **{r['place']}**.")
        else:
            blank += 1
    if lines:
        return say("\n".join(lines))
    if blank and (known or want in ("supplier", "place")):
        what = {"cost": "cost price", "price": "selling price", "supplier": "supplier", "place": "rack or shelf"}[want]
        return say(f"No {what} is saved for {' or '.join(i.name for i in items[:4])}.")
    for _ in range(blank):
        calls.pop()
    return None


def L_cut(text: str, items: list) -> str:
    from app.chat.careful import _cut_names
    return _cut_names(text, [x for i in items for x in (i.name, *i.aliases)])


def each_or_total(book, item, qty: D, amount: D) -> str | None:
    """"Sold 4 metre Chiffon 700 UPI": with a price of 175 on record, 700 is for all four. Only said when it is clear."""
    from app.ledger import book as L
    last = L.last_price(book, item.sku)
    ref = item.price or (last[0] if last else None)
    if not ref or qty <= 0 or qty == 1:
        return None
    off = lambda x: abs(x / ref - 1)  # noqa: E731
    a, b = off(amount / qty), off(amount)
    if min(a, b) <= D("0.05") < max(a, b):          # one of them is the price on record, to the rupee or nearly
        return "total" if a < b else "each"
    whole, one = a <= D("0.35"), b <= D("0.35")
    return "total" if whole and not one else "each" if one and not whole else None
