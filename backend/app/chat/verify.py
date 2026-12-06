"""Guardrail: every rupee amount an AI answer states must be traceable.

An amount is traceable if it appears in this turn's tool results, in the
user's own words, or in earlier (already checked) answers. Language models
sometimes add up or invent figures; this catches that before the user sees it.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from app.engine.summary import inr

_AMOUNT = re.compile(
    r"(-)?\s?(?:₹|rs\.?\s?|inr\s?)\s?(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|l\b|crores?|cr\b|k\b)?"
    r"|(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?)",
    re.IGNORECASE,
)
_UNITS = {"l": 100000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000,
          "cr": 10000000, "crore": 10000000, "crores": 10000000, "k": 1000}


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


def untraced(reply: str, tool_calls: list[dict[str, Any]], history: list[dict[str, str]]) -> list[str]:
    """Amounts in reply that no tool result, user message or earlier answer supports."""
    known: set[Decimal] = set()
    for c in tool_calls:
        known.update(_numbers(c.get("output", {})))
        known.update(_numbers(c.get("input", {})))
    for turn in history:
        known.update(v for v, _ in amounts_in(turn.get("content", "")))
    bad = []
    for value, approx in amounts_in(reply):
        if value == 0:
            continue
        tol = value * Decimal("0.01") if approx else Decimal("1")   # rounding to the rupee / "₹4.7 lakh"
        if not any(abs(value - k) <= tol for k in known):
            bad.append(inr(value))
    return bad
