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
                           r"\b\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b|\b(?:19|20)\d\d(?:-\d\d)?\b|\b\d{1,2}[:.]\d\d\s*(?:am|pm)?\b(?!\d)|\b\d{1,2}\s*(?:am|pm|baje)\b", re.IGNORECASE)
_LIST_MARK = re.compile(r"^\s*\d{1,2}[.)]\s", re.MULTILINE)
_EXAMPLE = re.compile(r"\b(?:for example|e\.g\.|such as|jaise|you can (?:say|ask|type)|try (?:saying|asking)|udaharan)\b[^\n]*", re.IGNORECASE)
_REPEATS_OWNER = re.compile(r"\b(?:you (?:said|mentioned|asked|told|typed|wrote)|aapne|as you|if|agar|would|instead|not|nahi|isn't|doesn't|don't|can't|couldn't|above|below|over|under|limit|level|whether|entry|slip|record)\b", re.IGNORECASE)


def _plain(reply: str) -> str:
    """The reply with its figures in digits: "₹**47,250**", "two lakh rupees" and "पचास हज़ार" are all read."""
    from app.chat import reading
    from app.chat.hinglish import transliterate
    t = re.sub(r"[*_`]", "", reply)
    if re.search(r"[\u0900-\u097F]", t):
        t = transliterate(t)
    t = _LIST_MARK.sub(" ", _EXAMPLE.sub(" ", t))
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
