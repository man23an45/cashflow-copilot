"""Hinglish → plain English, before the free-mode rules run (Notion #37).

Shop owners type the way they speak: "Patel Traders se 20 cartons basmati aaya",
"Sharma ne 5000 diye", "kitna sugar bacha hai". Free mode's tested English rules
already know what to do with "Received 20 cartons of basmati from Patel Traders",
so this module only rewrites common Hinglish phrasings into that English. It never
decides anything itself: the rewritten sentence still goes through the same rules,
slips and Confirm. Anything it doesn't recognise is passed through unchanged.

Rules are applied in order; each is (pattern, replacement), case-insensitive.
Questions and plans ("agar…", "…de doon kya", "mangwa sakta hoon") are rewritten
so the hypothetical guard sees them ("what if", "can I", "should I").
"""
from __future__ import annotations

import re

# Hindi words for things a shop sells → the English names the item list understands.
ITEM_WORDS = [
    (r"\b(tel|tael)\b", "oil"), (r"\b(cheeni|chini|shakkar)\b", "sugar"), (r"\b(chawal|chaawal)\b", "rice"),
    (r"\b(aata|atta)\b", "atta"), (r"\b(daal|dal|arhar|toor)\b", "dal"), (r"\bchai ?patti\b", "tea"),
    (r"\bek\b(?=\s+(bag|bags|tin|tins|carton|cartons|packet|packets|box|boxes|kg|bori|peti))", "1"),
    (r"\bdo\b(?=\s+(bag|bags|tin|tins|carton|cartons|packet|packets|box|boxes|kg|bori|peti))", "2"),
    (r"\bteen\b(?=\s+(bag|bags|tin|tins|carton|cartons|packet|packets|box|boxes|kg|bori|peti))", "3"),
    (r"\b(bori|boriyan|katta|katte)\b", "bags"), (r"\b(peti|petiyan)\b", "cartons"),
]

NUM = r"(?:₹\s*|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)"
PAY_WORDS = r"(?:paytm|gpay|g pay|phonepe|phone pe|upi|online)"

RULES: list[tuple[str, str]] = [
    # ---- days: "kal" about something done is yesterday ----
    (r"\bkal\s+(?:ki|ka|ke)\b", "yesterday's"),
    (r"\b(?:aaj|aj)\s+(?:ki|ka|ke)\b(?=.*\d)", "today's"),

    # ---- questions and plans first, so nothing below turns them into entries ----
    (r"^\s*agar\b(.*?)\b(?:to|toh)\s+(?:kya hoga|kya)\s*\??\s*$", r"what if\1?"),
    (r"^\s*agar\b(.*)$", r"what if\1"),
    (r"^\s*kya (?:main|mai|mein|hum)\b(.*?)\b(?:sakta|sakti|sakte)(?: hoon| hu| hain| hai)?\b\s*(?:kya)?\s*\??\s*$",
     r"can I\1?"),
    (r"^(.*?)\b(?:kar|le|de|mangwa|bhej)\s*(?:sakta|sakti|sakte)\s*(?:hoon|hu|hain|hai)\s*(?:kya)?\b(.*)$", r"can I \1 \2?"),
    (r"^(.*?)\b(?:de doon|de dun|de du|le loon|le lun|mangwaun|mangau|mangwa lun|karun|karoon)\b(\s*kya)?(.*)$",
     r"should I \1 \3?"),
    (r"^(.*?)\bya nahi\b\s*\??\s*$", r"should I \1?"),
    (r"^\s*kya mujhe (.*?)\b(?:lena|leni|karna|karni)\s+chahiye\s*\??\s*$", r"should I take \1?"),
    (r"\bgst\b.{0,20}\b(kitna|kitni|lagega|lagegi|bharna|bharni|rate)\b", "gst rate"),

    # ---- questions about stock, dues, follow-ups, sales ----
    (r"^\s*(?:kya kya|kaunsa|kaun sa|kaunse|kis cheez ka|kya)\b.*\b(khatam|kam)\b.*$", "Which items are running low?"),
    (r"^\s*stock\s+kam\b.*$", "Which items are running low?"),
    (r"^\s*(.+?)\s+kitn[ae]\s+(?:bacha|bachi|bache|hai|hain)\b.*$", r"how much \1 is left?"),
    (r"^\s*kitn[ae]\s+(.+?)\s+(?:bacha|bachi|bache)\b.*$", r"how much \1 is left?"),
    (r"^\s*(?:kisne|kis kis ne|kaun kaun)\s+(?:paise|paisa)?\s*dene\s+hain?\b.*$", "Who owes me money?"),
    (r"^\s*(?:mujhe|hume|humko)\s+kitna\s+lena\s+hai\b(?!.*supplier).*$", "Who owes me money?"),
    (r"^\s*kis kis se\s+(?:paise|paisa)?\s*lene\s+hain?\b.*$", "Who owes me money?"),
    (r"^\s*(?:mujhe|hume|humko)\s+kitna\s+dena\s+hai\b.*$", "How much do I owe suppliers?"),
    (r"^\s*(.+?)\s+(?:ka|ke|se)\s+kitna\s+(?:baki|baaki|lena|udhaar|udhar)\s*(?:hai)?\s*\??\s*$", r"How much does \1 owe me?"),
    (r"^.*\b(?:kisko|kis ko|kisse|kis se)\b.*\b(?:yaad dila\w*|phone kar\w*|follow up|maang\w*|tagada)\b.*$",
     "Who should I follow up with today?"),
    (r"^\s*(.+?)\s+ko\s+(?:reminder|yaad)\s*(?:bhejo|bhej do|dilao|dila do|likho)\b.*$", r"Draft a reminder for \1"),
    (r"^\s*aaj\s+(?:kitna|kitni|ki)\s+(?:becha|bikri|sale|bika)\b(?!.*\d).*$", "How much did I sell today?"),
    (r"^\s*aaj ki bikri kitni\b(?!.*\d).*$", "How much did I sell today?"),

    # ---- money owed from before ----
    (rf"^\s*(.+?)\s+(?:ka|ke|ki)\s+(?:purana|purane|pichla|pichhla)\s+{NUM}\s*(?:baki|baaki|udhaar|udhar)?\s*(?:hai)?\s*$",
     r"\1 owes me \2 from before"),

    # ---- money in / out with a party ----
    (rf"^\s*(.+?)\s+(?:se|ka|ki taraf se)\s+{NUM}\s*(?:rupaye|rs)?\s*(?:mile|mila|aaye|aaya|aa gaye|aa gaya|aa gayi|jama)\b(.*)$",
     r"received ₹\2 from \1\3"),
    (rf"^\s*(.+?)\s+(?:ko|ka)\s+{NUM}\s*(?:rupaye|rs)?\s*(?:de diye|de diya|diye|diya|di|bheje|bheja|bhej diye|chuka diya|"
     r"chukaya|chuka diye|transfer kiye|transfer kiya|payment kiya)\b(.*)$", r"paid ₹\2 to \1\3"),

    # ---- goods in / out ----
    (r"\b(\d[\d,]*(?:\.\d+)?)\s*(?:ke|ki)?\s*(?:rate|bhav|bhaav|daam)\s*(?:se|pe|par|me|mein)?\b", r"at ₹\1 each"),
    (r"\b(?:rate|bhav|bhaav)\s+(\d[\d,]*(?:\.\d+)?)\b", r"at ₹\1 each"),
    (rf"\b{NUM}\s+(?:me|mein)\s+(?=becha|bech|bika|diya)", r"for ₹\1 "),
    (r"^\s*(.+?)\s+se\s+(.+?)\s+(?:aaya|aaye|aayi|mila|mile|aa gaya|aa gaye|utra|utre)\b(.*)$", r"received \2 from \1\3"),
    (r"^\s*(.+?)\s+(?:aaya|aaye|aayi|aa gaya|aa gaye|utra|utre)\s+(.+?)\s+se\b(.*)$", r"received \1 from \2\3"),
    (r"^\s*(.+?)\s+ko\s+(.+?)\s+(?:bech diya|bech diye|becha|beche|diya|diye|de diya|bheja|bheje|bhej diya)\b(.*)$",
     r"sold \2 to \1\3"),
    (r"^\s*(.+?)\s+(?:bech diya|bech diye|becha|beche|bika|bike)\b(.*)$", r"sold \1\2"),
    (r"\b(?:udhaar|udhar|udhari)\s*(?:pe|par|me|mein)?\b", ""),

    # ---- how it was paid ----
    (rf"\b{PAY_WORDS}\s*(?:se|pe|par|me|mein)\b", "by UPI"),
    (r"\b(?:cash|nakad|naqad)\s*(?:me|mein|se|pe)\b", "by cash"),

    # ---- expenses: Hindi verbs for paying a bill ----
    (r"\b(?:bhara|bhar diya|di|de di|diya|dalwaya|dalwaye|kharcha|kharch kiya|kharche)\b", "paid"),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), r) for p, r in RULES]
_ITEMS = [(re.compile(p, re.IGNORECASE), r) for p, r in ITEM_WORDS]
HINDI_HINT = re.compile(
    r"\b(hai|hain|kitna|kitne|kitni|diye|diya|de|mile|mila|aaya|aaye|becha|bikri|ko|se|ne|ka|ke|ki|aaj|kal|agar|"
    r"bacha|bache|baki|baaki|lena|dena|bhejo|bhara|kharcha|naya|nayi|purana|kya|kaunsa|kisko|kisne|mujhe|sakta|"
    r"doon|dun|tel|cheeni|chawal|daal|bori|peti|udhaar|udhar|galla|bhada|kiraya|bijli|tankhwah|kal)\b",
    re.IGNORECASE)


def normalise(text: str) -> str:
    """Rewrite common Hinglish into the English the rules understand. English passes through."""
    if not text or not HINDI_HINT.search(text):
        return text
    out = text
    for rx, rep in _ITEMS:
        out = rx.sub(rep, out)
    for rx, rep in _COMPILED:
        out = rx.sub(rep, out)
    return re.sub(r"\s{2,}", " ", out).strip()
