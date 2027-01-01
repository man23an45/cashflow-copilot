"""The stretch of time a question is about, or an honest "I didn't get the dates".

The old way was to answer for today, or the last 30 days, when the words weren't understood: a confident answer to a
different question. Here every time word must be used. What isn't read comes back as `problem`, and the app asks."""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import NamedTuple

from app.chat import reading
from app.clock import today

I = re.IGNORECASE
_MON = reading._MON
ASK = ("I didn't understand the dates in that question, so I haven't guessed. Please say it like **in December**, **last month**, **on 28 Dec** or "
       "**from 1 Dec to 15 Dec**.")
FESTIVAL = ("I don't know the festival dates in your book's calendar. Please give me the dates, for example **How much did I sell from 5 Nov to 10 Nov?**")


class Span(NamedTuple):
    start: date
    end: date

    def args(self) -> dict[str, str]:
        return {"start_date": self.start.isoformat(), "end_date": self.end.isoformat()}


class Found(NamedTuple):
    span: Span | None
    rest: str                       # the question without its time words
    problem: str | None = None
    named: str = ""                 # "this_month", so the answer can say "this month"

    def args(self) -> dict[str, str] | None:
        return {"period": self.named} if self.named else self.span.args() if self.span else None


_ALL = re.compile(r"\b(?:so\s+far|till\s+(?:now|date|today)|until\s+(?:now|today)|up\s?to\s+(?:now|today)|all[\s-]+time|ever|in\s+total|overall|altogether|ab\s?tak|aaj\s?tak|since\s+(?:the\s+)?(?:start|beginning)|total\s+till)\b", I)
_FY = re.compile(r"\b(this|current|last|previous|is|pichhle|pichle)\s+(?:fy|financial\s+year|fiscal\s+year)\b|\b(?:fy|financial\s+year)\s*(?:20)?(\d\d)(?:\s*-\s*(?:20)?\d\d)?\b", I)
_Q = re.compile(r"\b(this|current|last|previous|pichhle|pichle)\s+(\d\s+)?quarters?\b|\bq([1-4])\b", I)
_PART = re.compile(rf"\b(first|second|third|fourth|last|1st|2nd|3rd|4th|pehle|aakhri)\s+(week|half|fortnight|hafte)\s+(?:of\s+|in\s+|ke\s+)?({_MON})\b", I)
_AGO = re.compile(r"\b(?:(\d+)|a|one)\s+(week|month)s?\s+ago\b", I)
_BEFORE_LAST = re.compile(r"\b(?:the\s+)?(year|month|week)\s+before\s+last\b", I)
_RANGE = re.compile(r"\b(?:between|from)\s+(.+?)\s+(?:and|to|till|until|tak|-|–)\s+(.+?)(?=\s*(?:[?.!,]|$)|\s+(?:ke\s+beech|mein|how|what|kitn|did|sales?|expenses?))", I)
_RANGE_HI = re.compile(r"(.*?)\bse\s+(.+?)\s+tak\b", I)
_MONTHS = re.compile(rf"\b({_MON})\b\.?\s*(20\d\d)?\s*(?:to|-|–|and|aur|till|se|&)\s*\b({_MON})\b\.?\s*(20\d\d)?", I)
_DAYS = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:to|-|–)\s*(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\b\s*(20\d\d)?", I)
_SINCE = re.compile(r"\b(?:since|after|from|starting)\s+(.+?)(?:\s+(?:onwards?|till\s+(?:now|today|date)))?\s*(?=[?.!,]|$)", I)
_SINCE_HI = re.compile(r"(\S+(?:\s+\S+)?)\s+(?:ke\s+baad|se\s+ab\s?tak|ke\s+baad\s+se)\b", I)
_TILL = re.compile(r"\b(?:before|till|until|up\s?to|by|upto)\s+(.+?)\s*(?=[?.!,]|$)", I)
_TILL_HI = re.compile(r"(\S+(?:\s+\S+)?)\s+(?:tak|se\s+pehle)\b", I)
_FUTURE = re.compile(r"\b(?:tomorrow|next\s+(?:week|month|year|quarter)|agle\s+(?:hafte|mahine|saal)|coming\s+(?:week|month))\b", I)
_FESTIVAL = re.compile(r"\b(?:diwali|deepavali|holi|eid|dussehra|dasara|navratri|christmas|rakhi|raksha\s*bandhan|ganesh\s*chaturthi|pongal|onam|sankranti|new\s+year|karwa\s*chauth|durga\s*puja|ramzan|ramadan)\b", I)
_LEFT = re.compile(rf"\b(?:week|month|year|quarter|fortnight|decade|hours?|days|haft[ea]|mahin[ea]|saal|dino?n?|since|until|ago|pehle|weekend|weekday|season|summer|winter|monsoon|{_MON.replace('|may', '').replace('|mar', '').replace('may|', '').replace('mar|', '')})s?\b|\b20[12]\d\b", I)


def _month(y: int, m: int) -> Span:
    return Span(date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1]))


def _fy(y: int) -> Span:
    return Span(date(y, 4, 1), date(y + 1, 3, 31))


def _month_of(name: str, year: str | None) -> Span:
    now, m = today(), reading.MONTHS[name.lower()]
    return _month(int(year) if year else now.year - (m > now.month), m)


def _as_span(got: dict[str, str]) -> Span:
    """What reading.find_period found, as two dates."""
    from app.ledger.book import _period
    if "period" in got:
        s, e, _ = _period(got["period"])
        return Span(s, e)
    return Span(date.fromisoformat(got["start_date"]), date.fromisoformat(got["end_date"]))


def _point(text: str, other: str = "") -> Span | None:
    """One end of a range: a day, a month, "Monday", "last week", or a bare "5" that takes its month from the other end."""
    text = text.strip(" ?.!,")
    if re.fullmatch(r"(?:now|today|aaj|date|ab)", text, I):
        return Span(today(), today())
    if (m := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", text)) and (mon := re.search(rf"\b({_MON})\b\.?\s*(20\d\d)?", other, I)):
        text = f"{m[1]} {mon[1]} {mon[2] or ''}".strip()
    got = reading.find_period(text)
    if got is None or re.search(r"[A-Za-z]{3,}", re.sub(r"\b(?:the|of|on|in|ko|mein|sales?|bikri)\b", "", got[1], flags=I)):
        return None
    return _as_span(got[0])


def find(text: str, first: date | None = None) -> Found:
    """`first` is the first day the records hold, for "so far"."""
    text = re.sub(r"\b(?:previous|prior|preceding)\b(?=\s+(?:\d+\s+)?(?:week|month|year|quarter|day|fy|financial))", "last", reading.expand_numbers(text), flags=I)
    now = today()

    def done(m: re.Match, s: date, e: date) -> Found:
        rest = text[:m.start()] + " " + text[m.end():]
        if s > now:
            return Found(None, rest, "That's still to come, so nothing is recorded for it yet.")
        if e < s:
            return Found(None, rest, ASK)
        left = _LEFT.search(rest)
        return Found(Span(s, min(e, now)), rest, ASK if left else None)

    try:
        if (m := _FESTIVAL.search(text)):
            return Found(None, text, FESTIVAL)
        if (m := _DAYS.search(text)):
            mon = _month_of(m[3], m[4])
            return done(m, mon.start.replace(day=1) + timedelta(days=int(m[1]) - 1), mon.start + timedelta(days=int(m[2]) - 1))
        if (m := _RANGE.search(text)):
            a, b = _point(m[1], m[2]), _point(m[2], m[1])
            if a and b:
                if a.start > b.end and not re.search(r"20\d\d", m[1]):         # from December to January: last December
                    a = Span(a.start.replace(year=a.start.year - 1), a.end)
                return done(m, a.start, b.end)
            if re.search(rf"\d|{_MON}|day\b|week|month", m[1], I) and re.search(rf"\d|{_MON}|day\b|week|month|today|now", m[2], I):
                return Found(None, text, ASK)
        if (m := _RANGE_HI.search(text)):
            head = re.search(rf"(\d{{1,2}}(?:\s+(?:{_MON}))?|\b(?:{_MON}))\s*$", m[1], I)
            if head and (b := _point(m[2], head[1])) and (a := _point(head[1], m[2])):
                full = re.compile(re.escape(text[head.start():m.end()])).search(text)
                return done(full, a.start, b.end)
        if (m := _MONTHS.search(text)):
            a, b = _month_of(m[1], m[2] or m[4]), _month_of(m[3], m[4])
            if a.start > b.start:
                a = _month(a.start.year - 1, a.start.month)
            return done(m, a.start, b.end)
        if (m := _PART.search(text)):
            mon, n = _month_of(m[3], None), {"first": 0, "1st": 0, "pehle": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3}.get(m[1].lower(), 9)
            if m[2].lower() in ("half", "fortnight"):
                return done(m, mon.start if n == 0 else mon.start.replace(day=16), mon.start.replace(day=15) if n == 0 else mon.end)
            s = mon.start + timedelta(days=7 * n) if n < 4 else mon.end - timedelta(days=6)
            return done(m, s, min(s + timedelta(days=6), mon.end))
        if (m := _FY.search(text)):
            this = now.year if now.month > 3 else now.year - 1
            span = _fy(2000 + int(m[2])) if m[2] else _fy(this - (m[1].lower() in ("last", "previous", "pichhle", "pichle")))
            return done(m, *span)
        if (m := _Q.search(text)):
            this = now.year if now.month > 3 else now.year - 1
            if m[3]:                                         # Q3 is October to December, as Indian accounts count it
                s = [date(this, 4, 1), date(this, 7, 1), date(this, 10, 1), date(this + 1, 1, 1)][int(m[3]) - 1]
                if s > now:
                    s = s.replace(year=s.year - 1)
                return done(m, s, _month(s.year, s.month + 2).end)
            s = date(now.year, (now.month - 1) // 3 * 3 + 1, 1)
            if m[1].lower() in ("this", "current"):
                return done(m, s, now)
            back = int(m[2] or 1)
            e, k = s - timedelta(days=1), s
            for _ in range(back):
                k = (k - timedelta(days=1)).replace(day=1)
                k = _month(k.year - (k.month <= 2), (k.month - 3) % 12 + 1).start
            return done(m, k, e)
        if (m := _BEFORE_LAST.search(text)):
            if m[1].lower() == "year":
                return done(m, date(now.year - 2, 1, 1), date(now.year - 2, 12, 31))
            if m[1].lower() == "month":
                e = now.replace(day=1) - timedelta(days=1)
                e = e.replace(day=1) - timedelta(days=1)
                return done(m, e.replace(day=1), e)
            s = now - timedelta(days=now.weekday() + 14)
            return done(m, s, s + timedelta(days=6))
        if (m := _AGO.search(text)):
            n = int(m[1] or 1)
            if m[2].lower() == "week":
                s = now - timedelta(days=now.weekday() + 7 * n)
                return done(m, s, s + timedelta(days=6))
            y, k = divmod(now.year * 12 + now.month - 1 - n, 12)
            return done(m, *_month(y, k + 1))
        if (m := re.search(r"\b(?:last|past)\s+(\d{1,2})\s+years?\b|\b(?:last|past)\s+(?:one\s+|1\s+)year\b", text, I)) and not re.search(r"\blast\s+year\b", text, I):
            n = int(m[1] or 1)
            return done(m, now - timedelta(days=365 * n - 1), now)
        if (m := re.search(r"\b(?:last|past)\s+(?:24\s+hours)\b", text, I)):
            return done(m, now - timedelta(days=1), now)
        if (m := _FUTURE.search(text)):
            return Found(None, text, "That's still to come, so nothing is recorded for it yet.")
        for rx, upto in ((_SINCE, False), (_TILL, True), (_SINCE_HI, False), (_TILL_HI, True)):
            m = rx.search(text)
            if m and not _ALL.search(text):
                p = _point(m[1]) or (_point(m[1].split()[-1]) if rx in (_SINCE_HI, _TILL_HI) else None)
                if p:
                    word = m[0].split()[0].lower()
                    if upto:
                        e = p.start - timedelta(days=1) if word == "before" or "pehle" in m[0].lower() else p.end
                        return done(m, first or date(now.year - 1, 1, 1), e)
                    strict = word == "after" or "baad" in m[0].lower()
                    return done(m, p.end + timedelta(days=1) if strict else p.start, now)
                if re.match(r"(?:since|after|before|until)\b", m[0], I) and re.search(r"\d|last|week|month|start|day", m[1], I):
                    return Found(None, text, ASK)
        got = reading.find_period(text)
        if got:
            s = _as_span(got[0])
            left = _LEFT.search(got[1]) or re.search(r"\b(?:first|second|half|end|beginning|middle)\s+of\b", got[1], I)
            return Found(s if s.start <= now else None, got[1], ASK if left else None if s.start <= now else "That's still to come, so nothing is recorded for it yet.",
                         got[0].get("period", ""))
        if (m := _ALL.search(text)):
            return Found(Span(first or date(now.year - 1, 1, 1), now), text[:m.start()] + " " + text[m.end():])
    except reading.BadDate as exc:
        return Found(None, text, str(exc))
    return Found(None, text, ASK if _LEFT.search(text) else None)
