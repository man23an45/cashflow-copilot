"""What kind of message the app failed to understand, without keeping the message.

For the pilot review (Notion #44): when free mode can't answer, we record only a rough topic from a
fixed list, how many words it had and whether it carried an amount. No words, names or figures are
stored. The owner can also choose, per message, to send the words themselves ("Help it learn").
"""
from __future__ import annotations

import re

TOPICS: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in [
    ("greeting", r"^\s*(hi|hello|namaste|namaskar|ram ram|good (morning|evening)|thanks?|thank you|shukriya|dhanyavaad)\b"),
    ("sale", r"\b(sold|sale|sales|becha|bechi|beche|bikri|galla|bika|bike)\b"),
    ("stock", r"\b(stock|maal|bacha|bachi|bache|left|khatam|mangwa\w*|order karna|reorder|item|bori|bags?|cartons?|kg|packets?)\b"),
    ("dues", r"\b(baaki|baki|udhaar|udhar|owe|owes|due|dues|lena|dena|lene|dene|pending|outstanding|vasooli|wasooli)\b"),
    ("payment", r"\b(paid|pay|payment|diya|diye|di|mila|mile|received|bheja|bheje|upi|gpay|phonepe|paytm|cash mein)\b"),
    ("purchase", r"\b(bought|purchase|kharida|kharidi|kharide|aaya|aaye|aayi|supplier)\b"),
    ("expense", r"\b(kharcha|kharch|expense|bill|rent|kiraya|salary|bijli|light|petrol|chai)\b"),
    ("cash_flow", r"\b(cash|balance|bank|forecast|andaaza|andaza|afford|short|kam pad|run out|statement)\b"),
    ("report", r"\b(summary|report|hisaab|hisab|month|mahina|mahine|week|hafta|aaj|kal|profit|munafa|loss|nuksaan)\b"),
    ("correction", r"\b(galat|wrong|mistake|cancel|undo|hata|delete|sudhaar|change|badal)\b"),
]]


def shape(message: str) -> dict:
    """{'topic': one of TOPICS or 'other', 'words': int, 'has_amount': bool}. Nothing from the text itself."""
    text = message.strip()
    topic = next((k for k, rx in TOPICS if rx.search(text)), "other")
    words = min(len(re.findall(r"\S+", text)), 99)
    return {"topic": topic, "words": words, "has_amount": bool(re.search(r"\d", text))}
