"""Careful reading of an owner's message, before anything becomes an entry slip.

Three jobs, all plain rules:
1. expand_numbers: "1.5k", "2 hazaar", "paanch sau", "2.5 lakh" -> plain figures.
2. find_date: the day the owner named, in English or Hinglish.
3. event_kind / leftover_numbers: is this something that happened, and has every number in
   the message been used? If not, the app asks instead of preparing a slip that is wrong.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import Decimal

from app.clock import today as _today

# The words a shop counts in. "g" and "ml" are for goods counted in kg or litres (500 g is 0.5 kg).
UNIT = (r"cartons?|ctns?|bags?|tins?|packs?|packets?|pkts?|box(?:es)?|cases?|sacks?|kgs?|kilos?|kilograms?|litres?|liters?|ltrs?|"
        r"units?|pieces?|pcs|nos|bottles?|btls?|dozens?|darjan|jars?|pouch(?:es)?|bundles?|rolls?|trays?|cans?|cups?|crates?|"
        r"sachets?|strips?|grams?|gms?|g|ml")

# ---------------------------------------------------------------- numbers --
WORD_NUM = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "che": 6,
    "saat": 7, "sat": 7, "aath": 8, "aat": 8, "nau": 9, "das": 10, "dus": 10, "gyarah": 11, "barah": 12, "baarah": 12,
    "pandrah": 15, "bees": 20, "bis": 20, "pachees": 25, "pachis": 25, "tees": 30, "chalis": 40, "chaalis": 40,
    "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
    "dedh": Decimal("1.5"), "dhai": Decimal("2.5"), "dhaai": Decimal("2.5"), "adhai": Decimal("2.5"),
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
}
MULT = {"k": 1000, "thousand": 1000, "hundred": 100, "sau": 100, "lakh": 100000, "lakhs": 100000, "lac": 100000,
        "lacs": 100000, "crore": 10000000, "crores": 10000000, "karod": 10000000}
_HAZAAR = r"ha[zj]aa?r"
_MULTS = rf"(?:{'|'.join(sorted(MULT, key=len, reverse=True))}|{_HAZAAR})"
_WORDS = "|".join(sorted(WORD_NUM, key=len, reverse=True))
_FIG = r"\d[\d,]*(?:\.\d+)?"
_PAIR = rf"(?:(?:saadhe|sadhe|saade|sade)\s+)?(?:{_FIG}\s*|(?:{_WORDS})\s+){_MULTS}\b"
_SEQ = re.compile(rf"(?<![\w.,])(?:{_PAIR})(?:\s+(?:and\s+)?{_PAIR})*", re.IGNORECASE)
_ONE = re.compile(rf"(?:(saadhe|sadhe|saade|sade)\s+)?({_FIG}|{_WORDS})\s*({_MULTS})\b", re.IGNORECASE)
# a spoken count right before a unit: "paanch bori", "five bags"
_COUNT = re.compile(rf"\b({_WORDS})(?=\s+(?:{UNIT}|bori|"
                    r"boriyan|katta|katte|peti|petiyan|dabba|dabbe|dibba|dibbe)\b)", re.IGNORECASE)


def _plain(n: Decimal) -> str:
    return str(int(n)) if n == n.to_integral() else format(n.normalize(), "f")


def expand_numbers(text: str) -> str:
    """'1.5k' -> '1500', '2 hazaar paanch sau' -> '2500'. Figures without a unit are left alone."""
    def seq(m: re.Match) -> str:
        parts = []
        for p in _ONE.finditer(m.group(0)):
            w = p.group(2).lower()
            n = Decimal(w.replace(",", "")) if w[0].isdigit() else Decimal(WORD_NUM[w])
            if p.group(1):
                n += Decimal("0.5")
            mult = MULT.get(p.group(3).lower(), 1000)
            parts.append((n * mult, mult))
        after = m.string[m.end():]
        rupees = (max(x for _, x in parts) >= 1000 and re.search(r"(?:k|lakhs?|lacs?|crores?)$", m.group(0), re.IGNORECASE)
                  and not re.search(r"(?:₹|rs\.?|inr|@|\bat)\s*$", m.string[:m.start()], re.IGNORECASE)
                  and not re.match(r"\s*(?:rs\b|rupees|rupaye|bags?|tins?|cartons?|packets?|packs?|box|kgs?|litres?|pieces?|units?|bori|peti)",
                                   after, re.IGNORECASE))            # nobody says "5k" for bags of sugar
        sign = "₹" if rupees else ""
        if all(parts[i][1] > parts[i + 1][1] for i in range(len(parts) - 1)):
            return sign + _plain(sum((v for v, _ in parts), Decimal("0")))
        return " ".join(_plain(v) for v, _ in parts)
    out = _SEQ.sub(seq, text)
    out = re.sub(r"\b(\d+)\s+(?:dozens?|darjan)\s+(?=(?:bags?|tins?|cartons?|packets?|packs?|box|pieces?|bottles?)\b)",
                 lambda m: f"{int(m[1]) * 12} ", out, flags=re.IGNORECASE)
    return _COUNT.sub(lambda m: _plain(Decimal(WORD_NUM[m.group(1).lower()])), out)


# ------------------------------------------------------------------ dates --
MONTHS = {n.lower(): i for i, n in enumerate(calendar.month_abbr) if n}
MONTHS.update({n.lower(): i for i, n in enumerate(calendar.month_name) if n})
MONTHS["sept"] = 9
_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_DAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
         "somvar": 0, "somwar": 0, "mangalvar": 1, "mangalwar": 1, "budhvar": 2, "budhwar": 2, "guruvar": 3, "guruwar": 3,
         "shukravar": 4, "shukrawar": 4, "shanivar": 5, "shaniwar": 5, "ravivar": 6, "raviwar": 6, "itvar": 6, "itwar": 6}
_KO = r"(?:\s+(?:ko|ka|ki|ke)\b)?"
_DM = re.compile(rf"(?:\bon\s+|\bdated?\s+)?\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MON})\b\.?(?:,?\s*(20\d\d)\b)?{_KO}", re.IGNORECASE)
_MD = re.compile(rf"(?:\bon\s+|\bdated?\s+)?\b({_MON})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*(?:bags?|tins?|cartons?|kg|bori))"
                 rf"(?:,?\s*(20\d\d)\b)?{_KO}", re.IGNORECASE)
_NUMERIC = re.compile(rf"(?:\bon\s+|\bdated?\s+)?(?<![\d/.-])(\d{{1,2}})[/-](\d{{1,2}})(?:[/-](20\d\d|\d\d))?(?![\d/-]){_KO}", re.IGNORECASE)
_ISO = re.compile(r"(?:\bon\s+)?\b(20\d\d)-(\d\d)-(\d\d)\b")
_AGO = re.compile(r"\b(\d{1,2})\s*(?:days?\s+(?:ago|back)|din\s+(?:pehle|pahle|pehele))\b", re.IGNORECASE)
_DBY = re.compile(r"\b(?:the\s+)?day\s+before\s+yesterday(?:'s)?\b|\bparson?\b(?:\s+(?:ki|ka|ke|ko)\b)?", re.IGNORECASE)
_YDAY = re.compile(r"\byesterday\b|\bkal\b", re.IGNORECASE)
_WEEKDAY = re.compile(rf"(?:\b(?:on|last)\s+)?\b({'|'.join(_DAYS)})\b{_KO}", re.IGNORECASE)


class BadDate(ValueError):
    """Shown to the owner as it is."""


def _make(y: int, m: int, d: int) -> date:
    try:
        return date(y, m, d)
    except ValueError:
        raise BadDate("That date doesn't exist. Please check the day and month.") from None


def _recent(m: int, d: int, now: date) -> date:
    """A date without a year: the latest one that isn't after today."""
    day = _make(now.year, m, d) if not (m == 2 and d == 29) else None
    if day is None or day > now + timedelta(days=1):
        return _make(now.year - 1, m, d)
    return day


def find_date(text: str) -> tuple[date | None, str]:
    """The day the owner named, and the message without it. 'yesterday'/'today' stay in the text."""
    now = _today()

    def cut(m: re.Match) -> str:
        return text[:m.start()] + " " + text[m.end():]

    if (m := _ISO.search(text)):
        return _make(int(m[1]), int(m[2]), int(m[3])), cut(m)
    if (m := _DM.search(text)):
        mon = MONTHS[m[2].lower()]
        return (_make(int(m[3]), mon, int(m[1])) if m[3] else _recent(mon, int(m[1]), now)), cut(m)
    if (m := _MD.search(text)):
        mon = MONTHS[m[1].lower()]
        return (_make(int(m[3]), mon, int(m[2])) if m[3] else _recent(mon, int(m[2]), now)), cut(m)
    if (m := _NUMERIC.search(text)):
        d, mon = int(m[1]), int(m[2])
        if mon > 12 or d > 31 or d == 0 or mon == 0:
            raise BadDate("I read dates as day/month, like 03/12 for 3 December. Please check that date.")
        if m[3]:
            y = int(m[3]) if len(m[3]) == 4 else 2000 + int(m[3])
            return _make(y, mon, d), cut(m)
        return _recent(mon, d, now), cut(m)
    if (m := _AGO.search(text)):
        return now - timedelta(days=int(m[1])), cut(m)
    if (m := _DBY.search(text)):
        return now - timedelta(days=2), cut(m)
    if _YDAY.search(text):
        return now - timedelta(days=1), text
    if (m := _WEEKDAY.search(text)):
        back = (now.weekday() - _DAYS[m[1].lower()]) % 7
        return now - timedelta(days=back), cut(m)
    if re.search(r"\b(today|aaj)\b", text, re.IGNORECASE):
        return now, text
    return None, text


_LAST = r"(?:last|past|pichhle|pichle|pichhli|pichli|guzre)"
_LAST_N = re.compile(rf"\b(?:in\s+|over\s+|for\s+)?(?:the\s+)?{_LAST}\s+(\d{{1,3}})\s*(days?|din|weeks?|hafte|hafton|months?|mahine|mahino)\b(?:\s+(?:mein|me|ka|ki|ke)\b)?",
                     re.IGNORECASE)
_NAMED = [("last_week", rf"{_LAST}\s+(?:week|hafte|hafta)"), ("this_week", r"(?:this|is|iss)\s+(?:week|hafte|hafta)"),
          ("last_month", rf"{_LAST}\s+(?:month|mahine|mahina)"), ("this_month", r"(?:this|is|iss)\s+(?:month|mahine|mahina)"),
          ("last_year", rf"{_LAST}\s+(?:year|saal)"), ("this_year", r"(?:this|is|iss)\s+(?:year|saal)")]
# "may", "mar" and "march" are also ordinary words: they are months only beside "in", "mein", "sales" or a year
_MONTH_NAME = re.compile(rf"\b(?:in|during|for|of)\s+(?:the\s+month\s+of\s+)?({_MON})\b\.?(?:,?\s*(20\d\d)\b)?|"
                         rf"\b({_MON})\b\.?(?:,?\s*(20\d\d)\b|(?=\s+(?:mein|me|ka|ki|ke|mahine|month|sales?|expenses?|bikri|kharch\w*)\b))|"
                         rf"\b((?!may\b|mar\b|march\b)(?:{_MON}))\b", re.IGNORECASE)
# 2026 on its own may well be rupees ("sale 2026"), so a year needs "in" or "mein" beside it
_YEAR = re.compile(r"\bin\s+(20[1-4]\d)\b(?=\s*(?:\?|$))|\b(20[1-4]\d)\s+(?:mein|me)\b", re.IGNORECASE)


def find_period(text: str) -> tuple[dict[str, str], str] | None:
    """The stretch of time a question is about, as arguments for the tools, and the question without it."""
    now = _today()

    def cut(m: re.Match) -> str:
        return text[:m.start()] + " " + text[m.end():]

    def between(s: date, e: date) -> dict[str, str]:
        return {"start_date": s.isoformat(), "end_date": e.isoformat()}
    if (m := _LAST_N.search(text)):
        n = int(m[1]) * {"d": 1, "w": 7, "h": 7, "m": 30}[m[2][0].lower()]
        return between(now - timedelta(days=max(n, 1) - 1), now), cut(m)
    for name, rx in _NAMED:
        if (m := re.search(rf"\b(?:in\s+)?{rx}\b(?:'s)?(?:\s+(?:mein|me|ka|ki|ke)\b)?", text, re.IGNORECASE)):
            return {"period": name}, cut(m)
    day, rest = find_date(text)
    if day is not None:
        if (m := re.search(r"\b(?:today|aaj|yesterday|kal)\b(?:'s)?", text, re.IGNORECASE)) and rest == text:
            rest = cut(m)
        return between(day, day), rest
    if (m := _MONTH_NAME.search(text)):
        mon, y = MONTHS[(m[1] or m[3] or m[5]).lower()], m[2] or m[4]
        year = int(y) if y else now.year - (mon > now.month)
        return between(date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])), cut(m)
    if (m := _YEAR.search(text)):
        return between(date(int(m[1] or m[2]), 1, 1), date(int(m[1] or m[2]), 12, 31)), cut(m)
    return None


# ------------------------------------------- did it happen, or is it a question or plan? --
_COMMAND = re.compile(r"^\s*(?:please\s+)?(?:record|add|enter|log|note|save)\b", re.IGNORECASE)
_QUESTION = re.compile(r"\?\s*$|^\s*(?:kya|has|did|does|do|is|are|was|were|when|why|who|whom|which|how|what|where|"
                       r"have\s+(?:i|we|they|you))\b|\bkya\s*[.!]*\s*$|\bkya\s*\?", re.IGNORECASE)
_NEGATIVE = re.compile(r"\b(?:not|nahi|nahin|nahee|never|didnt|hasnt|havent|dont|wont)\b|n['’]t\b", re.IGNORECASE)
_PLAN = re.compile(r"\b(?:will|going to|gonna|need to|needs to|have to|has to|want to|wants to|must|plan to|promised|promises|promise|expecting|remind me|"
                   r"tomorrow|next (?:week|month)|dega|degi|denge|dunga|doonga|dungi|doongi|lunga|loonga|karunga|karungi|"
                   r"karenge|karega|karegi|karna hai|karni hai|milega|milegi|milenge|aayega|aayegi|aayenge|bhejega|"
                   r"bhejunga|yaad dila\w*)\b", re.IGNORECASE)
_UNPAID = re.compile(r"\b(?:due|pending|unpaid|dena hai|deni hai|bharna hai|baki hai|baaki hai|aaya|aayi|aa gaya|aa gayi|"
                     r"has come|came)\b", re.IGNORECASE)
_PAID = re.compile(r"\b(?:paid|pay kiya|gave|spent|diya|diye|dia|de di|di|bhara|bhar diya|kiya|laga|lage|kharch\w*)\b", re.IGNORECASE)


def event_kind(original: str, english: str) -> str:
    """'happened', 'question', 'negative', 'plan', 'wrong' (a slip-up being reported) or 'unpaid' (a bill
    that has only arrived)."""
    both = (original, english)
    if re.search(r"\b(wrong|mistake|mistakenly|galat|galti|by error)\b", " ".join(both), re.IGNORECASE):
        return "wrong"
    if any(_NEGATIVE.search(x) for x in both):
        return "negative"
    if any(_PLAN.search(x) for x in both):
        return "plan"
    if not _COMMAND.search(original) and any(_QUESTION.search(x) for x in both):
        return "question"
    if _UNPAID.search(original) and not _PAID.search(original):
        return "unpaid"
    return "happened"


# "Sharma ne 5000 diye, baki 31000": the part after baki is a remark, not another entry.
_REMARK = re.compile(r"^(.*\d.*?)[,;.]?\s+(?:aur\s+|and\s+|now\s+|ab\s+)?(?<!old )(?<!purana )(?<!purane )(?<!pichla )"
                     r"(?:baki|baaki|balance|remaining|rest)\b.*$", re.IGNORECASE)
_MONEY_VERB = re.compile(r"\b(?:diye|diya|dia|paid|received|mile|mila|aaye|jama|bheje|bheja|got)\b", re.IGNORECASE)


# "Sold 5 bags to Sharma, he will pay later": the sale happened, the rest is a remark
_LATER = re.compile(r"^(.*\b(?:sold|gave|becha|diya|di)\b.*\d.*?|.*\d.*?\b(?:sold|becha|diya|di)\b.*?)[,.]?\s+(?:he|she|they|paise|paisa|payment)\s+"
                    r"(?:will|baad|later|kal)\b.*$", re.IGNORECASE)


def drop_remark(text: str) -> str:
    if (later := _LATER.match(text)) and "?" not in text:
        return later.group(1)
    m = _REMARK.match(text)
    return m.group(1) if m and _MONEY_VERB.search(m.group(1)) and "?" not in text else text


# ------------------------------------------------- has every number been used? --
_IGNORE = [
    re.compile(r"\b(?:inv|bill|ob\d*|bal\d*)-[\w-]+", re.IGNORECASE),                        # invoice numbers
    re.compile(r"\b(?:no|number|ref|utr|txn|id)\b\.?\s*[:#]?\s*\w*\d[\w-]*|#\s*\d+", re.IGNORECASE),       # cheque no 123456
    re.compile(r"(?:\+?91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b"),                                  # phone
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:days?|weeks?|months?|years?|din|hafte|mahine|people|persons?|customers?|bills?|grahak|staff|helpers?|am|pm|baje)\b",
               re.IGNORECASE),
    re.compile(rf"\b(?:{_MON})\s+20\d\d\b", re.IGNORECASE),                                      # rent for Dec 2026
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:kg|kgs|gm?|gms|grams?|l|litres?|liters?|ml)\s+(?:wal[aei]\s+)?"
               r"(?=(?:bags?|tins?|cartons?|packets?|packs?|box(?:es)?|bottles?|pouch(?:es)?|sacks?)\b)", re.IGNORECASE),  # 50 kg bags
]
_NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)")


def numbers_in(text: str) -> list[Decimal]:
    for rx in _IGNORE:
        text = rx.sub(" ", text)
    return [Decimal(n.replace(",", "")) for n in _NUMBER.findall(text)]


def leftover_numbers(text: str, used: list) -> list[Decimal]:
    """Numbers in the message that the entry doesn't account for."""
    left = numbers_in(text)
    for u in used:
        if u is None:
            continue
        d = Decimal(str(u))
        if d in left:
            left.remove(d)
    return left
