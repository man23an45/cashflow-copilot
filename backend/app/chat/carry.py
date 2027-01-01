"""Short follow-ups, read with the turn before: "what about last month?", "how much does he owe?", "2100 each", "no, make it 3".

The message is completed from the owner's own earlier words and then read by the same rules, so a slip still shows everything
and still needs Confirm. When it isn't clear what is being carried over, the message is left as it is."""
from __future__ import annotations

import re

from app.chat import periods, reading

I = re.IGNORECASE
_PRONOUN = re.compile(r"\b(?:he|she|him|her|they|them|uska|uske|uski|usko|usne|unka|unke|unki|unko|unhone|inka|inke|inko|inhone|same\s+(?:person|customer|party))\b", I)
_ABOUT = re.compile(r"^\s*(?:and|what\s+about|how\s+about|aur)\s+(?:for\s+|in\s+|on\s+)?(.+?)\s*(?:ka|ki|ke)?\s*\??\s*$", I)
_HINDI = {"uska": "ka", "uske": "ke", "uski": "ki", "unka": "ka", "unke": "ke", "unki": "ki", "inka": "ka", "inke": "ke", "usko": "ko", "unko": "ko", "inko": "ko", "usne": "ne", "unhone": "ne", "inhone": "ne"}
_PRICE_ASKED = re.compile(r"Is\s+₹?([\d,.]+)\s+the\s+price\s+for\s+each|₹?([\d,.]+)\s+har\s+ek\s+ka\s+daam", I)
_EACH = re.compile(r"^\s*(?:₹?\s*[\d,.]+\s*)?(?:each|per\s+\w+|har\s+ek(?:\s+ka)?|ek\s+ka|rate|price\s+for\s+each|for\s+each|wali|wala)\s*[.!]*\s*$", I)
_TOTAL = re.compile(r"^\s*(?:₹?\s*[\d,.]+\s*)?(?:the\s+)?(?:total|poora(?:\s+total)?|pura|sab\s+ka|in\s+all|altogether|kul)\s*[.!]*\s*$", I)
_MAKE_IT = re.compile(rf"^\s*(?:no|nahi|nahin|sorry|galti|oops)?[\s,.]*(?:make\s+it|change\s+(?:it\s+)?to|it\s+was|it's|i\s+mean|kar\s+do|matlab)?\s*(\d+(?:\.\d+)?)\s*({reading.UNIT}|bori|peti|katta)?\s*(?:kar\s+do|karo|tha|the|thi)?\s*[.!]*\s*$", I)


def corrects_open_slip(history: list[dict], book) -> bool:
    """"No, make it 3" after a slip: the new slip takes the old one's place, so both can't be confirmed."""
    bot = next((h["content"] for h in reversed(history[:-1]) if h["role"] == "assistant"), "")
    return "Confirm" in bot and bool(_MAKE_IT.match(history[-1]["content"])) and complete(history, book) != history[-1]["content"].strip()


def complete(history: list[dict], book, deep: int = 3) -> str:
    """The last message, with what it leans on filled in."""
    said = history[-1]["content"].strip()
    if len(history) < 2 or len(said) > 140:
        return said
    mine = [h["content"].strip() for h in history[:-1] if h["role"] == "user"][-4:]
    bot = next((h["content"] for h in reversed(history[:-1]) if h["role"] == "assistant"), "")
    if not mine:
        return said
    before = mine[-1]
    if deep and (at := next((i for i in range(len(history) - 2, 0, -1) if history[i]["role"] == "user"), 0)):
        before = complete(history[:at + 1], book, deep - 1)     # "and rice?" then "what about last month?"
        mine[-1] = before
    # ---- an answer to the app's own question -----------------------------------------------------
    if (m := _PRICE_ASKED.search(bot)) and len(said.split()) <= 5:
        fig = (m[1] or m[2]).rstrip(".")
        spot = re.search(rf"(?:\b(?:at|for)\s+)?(?:₹\s*|rs\.?\s*)?{re.escape(fig)}(?![\d.])(?:\s*(?:rs|rupees))?|(?:\b(?:at|for)\s+)?{re.escape(fig.replace(',', ''))}(?![\d.])", before)
        if spot and (_EACH.match(said) or _TOTAL.match(said)):
            return before[:spot.start()] + (f"at ₹{fig} each" if _EACH.match(said) else f"for ₹{fig}") + before[spot.end():]
    # a slip without a price, then "2100 each"
    if "Confirm" in bot and "₹" not in bot and re.search(r"\d", before) and (m := re.match(r"^\s*(?:at\s+|for\s+|price\s+|rate\s+)?(?:₹|rs\.?)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:rs|rupees|rupaye)?\s*(each|per\s+\w+|ek\s+ka|har\s+ek|total|kul)?\s*[.!]*\s*$", said, I)):
        return f"{before.rstrip(' .')} " + (f"for ₹{m[1]}" if re.match(r"total|kul", m[2] or "", I) else f"at ₹{m[1]} each" if m[2] else f"{m[1]}")
    if re.match(r"\s*(?:Is\s+that\s+a\s+payment\s+or\s+goods|Ye\s+payment\s+hai\s+ya\s+maal)", bot) and re.match(r"\s*(?:(?:it'?s\s+)?(?:a\s+)?payment|money|cash|paise?|paisa)\b[\s.!]*(?:hai)?\s*$", said, I):
        return re.sub(r"(?<![\w.₹])(\d[\d,]*(?:\.\d+)?)", r"₹\1", before, count=1)
    if book is not None:
        from app.ledger import book as L
        known = L.parties_in_text(book, said)
        if re.match(r"\s*(?:Which\s+supplier\s+was\s+this\s+from|Kis\s+supplier\s+se)", bot) and known and len(said.split()) <= 5:
            return f"{before} from {known[0].name}"
        if re.match(r"\s*(?:Which\s+one\s+do\s+you\s+mean|Aap\s+kiski\s+baat)", bot) and known and len(said.split()) <= 5:
            vague = L.party_mentions(book, before)
            if vague:
                a, b, _ = vague[0]
                return before[:a] + known[0].name + before[b:]
    if (m := _MAKE_IT.match(said)) and re.match(r"\s*(?:no|nahi|nahin|sorry|galti|oops|make|change|it|i\s+mean|matlab)\b", said, I) and "Confirm" in bot:
        q = re.search(rf"(?<![\w.])(\d+(?:\.\d+)?)(?=\s*(?:{reading.UNIT}|bori|peti|katta)\b)", reading.expand_numbers(before), I)
        nums = reading.numbers_in(before)
        if q:
            full = reading.expand_numbers(before)
            return full[:q.start()] + m[1] + full[q.end():]
        if len(nums) == 1:
            return re.sub(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", m[1], before, count=1)
    # ---- "he", "uska": the person named last ------------------------------------------------------
    if book is not None and (p := _PRONOUN.search(said)):
        from app.ledger import book as L
        if not L.parties_in_text(book, said):
            for text in reversed(mine):
                who = L.parties_in_text(book, text)
                full = [x for x in who if x.name.lower() in text.lower()] or who
                if len(full) == 1:
                    name = full[0].name
                    return said[:p.start()] + name + (" " + _HINDI[p[0].lower()] if p[0].lower() in _HINDI else "") + said[p.end():]
                if who:
                    break
    # ---- "what about November?", "and Gupta?" ------------------------------------------------------
    if (m := _ABOUT.match(said)) and len(m[1].split()) <= 4 and reading.event_kind(before, before) in ("question", "happened") and not (reading.numbers_in(before) and "?" not in before and not re.match(r"\s*(?:how|what|which|who|show|sales|expenses)", before, I)):
        new = m[1]
        found = periods.find(new)
        if found.span and not re.sub(r"[\s?.,]|\b(?:in|on|the|for)\b", "", found.rest):
            old = periods.find(before)
            base = old.rest if old.span else before
            return re.sub(r"\s*\?\s*$", "", re.sub(r"\s{2,}", " ", base)).strip() + f" {'' if re.match(r'last|this|yesterday|today|since|from|on', new, I) else 'in '}{new}?"
        if book is not None:
            from app.ledger import book as L
            a, b = L.party_mentions(book, before), L.parties_in_text(book, new)
            if a and b:
                return before[:a[0][0]] + new + before[a[0][1]:] if len(L.party_mentions(book, before)) == 1 else said
            x, y = L.item_mentions(book, before), L.items_in_text(book, new)
            if len(x) == 1 and y:
                return before[:x[0][0]] + new + before[x[0][1]:]
        if re.fullmatch(r"(?:the\s+|my\s+)?(?:expenses?|sales?|kharcha|bikri)", new, I):
            old = periods.find(before)
            if old.span:
                when = before.replace("?", " ")
                from app.chat.asks import SOLD, SPENT
                swapped = re.sub(SOLD.pattern if SOLD.search(before) else SPENT.pattern, new, when, count=1, flags=I)
                return f"{new} " + _only_time(before) + "?" if _only_time(before) else swapped + "?"
    return said


def _only_time(text: str) -> str:
    """The time words of a question: "How much did I sell last week?" → "last week"."""
    words = text.rstrip(" ?").split()
    for n in range(1, min(8, len(words)) + 1):
        tail = " ".join(words[-n:])
        f = periods.find(tail)
        if f.span and not re.sub(r"[\s?.,]|\b(?:in|on|the|for|from|to)\b", "", f.rest):
            return " ".join(words[-n - 1:]) if n < len(words) and re.match(r"(?:in|on|from|since|between|after|before)$", words[-n - 1], I) else tail
    return ""
