"""Answers from the shop's own sales record: a file of sales, purchases and expenses the owner added.

It is kept apart from the book (entries saved here) and from the bank statement, because the same sale may be in all three.
So its figures are never added to theirs: they are given beside them, with the file's name. Every figure is a sum of its rows."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from decimal import Decimal as D

from app.engine.summary import inr

I = re.IGNORECASE
MODES = [("UPI", r"\b(?:upi|gpay|google\s?pay|phonepe|paytm|online)\b", r"upi"), ("cash", r"\b(?:cash|nakad|nagad|rokad)\b", r"cash"), ("card", r"\bcards?\b", r"card"),
         ("cheque", r"\b(?:cheques?|check)\b", r"cheque|check"), ("bank transfer", r"\bbank\s+transfers?\b|\bneft\b|\brtgs\b|\bimps\b", r"bank|neft|rtgs|imps")]
_ASK = re.compile(r"\?|\b(?:how\s+(?:much|many)|what|which|who|show|tell|total|list|kitn[aei]|kya|kisne|kisko|kaun|batao|did|biggest|best|top)\b|^\s*(?:sales?|expenses?|purchases?|bikri|kharcha)\b|\b(?:bikri|sales?|expenses?|kharcha)\s*$", I)
_NOT_MINE = re.compile(r"\b(?:stock|left|bach[aei]|reorder|owes?|owed|dues?|udhaa?r|baaki|baki|balance|forecast|next|afford|what\s+if|agar|should|overdue|remind\w*|invoices?|profit|margin|rack|kept|cost\s+price|selling\s+price|"
                       r"gst|tax|predict|last\s+entry|compare|versus|vs|than)\b", I)
SALE = re.compile(r"\b(?:sell|selling|sold|sales?|bikri|bech\w*|bik[aie]?|turnover|revenue)\b", I)
MOST = re.compile(r"\b(?:most|best|top|highest|sabse\s+(?:zyada|jyada|jada))\b", I)
REFUND = re.compile(r"\b(?:refund\w*|returns?|returned|wapas|vapas|came\s+back)\b", I)
BIG_COST = re.compile(r"\b(?:biggest|largest|highest|sabse\s+(?:bada|zyada))\b.*\b(?:expenses?|kharch\w*|cost|payments?|spend\w*)\b", I)
SPENT = re.compile(r"\b(?:expenses?|kharch\w*|spent|spend|spending)\b", I)
BUY = re.compile(r"\b(?:purchase[ds]?|bought\s+from|buy\s+from|bought|buy|kharid\w*|mangaya|supplier\w*)\b", I)
CAME = re.compile(r"\b(?:received?|receipts?|came\s+in|come\s+in|money\s+in|income|collected?|collections?|aay[ae]|aaya|mil[ae])\b", I)
ADVANCE = re.compile(r"\b(?:advance|peshgi|bayana)\b", I)
TOOK = re.compile(r"\b(?:withdr\w+|drawings?|take\s+out|took\s+out|nikal\w*)\b", I)
PUT = re.compile(r"\b(?:put\s+in|contribut\w*|capital|owner\s+added|daal\w*)\b", I)


_PLACE = "\0goods"           # marks the list that holds the goods


def _num(x: D) -> str:
    return f"{x.normalize():f}" if x != x.to_integral() else str(int(x))


def _dates(rows) -> str:
    a, b = min(t.date for t in rows), max(t.date for t in rows)
    return f"{a:%d %b %Y}" if a == b else f"{a:%d %b} to {b:%d %b %Y}"


def _mentioned(text: str, names: set[str], others: set[str]) -> list[str]:
    """Names said in full, or by a word that no name on the other side has: the Silk in "Raw Silk House" is not a fabric."""
    low = text.lower()
    for o in sorted(others, key=len, reverse=True):
        if not any(o.lower() in n.lower() for n in names):
            low = re.sub(rf"(?<!\w){re.escape(o.lower())}(?!\w)", " ", low)
    shared = {w for o in others for w in re.findall(r"[a-z]{4,}", o.lower())}
    full = [n for n in names if re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", low)]
    if full:
        return [n for n in full if not any(n != m and n.lower() in m.lower() for m in full)]
    words: dict[str, set[str]] = defaultdict(set)
    for n in names:
        for w in re.findall(r"[a-z]{4,}", n.lower()):
            words[w].add(n)
    hit = [words[w] for w in re.findall(r"[a-z]{4,}", low) if w in words and w not in (shared if _PLACE in others else ()) and w not in ("fabric", "cloth", "boutique", "fashions", "tailors", "customer", "garments", "house", "sales")]
    return sorted(set.intersection(*hit)) if hit and set.intersection(*hit) else sorted(set().union(*hit)) if hit else []


def answer(store, text: str) -> tuple[str, dict] | None:
    """(the words, the figures behind them), or None when the question isn't about what such a file holds."""
    from app.chat import periods
    from app.ledger import book as L
    if not store.registers or not _ASK.search(text) or _NOT_MINE.search(text):
        return None
    out, figures = [], []
    for name, rows in store.registers:
        found = periods.find(text, rows[0].date)
        if found.problem:
            return None
        rest = found.rest
        mine = [t for t in rows if found.span is None or found.span.start <= t.date <= found.span.end]
        said = _one(rest, mine, rows, L)
        if said is None:
            continue
        lines, data = said
        over = _dates(mine) if mine else ""
        out.append("\n".join([f"From your file **{name}**" + (f" ({over})" if over else "") + ", kept apart from your book and bank:", *lines]))
        figures.append({"file": name, "rows": len(mine), **data})
    return ("\n\n".join(out), {"files": figures}) if out else None


def _one(t: str, rows, every, L) -> tuple[list[str], dict] | None:
    kind = lambda *k: [r for r in rows if r.detail["kind"] in k]  # noqa: E731
    total = lambda rs: abs(sum((r.amount for r in rs), D(0)))  # noqa: E731
    metres = lambda rs: sum((r.detail["qty"] or D(0) for r in rs), D(0))  # noqa: E731
    count = lambda n, what: f"{n} {what}{'' if n == 1 else 's'}"  # noqa: E731
    mode = next(((label, rx) for label, said, rx in MODES if re.search(said, t, I)), None)
    parties = {r.detail["party"] for r in every if r.detail["kind"] in ("sale", "purchase", "advance", "refund") and r.detail["party"] and not re.match(r"walk", r.detail["party"], I)}
    goods = {r.detail["item"] for r in every if r.detail["item"]}
    people = _mentioned(t, parties, goods | {_PLACE})
    codes = {r.detail["code"].lower(): r.detail["item"] for r in every if r.detail["code"] and r.detail["item"]}
    items = [codes[w] for w in re.findall(r"[a-z0-9-]+", t.lower()) if w in codes] or _mentioned(t, goods, parties)
    how = f" by {mode[0]}" if mode else ""
    if mode:
        rows = [r for r in rows if re.search(mode[1], r.detail["mode"], I)]
    if people:
        rows = [r for r in rows if r.detail["party"] in people]
    if items:
        rows = [r for r in rows if r.detail["item"] in items]

    def group(rs, key, n=5) -> list[tuple[str, list]]:
        by = defaultdict(list)
        for r in rs:
            by[r.detail[key] or "Other"].append(r)
        return sorted(by.items(), key=lambda kv: -total(kv[1]))[:n]

    def answer_with(rs, what: str, by: str | None = None, n: int = 5, extra: list[str] | None = None):
        if not rs:
            return [f"No {what}{how} in that period."], {"total": "0", "matched": 0}
        q = metres(rs)
        head = f"{what[0].upper() + what[1:]}{how}: **{inr(total(rs))}** across {count(len(rs), 'entry').replace('entrys', 'entries')}" + (f", {_num(q)} metre" if q and items else "")
        lines = [f"- {k}: {inr(total(v))}" + (f", {_num(metres(v))} metre" if by == "item" and metres(v) else "") for k, v in (group(rs, by, n) if by else [])]
        return [head, *(lines if len(lines) > 1 or not items else []), *(extra or [])], {"total": str(total(rs)), "matched": len(rs), "by": {k: str(total(v)) for k, v in group(rs, by, n)} if by else {}}

    if ADVANCE.search(t):
        rs = kind("advance")
        return answer_with(rs, "advances from customers", "party")
    if TOOK.search(t) and re.search(r"\b(?:owner|i|maine|drawings?|home|ghar)\b", t, I):
        return answer_with(kind("owner_out"), "money the owner took out")
    if PUT.search(t):
        return answer_with(kind("owner_in"), "money the owner put in")
    if REFUND.search(t):
        rs = kind("refund")
        return answer_with(rs, "refunds to customers", None, 5, [f"- {r.date:%d %b}: {inr(abs(r.amount))}" + (f", {_num(r.detail['qty'])} metre" if r.detail["qty"] else "") for r in rs[:6]])
    if BIG_COST.search(t):
        ex, buy = group(kind("expense"), "category", 3), sorted(kind("purchase"), key=lambda r: r.amount)[:1]
        if not ex and not buy:
            return None
        lines = ["Biggest expenses:", *[f"- {k}: **{inr(total(v))}**" for k, v in ex]] if ex else []
        lines += [f"- Biggest stock purchase: **{inr(abs(r.amount))}**, {r.detail['item']} from {r.detail['party']} on {r.date:%d %b}" for r in buy]
        return lines, {"expenses": {k: str(total(v)) for k, v in ex}, "purchase": str(abs(buy[0].amount)) if buy else None}
    cat = L.expense_category(t)
    if cat != L.OTHER_EXPENSE and not (SALE.search(t) or items or people):
        rs = [r for r in kind("expense") if L.expense_category(f"{r.detail['category']} {r.description}") == cat]
        return answer_with(rs, cat.lower() if cat != "Rent" else "rent") if rs else None
    sales = kind("sale")
    if MOST.search(t) and (SALE.search(t) or re.search(r"\b(?:customers?|buyer|grahak|bought)\b", t, I)):
        if re.search(r"\b(?:customers?|buyers?|grahak|who|kisne|bought)\b", t, I) and not re.search(r"\bsell|sold|bik", t, I):
            named = [r for r in sales if r.detail["party"] and not re.match(r"walk", r.detail["party"], I)]
            if not named:
                return None
            top = group(named, "party")
            return ["Customers who bought the most, by amount:", *[f"- **{k}**: {inr(total(v))}" for k, v in top]], {"by": {k: str(total(v)) for k, v in top}}
        if not any(r.detail["item"] for r in sales):
            return None
        by = defaultdict(list)
        for r in sales:
            by[r.detail["item"]].append(r)
        top = sorted(by.items(), key=lambda kv: -metres(kv[1]))[:5]
        money = group(sales, "item", 1)[0]
        return ["Sold the most, by length:" if any(metres(v) for _, v in top) else "Sold the most:", *[f"- **{k}**: {_num(metres(v))} metre, {inr(total(v))}" for k, v in top],
                f"By money, the most is **{money[0]}**: {inr(total(money[1]))}."], {"by": {k: [str(metres(v)), str(total(v))] for k, v in top}, "money": str(total(money[1]))}
    bought = BUY.search(t)
    if bought and not (people and all(any(r.detail["party"] == p and r.detail["kind"] == "sale" for r in every) for p in people)) and not SALE.search(t):
        return answer_with(kind("purchase"), "stock purchases", "item" if people else "party")
    if SPENT.search(t):
        ex, pu = kind("expense"), kind("purchase")
        lines, data = answer_with(ex, "shop expenses", "category")
        if pu and not re.search(r"\bexpenses?\b", t, I) or pu and not mode:
            lines.append(f"Stock purchases are separate: **{inr(total(pu))}** across {len(pu)} entries.")
        return lines, {**data, "purchases": str(total(pu))}
    if SALE.search(t) or people and bought or items and re.search(r"\b(?:bik|bech|sold|sell)\w*", t, I):
        return answer_with(sales, "sales" + (f" of {' and '.join(items[:3])}" if items else "") + (f" to {' and '.join(people[:3])}" if people else ""), "item" if people and not items else None)
    if CAME.search(t) or mode and re.search(r"\b(?:payments?|money|paisa|paise|kitn[aei])\b", t, I):
        ins = [r for r in rows if r.amount > 0]
        if not ins:
            return answer_with([], "money in")
        parts = [(w, [r for r in ins if r.detail["kind"] == k]) for k, w in (("sale", "Sales"), ("advance", "Advances from customers"), ("owner_in", "Your own money put in"))]
        return answer_with(ins, "money in", None, 5, [f"- {w}: {inr(total(rs))}" for w, rs in parts if rs] if sum(bool(rs) for _, rs in parts) > 1 else [])
    return None


def add_to(reply: str, understood: bool, said: str) -> str:
    """The file's answer after the book's own, or instead of it when the book had nothing to say."""
    empty = re.search(r"none sold|nothing recorded|nothing categorised|couldn't find anyone|No sales? |No sales or|I didn't understand|haven't guessed|can't rank|Please upload a bank statement|I can help with your stock|No .{3,40} is recorded|"
                      r"doesn't show a balance|couldn't read that", reply)
    return said if not understood or empty else f"{reply}\n\n{said}"
