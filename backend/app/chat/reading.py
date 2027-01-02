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
        r"sachets?|strips?|metres?|meters?|mtrs?|grams?|gms?|g|ml")

# ---------------------------------------------------------------- numbers --
def expand_numbers(text: str) -> str:
    """'1.5k' -> '₹1500', '2 hazaar paanch sau' -> '2500', 'twenty five bags' -> '25 bags'. Figures on their own stay as typed."""
    from app.chat import numbers
    return numbers.expand(text, UNIT)


# ------------------------------------------------------------------ dates --
MONTHS = {n.lower(): i for i, n in enumerate(calendar.month_abbr) if n}
MONTHS.update({n.lower(): i for i, n in enumerate(calendar.month_name) if n})
MONTHS["sept"] = 9
_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_DAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
         "somvar": 0, "somwar": 0, "mangalvar": 1, "mangalwar": 1, "budhvar": 2, "budhwar": 2, "guruvar": 3, "guruwar": 3,
         "shukravar": 4, "shukrawar": 4, "shanivar": 5, "shaniwar": 5, "ravivar": 6, "raviwar": 6, "itvar": 6, "itwar": 6}
_KO = r"(?:\s+(?:ko|ka|ki|ke)\b)?"
_DM = re.compile(rf"(?:\bon\s+|\bdated?\s+)?\b(\d{{1,2}})(?:st|nd|rd|th)?[\s-]+(?:of\s+)?({_MON})\b\.?(?:,?[\s-]*(20\d\d)\b|[\s-]*['’](\d\d)\b|-(\d\d)\b)?{_KO}", re.IGNORECASE)
_MD = re.compile(rf"(?:\bon\s+|\bdated?\s+)?\b({_MON})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*(?:bags?|tins?|cartons?|kg|bori))"
                 rf"(?:,?\s*(20\d\d)\b)?{_KO}", re.IGNORECASE)
_NUMERIC = re.compile(rf"(?:\bon\s+|\bdated?\s+)?(?<![\d/.-])(\d{{1,2}})[/-](\d{{1,2}})(?:[/-](20\d\d|\d\d))?(?![\d/-]){_KO}", re.IGNORECASE)
_DOTTED = re.compile(rf"(?:\bon\s+|\bdated?\s+|\bdt\.?\s+)?(?<![\d.])(\d{{1,2}})\.(\d{{1,2}})\.(20\d\d|\d\d)(?![\d.]){_KO}", re.IGNORECASE)
# "on the 28th", "28th ko", "25 tarikh ko": this month's, or last month's if that is still to come
_NTH = re.compile(rf"\b(?:on\s+)?(?:the\s+)?(\d{{1,2}})(?:(?:st|nd|rd|th)\b(?!\s*(?:floor|class|std|standard|block|cross|main|lane|street|road|time|week|half|quarter))|\s*(?:tarikh|tareekh|taarikh|tariq)\b){_KO}", re.IGNORECASE)
_SHORT_DAY = re.compile(rf"\b(?:on|last|this)\s+(mon|tues?|wed|thurs?|fri|sat|sun)\b\.?|\b(budh|shukr)\s+ko\b", re.IGNORECASE)
_TARSO = re.compile(r"\b(?:tarso|tarson|(narso|narson))\b", re.IGNORECASE)
_ISO = re.compile(r"(?:\bon\s+)?\b(20\d\d)-(\d\d)-(\d\d)\b")
_AGO = re.compile(r"\b(\d{1,2})\s*(?:days?\s+(?:ago|back)|din\s+(?:pehle|pahle|pehele))\b", re.IGNORECASE)
_DBY = re.compile(r"\b(?:the\s+)?day\s+before\s+yesterday(?:'s)?\b|\bpars(?:on?|oo?n?)\b(?:\s+(?:ki|ka|ke|ko)\b)?", re.IGNORECASE)
_YDAY = re.compile(r"\byesterday\b|\blast\s+(?:night|evening)\b|\bkal\b|\byday\b", re.IGNORECASE)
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
        y = int(m[3]) if m[3] else 2000 + int(m[4] or m[5]) if m[4] or m[5] else 0
        return (_make(y, mon, int(m[1])) if y else _recent(mon, int(m[1]), now)), cut(m)
    if (m := _MD.search(text)):
        mon = MONTHS[m[1].lower()]
        return (_make(int(m[3]), mon, int(m[2])) if m[3] else _recent(mon, int(m[2]), now)), cut(m)
    if (m := _DOTTED.search(text)):
        return _make(int(m[3]) if len(m[3]) == 4 else 2000 + int(m[3]), int(m[2]), int(m[1])), cut(m)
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
    if (m := _TARSO.search(text)):
        return now - timedelta(days=4 if m[1] else 3), cut(m)
    if _YDAY.search(text):
        return now - timedelta(days=1), text
    if (m := _WEEKDAY.search(text)):
        back = (now.weekday() - _DAYS[m[1].lower()]) % 7
        if not back and re.match(r"\s*last\b", m[0], re.IGNORECASE):
            back = 7                                       # "last Friday", said on a Friday
        return now - timedelta(days=back), cut(m)
    if (m := _SHORT_DAY.search(text)):
        want = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6, "bud": 2, "shu": 4}[(m[1] or m[2]).lower()[:3]]
        return now - timedelta(days=(now.weekday() - want) % 7 or (7 if m[0].lower().startswith("last") else 0)), cut(m)
    if (m := _NTH.search(text)) and 1 <= int(m[1]) <= 31:
        first = now.replace(day=1)
        for _ in range(3):                                 # "the 31st" in a month of 30 days is the month before's
            if int(m[1]) <= calendar.monthrange(first.year, first.month)[1] and first.replace(day=int(m[1])) <= now:
                return first.replace(day=int(m[1])), cut(m)
            first = (first - timedelta(days=1)).replace(day=1)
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
_QUESTION = re.compile(r"\?\s*$|^\s*(?:kya|has|did|does|do(?=\s+(?:i|we|you|they|my|our|the|these|those|any|all|customers?|people|suppliers?)\b)|is|are|was|were|if|when|why|who|whom|which|how|what|where|"
                       r"have\s+(?:i|we|they|you))\b|\bkya\s*[.!]*\s*$|\bkya\s*\?|"
                       r"\b(?:kab|kitn[aei]|kisne|kisko|kiske|kyun?|kyon|kyoon|kaise|kaun\w*|kahan|kaha\s+se)\b|"
                       r"\b(?:check|tell\s+me|see|confirm|verify|know|find\s+out)\s+(?:if|whether)\b|\b(?:right|correct|na|sahi)\s*[?]*\s*$|^\s*agar\b", re.IGNORECASE)
_NEGATIVE = re.compile(r"\b(?:not|nahi|nahin|nahee|nahee?n|nahii|nhi|nhin|nai|never|didnt|dint|hasnt|havent|dont|wont|cant|cannot|couldnt|wouldnt|isnt|wasnt|arent|"
                       r"refus\w*|unable|fail(?:ed|s)?|bounce[ds]?|declined|rejected|denied|denies|forgot|cancell?ed|called\s+off|maaf|waived|"
                       r"mana\s+(?:kar\s*(?:di\w*|do)|kiya)|inkaar|took\s+(?:it|them)\s+back|no\s+(?:payment|sale|sales)|without\s+paying|in\s+vain)\b|n['’]t\b|"
                       r"\b(?:ni|na|mat)\s+(?:diya|di|diye|aaya|aayi|aaye|liya|li|kiya|hua|hui|bhara|becha|bika|mila|mile)\b", re.IGNORECASE)
_PLAN = re.compile(r"\b(?:will|going to|gonna|need to|needs to|have to|has to|want to|wants to|wanted to|must|plan to|planning|promised|promises|promise|expect\w*|remind\w*|"
                   r"yet to|about to|trying to|tried to|almost|nearly|supposed to|agreed to|intends?|might|(?<!\d )(?<!\d)(?<!\dst )(?<!\dnd )(?<!\drd )(?<!\dth )(?<!in )(?<!of )(?<!since )may(?!\s+(?:\d{1,2}|20\d\d)(?:st|nd|rd|th)?\b)|maybe|perhaps|possibly|probably|shayad|i think|i guess|"
                   r"claims?|claimed|says?|said|could have|would have|ask(?:ed|ing|s)?|request\w*|demand\w*|waiting|chasing|"
                   r"tom+or+ow|tmrw|tmr|coming|upcoming|next|by\s+(?:mon|tues|wednes|thurs|fri|satur|sun)day|budget|target|estimate\w*|quotation|quote|enquiry|inquiry|usually|normally|generally|last time|"
                   r"every\s+(?:day|week|month)|monthly|every time|"
                   r"[dl]eg[ai]|[dl]enge|(?!omega\b)\w{2,}(?:[uo]+ng[ai]|enge|aega|aegi|yega|yegi|ega|egi)|hog[aei]|honge|hote?\s+to|hoti\s+to|hota\s+to|"
                   r"(?:karna|karni|karne|dena|deni|dene|lena|leni|lene|bharna|bharni|bhejna|bhejni|aana|aani|aane|jaana|jana|hona|honi|kharidna|bechna|mangwana)\s+(?:hai|hain|padega|padegi|padta|chahiye|baaki|baki|tha|thi)|"
                   r"chahiye|bhar\s+(?:do|dena|dijiye)|bharwa\s+do|hone\s+wal[aei]|jaane\s+wal[aei]|yaad dila\w*|maa?ng(?:e|a|i|rahe|raha|te|ta)?\s+(?:the|tha|thi|rah[aei]|hain?)|wants?)\b", re.IGNORECASE)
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
_LATER = re.compile(r"^(.*\b(?:sold|gave|becha|diya|di|bought|took|liya|li|purchased)\b.*\d.*?|.*\d.*?\b(?:sold|becha|diya|di|liya|li)\b.*?)[,.]?\s+(?:and\s+|aur\s+|but\s+)?(?:(?:he|she|they|paise|paisa|payment|money)\s+(?:will|baad|later|kal)\b|will\s+(?:pay|give)\b|pay(?:ment)?\s+later\b|baad\s+(?:me|mein)\s+(?:dega|degi|denge|paise)\b)(?!.*\d).*$", re.IGNORECASE)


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
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:days?|weeks?|months?|years?|din|hafte|mahine|people|persons?|customers?|bills?|grahak|staff(?!\s+(?:salary|salaries|wages|pagar|tankhwah|tankha|lunch|tea|advance)\b)|helpers?(?!\s+(?:salary|wages|pagar|tankhwah|tankha)\b)|am|pm|baje)\b",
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
