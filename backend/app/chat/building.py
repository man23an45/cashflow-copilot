"""An entry told in pieces, or changed after the slip was shown: "sold sugar to Sharma", "3 bags", "2100 each", "yesterday actually".

Each piece goes into the owner's earlier sentence at the one place it fits (a day, a price, a count, a person, an item), and the whole
sentence is then read by the same rules as any other. A piece that fits nowhere is left alone."""
from __future__ import annotations

import re

from app.chat import reading

I = re.IGNORECASE
_ENTRY = re.compile(r"\b(?:sold|bought|took|gave|paid|received?|returned|got|delivered|expired|damaged|diy[ae]|di|liy[ae]|li|bech\w*|aay[aei]|aaya|mil[aei]|bhej\w*|wapas|kharch\w*|sales?|bikri)\b", I)
_LEAD = re.compile(r"^\s*(?:(?:make\s+the\s+date|date|no|nahi|nahin|na|wait|ruko|arre|oh|sorry|oops|galat|galti|wrong|and|aur|ok(?:ay)?|actually|i\s+mean[t]?|matlab|change(?:\s+it)?(?:\s+to)?|make\s+(?:it|that)|it\s+was|it\s+is|it'?s|was|that\s+was|woh?)\b[\s,.]*)+", I)
_TRAIL = re.compile(r"[\s,.]*\b(?:actually|please|pls|instead|not\s+[\w ]+|nahi\s+[\w ]+|tha|the|thi|hai|tha\s+na|kar\s*do|karo|diy[ae]\s+th[aei]|diy[ae]|di|hua(?:\s+tha)?|wala)\s*[.!]*\s*$", I)
_FIG = r"(?:₹|rs\.?)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:rs|rupees|rupaye|/-)?"
_DAY = r"\b(?:day\s+before\s+yesterday|yesterday|today|kal|aaj|parso|narso|tarso)\b"
_PRICE = re.compile(rf"^(?:at|@|for|(?:the\s+)?(?:price|rate|bhav|daam)(?:\s+(?:was|is|hai|tha))?)?\s*{_FIG}\s*(each|apiece|per\s+\w+|a\s+(?:bag|carton|tin|kg|kilo|packet|piece)|ke\s+(?:bhav|hisaab|rate)\s*(?:se|me|mein|par)?|ka\s+(?:bhav|rate)|har\s+ek|ek\s+ka|rate|wal[aei])?$", I)
_COUNT = re.compile(rf"^(\d+(?:\.\d+)?)\s*({reading.UNIT}|bori|boriyan|peti|petiyan|katta|dabba|dabbe|kilo|packets?|packs?)$", I)
_HAS_PRICE = re.compile(rf"(?:\b(?:at|@|for)\s*|@\s*){_FIG}(?:\s*(?:each|per\s+\w+|total))?|{_FIG}\s*(?:each\b|per\s+\w+|ke\s+(?:bhav|hisaab)\s+se)", I)
_HAS_COUNT = re.compile(rf"(?<![\w.₹])(\d+(?:\.\d+)?)(?=\s*(?:{reading.UNIT}|bori|peti|katta|dabba|kilo)\b)", I)


_HOW = r"(?:by\s+|in\s+|on\s+|via\s+)?(?:cash|upi|gpay|phonepe|paytm|card|cheque|nakad)(?:\s+(?:se|me|mein|pe))?"
PAID_HOW = re.compile(rf"(?:(?:s?he|they|customer|usne|unhone)\s+)?(?:has\s+|have\s+)?(?:(?:already\s+)?paid|gave|payment|(?:paise?|paisa)\s+(?:mile|mila|diye|aaye)?|it\s+was|it'?s|())?\s*(?:me\s+|me\s+in\s+)?({_HOW})(?:\s+(?:paid|payment|mila|mile|diy[ae]|di|aaya|kiya|received|(?:de|kar)\s+diy[ae]))?\s*[.!]*", I)


def piece(said: str, before: str, bot: str, book) -> str | None:
    """The earlier sentence with this piece in it, or None when it isn't a piece."""
    if book is not None and before and (named := _which_item(said, before, bot, book)):
        return named
    if book is None or not before or "\n" in before + said:
        return _piece(said, before, bot, book)
    from app.chat.names import Shield
    shield = Shield(book, f"{before}\n{said}")              # "make it 3" must never touch the 400 of "Curd 400 g"
    if not shield.names:
        return _piece(said, before, bot, book)
    a, b = shield.text.split("\n")
    for word, name in shield.names.items():
        bot = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", word, bot, flags=I)
    built = _piece(b, a, bot, shield.book)
    return shield.open(built) if built else None


def _which_item(said: str, before: str, bot: str, book) -> str | None:
    """"Which item do you mean: Milk 500 ml or Milk 1 L?" answered with the name, or just "500 ml" or "1 litre"."""
    from app.chat.names import Shield
    from app.ledger import book as L
    m = re.search(r"(?:Which\s+item\s+do\s+you\s+mean|matlab\s+kis\s+item\s+se\s+hai):\s*(.+?)\?", bot, I)
    if not m or len(said.split()) > 7:
        return None
    options = [o for o in re.split(r"\s+(?:or|ya)\s+|,\s*", m[1]) if any(o == i.name for i in book.items)]
    words = lambda s: set(re.findall(r"\d+(?:\.\d+)?|[a-z]+", re.sub(r"\blit(?:re|er)s?\b|\bltrs?\b", "l", s.lower()).replace("grams", "g").replace("gram", "g")))  # noqa: E731
    spoken = words(said) - {"the", "one", "wala", "wali", "wale", "it", "was", "is", "ka", "ki", "ke", "pack", "packet", "packets", "no", "i", "mean", "matlab", "hai", "ji"}
    fits = [o for o in options if spoken and spoken <= words(o)]
    spots = [(a, b) for a, b, group in L.item_mentions(Shield(book, "").book, before) if len(group) > 1 and {i.name for i in group} >= set(options)]
    if len(fits) != 1 or len(spots) != 1:
        return None
    a, b = spots[0]
    return before[:a] + fits[0] + before[b:]


def _piece(said: str, before: str, bot: str, book) -> str | None:
    from app.chat.hinglish import transliterate
    from app.ledger import book as L
    if book is None or not before or "?" in said or len(said.split()) > 8 or not _ENTRY.search(before) or "?" in before:
        return None
    slip = "Confirm" in bot
    if not slip and not re.search(r"recorded\s+yet|haven't\s+made\s+an\s+entry|darj\s+nahi|entry\s+nahi\s+banayi|How\s+(?:many|much)|Which\s+(?:one|item)|You\s+can\s+ask|Aap\s+kiski|kaun\s?s[ae]|no\s+unpaid|more\s+than\s+the|koi\s+baaki|poochh?\s+sakte", bot, I):
        return None
    raw = re.sub(r"\s+", " ", transliterate(said)).strip(" .!")
    led = bool(_LEAD.match(raw) or re.search(r"\b(?:actually|instead)\W*$|^(?:to|from)\s|\s(?:ko|se)\W*$", raw, I))
    if (m := re.fullmatch(r"(.+?)\s+(?:nahi|nahin|nai)\s+(.+)", raw, I)) and not re.search(r"\d", raw):           # "Reddy nahi Gupta"
        raw, led = m[2], True
    elif (m := re.fullmatch(r"(?:.*?\b(?:was|is)\s+)?(.+?),?\s+not\s+(.+)", raw, I)) and not re.search(r"\d", raw):       # "it was sugar not dal"
        raw, led = m[1], True
    elif (m := re.fullmatch(r"not\s+(.+?),\s*(.+)", raw, I)) and not re.search(r"\d", raw):
        raw, led = m[2], True
    core = _LEAD.sub("", raw)
    core = _TRAIL.sub("", core).strip(" ,.") or core.strip(" ,.")
    from app.chat.phrases import tidy
    old = reading.expand_numbers(tidy(before, book))
    core = reading.expand_numbers(core)
    if not core:
        return None
    on, without = reading.find_date(old)                    # the day is set aside, so its figures are never taken for an amount
    if on:
        old = re.sub(_DAY, " ", without, flags=I).strip(" .")
    built = _fit(old, core, led, slip, bot, before, book)
    if built and on and not reading.find_date(built)[0]:
        built = f"{built.rstrip(' .')} on {on:%d %b %Y}"
    return built


def _count_in(old: str, book):
    """Where the count is: "3 cups of curd", or "3 curd" with no unit said."""
    from app.ledger import book as L
    if (q := _HAS_COUNT.search(old)):
        return q
    from app.chat.names import Shield
    for a, _, _ in L.item_mentions(Shield(book, "").book, old):      # "2 curd" when the book calls it Curd 400 g
        if (q := re.search(r"(?<![\w.₹])(\d+(?:\.\d+)?)(?=\s*$)", old[:a])):
            return q
    if re.search(r"\beach\b|@|\bat\b|\bper\b", old, I):     # "Sold 3 curd to Meena at 35 each": the book calls it Curd 400 g
        return re.search(r"(?:^|\b(?:sold|gave|bought|took|received?|returned|got|delivered|ko|ne|se)\s+)(?<![\w.₹])(\d{1,4}(?:\.\d+)?)(?=\s+(?!(?:rs|rupees?|rupaye|lakh|hazaa?r|thousand|cash|upi|card|days?|din)\b)[A-Za-z]{3,})", old, I)
    return None


def _fit(old: str, core: str, led: bool, slip: bool, bot: str, before: str, book) -> str | None:
    from app.ledger import book as L
    # the one they meant, out of the two we asked about
    if (m := re.search(r"Which\s+one\s+do\s+you\s+mean:\s*(.+?)\?|Aap\s+kiski\s+baat\s+kar\s+rahe\s+hain:\s*(.+?)\?|(?:mean|matlab)[:\s]+(.+?)\?", bot, I)):
        options = [o.strip(" *") for o in re.split(r"\s+(?:or|ya)\s+|,\s*", m[1] or m[2] or m[3])]
        words = {w for w in re.findall(r"[a-z]{3,}", core.lower()) if w not in ("one", "wala", "wali", "the")}
        fits = [o for o in options if words and words & set(re.findall(r"[a-z]{3,}", o.lower()))]
        fits = [o for o in fits if all(w in o.lower() for w in words)] or fits
        spots = L.party_mentions(book, before)
        if len(fits) == 1 and len(spots) == 1:
            a, b, _ = spots[0]
            return before[:a] + fits[0] + before[b:]
    # a day
    day, rest = reading.find_date(core)
    if day and not re.sub(rf"{_DAY}|[\W_]|\b(?:on|ko|ki|ka|baat|it|was|hai|delivered|sold|paid|gave|received|the|diy[ae]|di|th[aei])\b", "", rest, flags=I):
        return f"{re.sub(_DAY, ' ', old, flags=I).strip(' .')} on {day:%d %b %Y}"
    if (m := PAID_HOW.fullmatch(core)) and not m[1]:
        core = m[2]
    # a price and how it was paid, together: "at 36 each cash"
    if (m := re.fullmatch(r"(.*\d.*?)[\s,]+((?:by\s+|in\s+)?(?:cash|upi|gpay|phonepe|paytm|card))", core, I)) and _PRICE.match(m[1]) and _count_in(old, book):
        priced = _fit(old, m[1], led, slip, bot, before, book)
        return _fit(priced, m[2], led, slip, bot, before, book) if priced else None
    if slip and re.fullmatch(r"(?:it'?s\s+|put\s+it\s+)?(?:on\s+)?(?:credit|udha+r)(?:\s+(?:pe|par|me|mein))?", core, I) and re.search(r"\bsold\b|\bbech|\bdiy[ae]\b", old, I):
        return re.sub(r"\s*\b(?:by\s+|in\s+|on\s+|via\s+)?(?:cash|upi|gpay|phonepe|paytm|card)\b(?:\s+(?:se|me|mein|pe)\b)?", "", old, flags=I) + " on credit"
    if (m := re.fullmatch(r"(?:by\s+|in\s+|on\s+|via\s+)?(cash|upi|gpay|phonepe|paytm|card|cheque|nakad)(?:\s+(?:se|me|mein|pe))?", core, I)):
        cut = re.sub(r"\s*\b(?:by\s+|in\s+|on\s+|via\s+)?(?:cash|upi|gpay|phonepe|paytm|card|cheque|nakad)\b(?:\s+(?:se|me|mein|pe)\b)?", "", old, flags=I)
        return f"{cut.rstrip(' .')} {'by ' + m[1] if m[1].lower() != 'cash' or 'sold' not in cut.lower() else m[1]}"
    if (m := _COUNT.match(core)):
        if (q := _count_in(old, book)):
            return old[:q.start(1)] + m[1] + old[q.end(1):]
        items = L.item_mentions(book, old)
        if len(items) == 1 and not reading.numbers_in(old):
            a, b, _ = items[0]
            return f"{old[:a]}{core} {old[a:]}"
        return None
    if (m := _PRICE.match(core)):
        goods = bool(_count_in(old, book) or L.items_in_text(book, old))
        nums = reading.numbers_in(old)
        if goods and _count_in(old, book) and (m[2] or re.match(r"at|@|(?:the\s+)?(?:price|rate|bhav|daam)", core, I) or not led):
            new = f"at ₹{m[1]} each" if m[2] or re.match(r"@|(?:the\s+)?(?:price|rate|bhav|daam)", core, I) else f"{m[1]}"
            if (p := _HAS_PRICE.search(old)):
                if not led and new == m[1]:
                    return None                             # a bare "500" after a priced slip could mean anything
                return f"{old[:p.start()].rstrip()} at ₹{m[1]} each {old[p.end():].lstrip()}".rstrip()
            return f"{old.rstrip(' .')} {new}"
        if not goods and not m[2]:
            if not nums:
                return f"{old.rstrip(' .')} ₹{m[1]}"
            if led and len(nums) == 1:
                return re.sub(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", m[1], old, count=1)
        if led and not m[2] and (q := _count_in(old, book)):               # "make it 5"
            return old[:q.start(1)] + m[1] + old[q.end(1):]
        return None
    # a person or an item, said on its own after "no", "wrong", "actually"
    if led or not slip:
        p_old, p_new = L.party_mentions(book, old), L.party_mentions(book, core)
        name = re.sub(r"^(?:to|from|for)\s+|\s+(?:ko|se|ne)$", "", core, flags=I)
        if slip and len(p_old) == 1 and len(p_new) == 1 and len(p_new[0][2]) == 1 and len(name.split()) <= 4 and not reading.numbers_in(core):
            a, b, who = p_old[0]
            if len(who) == 1 and old[a:].lower().startswith(who[0].name.lower()):
                b = a + len(who[0].name)
            return old[:a] + p_new[0][2][0].name + old[b:]
        i_old, i_new = L.item_mentions(book, old), L.item_mentions(book, core)
        if slip and len(i_old) == 1 and len(i_new) == 1 and not p_new and not reading.numbers_in(core):
            a, b, _ = i_old[0]
            return old[:a] + core[i_new[0][0]:i_new[0][1]] + old[b:]
    return None
