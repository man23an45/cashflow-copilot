"""Several items in one sentence: "sold 2 curd and 1 bread to Farida Aunty".

The sentence is split into one whole entry for each item, in the owner's own figures. Each entry still gets its own slip and its
own Confirm. Anything that can't be placed for certain (one price for everything, a word not understood) leaves the sentence
alone, and the usual answer asks for one item at a time."""
from __future__ import annotations

import re

from app.chat import reading
from app.chat.phrases import latin

I = re.IGNORECASE
MOST = 12
_UNIT = rf"(?:{reading.UNIT}|bori|peti|katta|dabba|kilo|cups?)"
_COUNT_BEFORE = re.compile(rf"(?<![\w.₹])(\d+(?:\.\d+)?)\s*({_UNIT}\b)?\s*(?:of\s+|ka\s+|ki\s+|ke\s+)?$", I)
_COUNT_AFTER = re.compile(rf"^\s*(\d+(?:\.\d+)?)\s*({_UNIT}\b)?(?=\s|,|&|\+|$)", I)
_FIG = r"(?:₹|rs\.?)?\s*(\d[\d,]*(?:\.\d+)?)"
_PRICE = re.compile(rf"^\s*(?:(at|@)\s*{_FIG}(?:\s*(?:each|per\s+{_UNIT}))?|{_FIG}\s*(?:each|per\s+{_UNIT}|ke\s+(?:bhav|hisaab)\s+se)|(for)\s*{_FIG}(?:\s*total)?)(?![\w.])", I)
_LOOSE_PRICE = re.compile(rf"\b(?:at|for)\s*{_FIG}(?:\s*(?:each|per\s+{_UNIT}|total))?(?![\w.])", I)
_METHOD = re.compile(r"\b(?:(?:paid|payment)\s+)?(?:by\s+|in\s+|on\s+|via\s+)?(cash|upi|gpay|phonepe|paytm|card)\b(?:\s+(?:se|me|mein|pe|paid))?", I)
_CREDIT = re.compile(r"\bon\s+(?:credit|udha+r)\b|\budha+r(?:\s+(?:pe|par|me|mein))?\b", I)
_OUT = re.compile(r"\b(?:sold|sell|sale|gave|becha|bech\s+diy[ae]|diy[ae]|di)\b", I)
_TOOK = re.compile(r"\b(?:took|bought|liy[ae]|le\s+gay[aei])\b", I)
_IN = re.compile(r"\b(?:received?|got|came|aay[ae]|aaya)\b", I)
_SMALL = re.compile(r"\b(?:and|aur|to|from|ko|ne|se|has|have|i|we|maine|humne|aunty|uncle|bhai|ji|didi|bhaiya|also|bhi|hai|hain|today|aaj|mein|of)\b|[\s,.&+!]", I)


def split(text: str, book, adding: bool = False) -> list[dict[str, str]] | None:
    """One entry for each item, as {"say": whole sentence, "label": "1 bread"}; None when it isn't such a sentence."""
    from app.chat.names import Shield
    if book is not None and not adding and (two := _paid_for(latin(text, book), book)):
        return two
    if book is None or "?" in text or len(text) > 400 or not re.search(r"\d", latin(text, book)) and not re.search(r"\b(?:one|two|three|ek|do|teen)\b", text, I):
        return None
    shield = Shield(book, latin(text, book))               # "Milk 500 ml", "Flat 105": the figures in a name are never a count
    try:
        parts = _split(shield.text, shield.book, adding)
    except reading.BadDate:
        return None                                        # "on 31 Feb": the usual answer says what is wrong
    return shield.open(parts) if parts else None


_PAID_TOO = re.compile(r"[,;]?\s*\b(?:and\s+|aur\s+)?(?:paid|payment\s+done)\s+(?:(?:by|via|in|through)\s+)?(cash|upi|gpay|phonepe|paytm|card|cheque|check|neft|rtgs|bank\s+transfer|online)\b|"
                       r"[,;]\s*(cash|upi|gpay|phonepe|paytm|card|cheque|check|neft|rtgs|bank\s+transfer|online)\s+se\s+(?:diy[ae]|de\s+diy[ae]|pay\s+kiy[ae]|kiy[ae])\b", I)


def _paid_for(text: str, book) -> list[dict[str, str]] | None:
    """"Bought 20 metres linen from Metro for 6200 paid by bank transfer": the goods and the bill first, then that payment."""
    from app.chat.names import Shield
    from app.engine.summary import inr
    from app.ledger import book as L
    if "?" in text or not (m := _PAID_TOO.search(text)) or not _IN.search(text) and not re.search(r"\b(?:bought|purchased?|kharid\w*)\b", text, I):
        return None
    people = [p for p in L.parties_in_text(book, text) if p.kind == "supplier"]
    if len(people) != 1 or len(L.parties_in_text(book, text)) != 1 or re.search(r"\b(?:half|aadh[aei]|part|some|baaki|baki|advance|not|nahi)\b", text, I):
        return None
    goods = re.sub(r"\s+", " ", text[:m.start()] + " " + text[m.end():]).strip(" ,")
    shield = Shield(book, reading.expand_numbers(goods))
    day, rest = reading.find_date(shield.text)
    count = re.findall(rf"(?<![\w.])(\d+(?:\.\d+)?)\s*(?={_UNIT}\b)", rest, I)
    whole = re.findall(rf"\b(?:for|total)\s*{_FIG}(?![\w.])", rest, I)
    each = re.findall(rf"(?:\bat|@)\s*{_FIG}(?:\s*(?:each|per\s+{_UNIT}))?(?![\w.])", rest, I)
    if len(count) != 1 or len(whole) + len(each) != 1 or len(reading.numbers_in(rest)) != 2 or len(L.items_in_text(shield.book, rest)) != 1:
        return None
    from decimal import Decimal
    amount = Decimal(whole[0].replace(",", "")) if whole else Decimal(each[0].replace(",", "")) * Decimal(count[0])
    how = (m[1] or m[2]).lower()
    fig = inr(amount).removesuffix(".00")
    return [{"say": goods, "label": "the goods and the bill"},
            {"say": f"Paid {fig} to {people[0].name} by {'bank transfer' if how in ('neft', 'rtgs', 'online', 'cheque', 'check', 'bank transfer') else how}{f' on {day:%d %b %Y}' if day else ''}", "label": f"{fig} paid to {people[0].name}"}]


def _split(text: str, book, adding: bool) -> list[dict[str, str]] | None:
    from app.ledger import book as L
    t = re.sub(r"\s+", " ", reading.expand_numbers(text)).strip()
    day, rest = reading.find_date(t)
    if day:
        t = re.sub(r"\b(?:day\s+before\s+yesterday|yesterday|today|kal|aaj|parso)\b", " ", rest, flags=I)
    goods = L.item_mentions(book, t)
    if not 2 <= len(goods) <= MOST:
        return None
    for after in (False, True):
        found, cut = [], []
        for n, (a, b, group) in enumerate(goods):
            start = goods[n - 1][1] if n else 0
            stop = goods[n + 1][0] if n + 1 < len(goods) else len(t)
            m = _COUNT_AFTER.match(t[b:stop]) if after else _COUNT_BEFORE.search(t[start:a])
            if not m or after and float(m[1]) > 24:        # "curd 36, bread 45" is more likely two prices
                break
            left, right = (a, b + m.end()) if after else (start + m.start(), b)
            price = ""
            if (p := _PRICE.match(t[right:stop])):
                price = f" for ₹{p[5]}" if p[4] else f" at ₹{p[2] or p[3]} each"
                right += p.end()
            name = group[0].name if len(group) == 1 else t[a:b]
            found.append((m[1], (m[2] or "").strip(), name, price))
            cut.append((left, right))
        if len(found) == len(goods):
            if found[-1][3] and not any(f[3] for f in found[:-1]):
                return None                                # "2 curd and 1 bread for 90": is 90 for the bread, or for everything?
            break
    else:
        return None
    if len({f[2].lower() for f in found}) < len(found):
        return None                                        # the same thing twice: which count is right?
    bare = t
    for left, right in reversed(cut):
        bare = bare[:left] + " " + bare[right:]
    people = L.party_mentions(book, bare)
    if len(people) > 1 or people and len({p.kind for p in people[0][2]}) > 1:
        return None
    who = kind = ""
    if people:
        a, b, group = people[0]
        kind, who = group[0].kind, group[0].name if len(group) == 1 else bare[a:b]
        if len(group) == 1:
            for word in group[0].name.split()[1:]:                # "Farida Aunty" said in full
                if (more := re.match(rf"\s*{re.escape(word)}(?!\w)", bare[b:], I)):
                    b += more.end()
        tail = bare[b:]
        by_them = bool(re.match(r"\s*(?:ji\s+|bhai\s+|aunty\s+)?ne\b", tail, I)) or not re.search(r"\b(?:to|from)\s*$", bare[:a], I) and bool(_TOOK.search(tail))
        from_them = bool(re.search(r"\bfrom\s*$", bare[:a], I) or re.match(r"\s*(?:ji\s+)?se\b", tail, I))
        bare = bare[:a] + " " + tail
    else:
        by_them = from_them = False
    method, credit = _METHOD.search(bare), _CREDIT.search(bare)
    if method and credit:
        return None
    loose = _LOOSE_PRICE.search(bare)
    if loose and not adding:
        return None                                        # one price at the end: for which item?
    for p in (_METHOD, _CREDIT, *([_LOOSE_PRICE] if adding else [])):
        bare = p.sub(" ", bare)
    gave, took, came = _OUT.search(bare), _TOOK.search(bare), _IN.search(bare)
    if sum(map(bool, (gave, took, came))) != 1:
        return None
    if kind == "customer":
        way = "sell" if gave and not by_them and not from_them or took and by_them else None
    elif kind == "supplier":
        way = "receive" if came and not by_them or gave and by_them or took and from_them else None
    else:
        way = "sell" if gave and re.search(r"\b(?:sold|sale|becha|bech)\b", bare, I) else "receive" if came else None
    if way is None or _SMALL.sub("", _IN.sub("", _TOOK.sub("", _OUT.sub("", bare)))).strip():
        return None
    end = (f" by {method[1]}" if method and method[1].lower() != "cash" else " cash" if method else "") + (f" on {day:%d %b %Y}" if day else "")
    out = []
    for qty, unit, name, price in found:
        what = f"{qty} {unit + ' of ' if unit else ''}{name}"
        say = f"Sold {what}{f' to {who}' if who else ''}{price}{end}" if way == "sell" else f"Received {what}{f' from {who}' if who else ''}{price}{end}"
        out.append({"say": say, "label": f"{qty} {unit + ' ' if unit else ''}{name}"})
    return out


_ALSO = re.compile(r"^\s*(?:and|also|plus|aur|saath\s+mein|with\s+that)\b[\s,]*(?:also\s+|bhi\s+)?|[\s,]*\b(?:also|too|bhi)\s*[.!]*\s*$", I)


def more(text: str, before: str, bot: str, book) -> str | None:
    """"And 1 bread" under a sale slip: the same customer, the same day, one more item."""
    said = latin(text, book).strip()
    if "Confirm" not in bot or not _ALSO.search(said) or len(said.split()) > 9:
        return None
    parts = split(f"{before.rstrip(' .')} and {_ALSO.sub('', said).strip(' .')}", book, adding=True)
    return parts[-1]["say"] if parts and len(parts) == 2 else None


def one_at_a_time(history: list[dict], book) -> list[dict]:
    """Earlier sentences with several items are read as the one item whose slip was shown."""
    out, last = [], ""
    for h in history:
        if h["role"] == "user":
            if (parts := split(h["content"], book)):
                h = {**h, "content": parts[0]["say"]}
            elif (whole := more(h["content"], last, out[-1]["content"] if out else "", book)):
                h = {**h, "content": whole}
            last = h["content"]
        out.append(h)
    return out
