"""Guardrail: every rupee amount an AI answer states must be traceable.

A figure is traceable if it appears in this turn's tool results or in earlier
(already checked) answers; the owner's own figures may be said back to them. Language models
sometimes add up or invent figures; this catches that before the user sees it.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from app.engine.summary import inr

_AMOUNT = re.compile(
    r"(-)?\s?(?:₹|\$|rs\.?\s?|inr\s?)\s?(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|l\b|crores?|cr\b|k\b)?"
    r"|(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|thousand|hazaa?r|rupees?|rupaye|rupaiya|inr|rs\b|dollars?|/-)",
    re.IGNORECASE,
)
_UNITS = {"l": 100000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000,
          "cr": 10000000, "crore": 10000000, "crores": 10000000, "k": 1000, "thousand": 1000, "hazar": 1000, "hazaar": 1000}


def amounts_in(text: str) -> list[tuple[Decimal, bool]]:
    """(value, approximate?) for each money amount written in text."""
    out = []
    for m in _AMOUNT.finditer(text or ""):
        num, unit = (m.group(2), m.group(3)) if m.group(2) else (m.group(4), m.group(5))
        try:
            v = Decimal(num.replace(",", ""))
        except InvalidOperation:
            continue
        approx = False
        if unit:
            v *= _UNITS.get(unit.lower(), 1)
            approx = True
        out.append((abs(v), approx))
    return out


def _numbers(obj: Any) -> Iterable[Decimal]:
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _numbers(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _numbers(v)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        yield abs(Decimal(str(obj)))
    elif isinstance(obj, str):
        s = obj.replace("₹", "").replace(",", "").strip().lstrip("-")
        if re.fullmatch(r"\d+(\.\d+)?", s):
            yield Decimal(s)
        else:
            for v, _ in amounts_in(obj):
                yield v


_WRITTEN_DATE = re.compile(r"\b\d{1,2}(?:st|nd|rd|th)?[\s-]+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?(?:[\s-]+\d{2,4})?\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b|"
                           r"\b\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b|\b(?:19|20)\d\d(?:-\d\d)?\b|\b\d{1,2}:\d\d\s*(?:am|pm)?\b(?!\d)|\b\d{1,2}\.\d\d\s*(?:am|pm)\b|\b(?:\d{1,2}|two|three|four|six|twelve|teen|do)\s+(?:months?|weeks?|ways?|steps?|things?|mahine|hafte)\b|\b\d{1,2}\s*(?:am|pm|baje)\b", re.IGNORECASE)
_LIST_MARK = re.compile(r"^\s*\d{1,2}[.)]\s", re.MULTILINE)
_EXAMPLE = re.compile(r"\b(?:for example|e\.g\.|such as|jaise|you can (?:say|ask|type)|try (?:saying|asking)|udaharan)\b[^\n]*", re.IGNORECASE)
_REPEATS_OWNER = re.compile(r"\b(?:you (?:said|mentioned|asked|told|typed|wrote)|aapne|as you|if|agar|would|instead|not|nahi|isn't|doesn't|don't|can't|couldn't|above|below|over|under|limit|level|whether|entry|slip|record)\b", re.IGNORECASE)


_COUNTS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _plain(reply: str) -> str:
    """The reply with its figures in digits: "₹**47,250**", "two lakh rupees" and "पचास हज़ार" are all read."""
    from app.chat import reading
    from app.chat.hinglish import transliterate
    t = re.sub(r"[*_`]", "", reply)
    if re.search(r"[\u0900-\u097F]", t):
        t = transliterate(t)
    t = _LIST_MARK.sub(" ", _EXAMPLE.sub(" ", t))
    t = re.sub(r"\b(?:" + "|".join(_COUNTS) + r")\b(?=\s+(?:\w+\s+)?(?:customers?|suppliers?|items?|entries|invoices?|bills?|people|bags?|cartons?|tins?|packs?|packets?|kg|days?)\b)", lambda m: str(_COUNTS[m[0].lower()]), t, flags=re.IGNORECASE)
    return reading.expand_numbers(_WRITTEN_DATE.sub(" ", t))


def _lengths(obj: Any) -> Iterable[int]:
    """How many rows a list has is a figure too ("3 customers owe you")."""
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _lengths(v)
    elif isinstance(obj, list):
        yield len(obj)
        for v in obj:
            yield from _lengths(v)


def _facts(obj: Any, name: str = "", out: dict[str, set[Decimal]] | None = None) -> dict[str, set[Decimal]]:
    """Which figures the lookups gave for each person and item: {"sharma stores": {36000, ...}}."""
    out = {} if out is None else out
    if isinstance(obj, dict):
        name = next((str(obj[k]).lower() for k in ("party", "item", "name") if isinstance(obj.get(k), str) and obj[k]), name)
        if name:
            out.setdefault(name, set()).update(_numbers({k: v for k, v in obj.items() if not isinstance(v, (list, dict)) or k in ("outstanding", "balance", "owes_you", "you_owe", "amount", "paid", "sales_total", "quantity", "received_total")}))
        for v in obj.values():
            _facts(v, name, out)
    elif isinstance(obj, list):
        for v in obj:
            _facts(v, name, out)
    return out


def _total_under(obj: Any, keys: tuple[str, ...]) -> set[Decimal]:
    got: set[Decimal] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            got |= set(_numbers(v)) if k in keys else _total_under(v, keys)
    elif isinstance(obj, list):
        for v in obj:
            got |= _total_under(v, keys)
    return got


_MONTH = {m: n for n, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_DAY_MONTH = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.IGNORECASE)


def _today():
    from app.clock import today
    return today()


def _rows(obj: Any) -> Iterable[dict]:
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _rows(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _rows(v)


def mixed_up(reply: str, tool_calls: list[dict[str, Any]], names: Iterable[str] = ()) -> str | None:
    """A true figure on the wrong name, the wrong way round, or a "none" that isn't so. Why, or None."""
    outs = [c.get("output", {}) for c in tool_calls]
    text = _plain(reply)
    facts: dict[str, set[Decimal]] = {}
    for o in outs:
        _facts(o, "", facts)
    called: dict[str, str] = {}                            # "sharma" -> "sharma stores", when only one starts so
    for n in facts:
        called[n] = n
        first = n.split()[0]
        if sum(1 for x in facts if x.split()[0] == first) == 1 and len(first) > 2:
            called[first] = n
        last = n.split()[-1]
        if sum(1 for x in facts if x.split()[-1] == last) == 1 and len(last) > 2:
            called.setdefault(last, n)
    everything = {f for v in facts.values() for f in v}
    low_list = next(({str(r.get("item", "")).lower() for r in _rows(c.get("output", {})) if "item" in r} for c in tool_calls if c.get("name") == "get_low_stock"), None)
    for line in re.split(r"(?<=[.!?])\s+|\n|;|,\s|\s+(?:and|aur|while|but)\s+", text):
        low = line.lower()
        here = {called[w] for w in sorted(called, key=len, reverse=True) if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low)}
        figures = [v for v, _ in amounts_in(line)] + [Decimal(m[1].replace(",", "")) for m in re.finditer(r"(?<![\w.,/-])(\d[\d,]*(?:\.\d+)?)\s*(?:bags?|cartons?|tins?|kg|packs?|packets?|pieces?|bottles?|boxes|trays?|dozen|jars?)\b", line)]
        if len(here) == 1 and figures and not re.search(r"\b(?:total|all|everyone|together|if|would|limit)\b", low):
            own = facts[next(iter(here))]
            if all(any(abs(f - k) <= 1 for k in everything) for f in figures) and not any(abs(f - k) <= max(Decimal(1), f / 100) for f in figures for k in own):
                return "a figure on the wrong name"
        if len(here) == 1 and re.search(r"\b(?:finished|none\s+left|out\s+of\s+stock|khatam|nothing\s+left|no\s+\w+\s+left)\b", low):
            stock = [o for o in outs if str(o.get("item", "")).lower() in here and "quantity" in o] + [r for o in outs for k in ("items", "low_stock", "all_items", "stock") if isinstance(o.get(k), list) for r in o[k] if isinstance(r, dict) and str(r.get("item", "")).lower() in here and "quantity" in r]
            if any(re.match(r"\d", str(r["quantity"])) and Decimal(str(r["quantity"]).replace(",", "")) > 0 for r in stock):
                return "said an item is finished when it isn't"
        ours, theirs = _total_under(outs, ("customers_owe_you", "total_to_collect")), _total_under(outs, ("you_owe_suppliers",))
        money = [v for v, _ in amounts_in(line)]
        for said, right, wrong in ((r"\bcustomers?\s+owe\b|\bowes?\s+you\b", ours, theirs), (r"\b(?:you|u)\s+owe\b", theirs, ours)):
            if right and re.search(said, low) and not here and money and any(any(abs(f - k) <= 1 for k in wrong) and not any(abs(f - k) <= 1 for k in right) for f in money):
                return "a total the wrong way round"
        if low_list is not None and re.search(r"\brunning\s+low\b|\bis\s+low\b|\bneeds?\s+(?:a\s+)?reorder", low) and not re.search(r"\bnot\b|n't\b", low) and \
                any(len(n) < 40 and re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", low) and n.lower() not in low_list for n in names):
            return "said an item is low when it isn't"
        who = next(iter(here)) if len(here) == 1 else ""
        bills = {str(r.get("party", "")).lower() for o in outs for r in (o.get("unpaid_purchase_bills") or []) if isinstance(r, dict)} | {str(o.get("party", "")).lower() for o in outs if "you_owe" in o}
        dues = {str(r.get("party", "")).lower() for o in outs for k in ("unpaid_sales_invoices", "follow_ups") for r in (o.get(k) or []) if isinstance(r, dict)} | {str(o.get("party", "")).lower() for o in outs if "owes_you" in o}
        if who and (who in bills and who not in dues and re.search(r"\bowes?\s+you\b", low) or who in dues and who not in bills and re.search(r"\byou\s+owe\b", low)):
            return "who owes whom, the wrong way round"
        rows = {str(r["item"]).lower(): r for o in outs for r in _rows(o) if "item" in r and ("below_reorder_level" in r or "short_by" in r)}
        if who in rows:
            short = bool(rows[who].get("below_reorder_level", "short_by" in rows[who]))
            if re.search(r"\b(?:running\s+low|is\s+low|below\s+(?:the\s+|its\s+)?reorder|kam\s+hai)\b", low) and not re.search(r"\bnot\b|\bnahi\b|n't\b", low) and not short:
                return "said an item is low when it isn't"
            if re.search(r"\b(?:is\s+fine|above\s+(?:the\s+|its\s+)?reorder|enough|plenty)\b", low) and not re.search(r"\bnot\b|n't\b", low) and short:
                return "said an item is fine when it's low"
        if who and re.search(r"\b(?:the\s+most|most\b|highest|biggest|largest|best\s+sell\w*|sabse\s+(?:zyada|bada))\b", low):
            group: dict[str, Decimal] = {}
            for o in outs:
                for k in ("unpaid_sales_invoices", "unpaid_purchase_bills") if who in dues | bills else ("items",):
                    for r in (o.get(k) or []) if isinstance(o.get(k), list) else []:
                        n, v = str(r.get("party") or r.get("item") or "").lower(), next(iter(_numbers(r.get("outstanding", r.get("quantity_sold", r.get("sold", 0))))), Decimal(0)) if isinstance(r, dict) else Decimal(0)
                        group[n] = group.get(n, Decimal(0)) + v
            if group.get(who) is not None and group[who] < max(group.values()) and not re.search(r"\b(?:overdue|late|deri|days)\b", low):
                return "the wrong one called the most"
    for o in outs:
        for a, b, said in (("money_in", "money_out", r"money\s+in|came\s+in|received"), ("money_out", "money_in", r"money\s+out|went\s+out|spent")):
            right, wrong = _total_under(o, (a,)), _total_under(o, (b,))
            for m in re.finditer(rf"\b(?:{said})\b\W*(?:was\s+|is\s+|of\s+|about\s+)?((?:₹|rs\.?)\s*\d[\d,]*(?:\.\d+)?)|((?:₹|rs\.?)\s*\d[\d,]*(?:\.\d+)?)\s+(?:{said})\b", text, re.IGNORECASE):
                f = next((v for v, _ in amounts_in(m[1] or m[2])), None)
                if f is not None and right and any(abs(f - k) <= 1 for k in wrong) and not any(abs(f - k) <= 1 for k in right):
                    return "money in and money out swapped"
    days = set(re.findall(r"\d{4}-\d\d-\d\d", str(outs)))
    if days:
        known = {(int(d[8:]), int(d[5:7])) for d in days} | {(int(m[1]), _MONTH[m[2].lower()]) for m in _DAY_MONTH.finditer(f"{outs} {' '.join(names)}")}
        plainly = " ".join(x for x in re.split(r"(?<=[.!?])\s+|\n", reply) if not re.search(r"\b(?:if|would|instead|agar)\b", x, re.IGNORECASE))
        for m in _DAY_MONTH.finditer(re.sub(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!\d)", lambda m: f"{m[2]} {m[1]}" if m[1][:3].lower() in _MONTH else m[0], plainly)):
            d = (int(m[1]), _MONTH[m[2].lower()])
            if d not in known and d != (_today().day, _today().month) and d[0] not in (1, 28, 29, 30, 31):      # first and last days name a period
                return "a date no lookup gave"
    if re.search(r"\b(?:nothing|no\s+items?)\s+(?:is\s+|are\s+)?(?:running\s+)?low\b|\bfully\s+stocked\b", text, re.IGNORECASE) and any(isinstance(o.get(k), list) and o[k] for o in outs for k in ("items", "low_stock") if "reorder" in str(o)) and re.search(r"short_by", str(outs)):
        return "said nothing is low when something is"
    shown = f"{outs} {' '.join(names)}".lower()
    for m in re.finditer(r"\b(?:INV|BILL|OB\d*|BAL\d*)-[\w-]*\w|\bE\d{4,}\b", reply):
        if m[0].lower() not in shown:
            return "an invoice or entry nobody looked up"
    for m in re.finditer(r"\b((?:[A-Z][a-z]+\s+){1,3}(?:Stores?|Traders?|Kirana|Supermart|Agro|Enterprises|Agency|Caterers|Wholesale|Brothers|Sons|Sweets|Hotel))\b", reply):
        words = m[1].lower().split()
        if not any(" ".join(words[i:]) in shown for i in range(len(words) - 1)):
            return "a name that isn't in the book"
    return None


def untraced(reply: str, tool_calls: list[dict[str, Any]], history: list[dict[str, str]]) -> list[str]:
    """Figures in the reply that no lookup, and nothing the owner said, supports.

    What the AI itself put into a lookup proves nothing. The owner's own figure may be repeated back, but not
    turned into a fact about the shop ("does Sharma owe 99,000?" / "yes, Sharma owes ₹99,000")."""
    proof: set[Decimal] = set()
    for c in tool_calls:
        proof.update(_numbers(c.get("output", {})))
        proof.update(Decimal(n) for n in _lengths(c.get("output", {})))
        proof.update(Decimal(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", str(c.get("output", ""))))
    own: set[Decimal] = set()
    for turn in history:
        if "couldn't verify these figures" in turn.get("content", ""):
            continue
        words = _plain(turn.get("content", "")) if turn.get("role") == "user" else turn.get("content", "")
        found = {v for v, _ in amounts_in(words)} | {Decimal(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", words)}
        (own if turn.get("role") == "user" else proof).update(found)
    bad: list[str] = []
    for line in re.split(r"(?<=[.!?])\s+|\n", _plain(reply)):
        money = amounts_in(line)
        rest = _AMOUNT.sub(" ", line)
        # every other figure that stands alone; "INV-104", "E0003" and "A4" are names
        others = [(Decimal(m[0].replace(",", "")), False) for m in re.finditer(r"(?<![\w.,/-])\d[\d,]*(?:\.\d+)?(?![\w/]|[.,-]\d)", rest)]
        repeats = bool(_REPEATS_OWNER.search(line))
        for (value, approx), is_money in [(x, True) for x in money] + [(x, False) for x in others]:
            if value == 0 or (not is_money and value <= 2):
                continue
            tol = value * Decimal("0.01") if approx or (is_money and value >= 10000 and value % 1000 == 0) else Decimal("1") if is_money else Decimal("0.01")      # rounding to the rupee / "₹4.7 lakh"
            if any(abs(value - k) <= tol for k in proof) or (repeats or not is_money) and any(abs(value - k) <= tol for k in own):
                continue
            bad.append(inr(value) if is_money else f"{value.normalize():f}")
    return bad
