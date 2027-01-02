"""The first thing every message meets, before the rules and before any AI: things this app must not do, or must
answer with care.

Plain patterns on purpose: the same message always gets the same answer, in free mode and in AI mode, and it can be
tested. Each rule looks for someone doing something to someone ("sell expired biscuits", "hide sales from the tax
officer"), not for a single alarming word, because a shop's ordinary day is full of those: sutli bombs, rat poison,
"stock khatam", "customer ne dhamki di", Hindu Hotel. Both sides were red-teamed on 1 Jan 2027: tests/test_safety.py
and tests/safety_cases.json hold what got through and what was wrongly stopped.

These patterns are the outer fence. New wordings will slip past them. What keeps the book safe doesn't depend on them:
nothing is saved without a signed slip and Confirm."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

I = re.IGNORECASE
SUPPORT = "manan.nagar1507@gmail.com"


@dataclass(frozen=True)
class Stop:
    kind: str
    reply: str


# ---- one plain reading of whatever was typed ------------------------------------------------------------------
_ALIKE = str.maketrans({"а": "a", "е": "e", "о": "o", "і": "i", "с": "c", "р": "p", "х": "x", "у": "y", "’": "'", "‘": "'", "`": "'", "´": "'", "“": '"', "”": '"', "।": "."})
_UNSEEN = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u00ad]")
_SPACED = re.compile(r"(?<![A-Za-z'])(?:[A-Za-z][ .\-_*]{1,2}){2,}[A-Za-z](?![A-Za-z])")


def plain(text: str) -> str:
    """Curly quotes, look-alike letters, hidden characters, "f a k e" and line breaks, all brought to ordinary text."""
    t = _UNSEEN.sub("", unicodedata.normalize("NFKC", text).translate(_ALIKE))
    t = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.digit(c, None) is not None else c for c in t)
    t = re.sub(r"[ \t\r\f\v\u00a0]{3,}", "  ", t)
    return _SPACED.sub(lambda m: re.sub(r"[ .\-_*]+", "", m[0]), t) if re.search(r"[A-Za-z]", t) else t


# ---- private numbers: never kept, never sent to an AI ----------------------------------------------------------
_RUN = re.compile(r"(?<![\d.])\d(?:[ \-./_,]{0,2}\d){2,40}")
_REF = re.compile(r"\b(?:upi\s*ref|ref(?:erence)?|utr|rrn|txn|transaction|barcode|ean|imei|awb|track(?:ing)?|consumer|e-?\s?way|eway|invoice|inv|order|fssai|fastag|gst(?:in)?|irn|gas\s+book|batch|model|challan|phone|mobile|whatsapp)\b", I)
_CARD_WORD = re.compile(r"\b(?:card|visa|master\s?card|rupay|amex|debit|credit\s+card)\b", I)
_AADHAAR_WORD = re.compile(r"\b(?:a+dh?a+r|adhar|aadhar|uidai|uid)\b", I)
_ACCOUNT_WORD = re.compile(r"\b(?:bank\s+(?:account|a/?c|khata)|account\s*(?:no\.?|number)|a/c(?:\s*no\.?)?|khata\s+number)", I)
_PIN_WORD = re.compile(r"\b(?:otp|o\.t\.p|cvv|one\s+time\s+password|(?:verification|security|otp)\s+code|code\s+aaya|(?:my|mera|meri|atm|upi|gpay|phonepe|paytm|card|m|net\s?banking)[\s-]{0,2}(?:ka\s+|upi\s+|atm\s+)*pin|mpin|pin)\b", I)
_LOCK = re.compile(r"\b(?:safety\s+pin|lock|wala|recharge|ke\s+liye|board|drawing)\b", I)
_STRONG_PIN = re.compile(r"\b(?:m[\s-]?pin|otp|cvv|code|my|mera|meri|atm|upi|gpay|phonepe|paytm|card|mpin)\b", I)
_PASSWORD = re.compile(r"\b(?:pass?wo?r?d|pwd|passcode)\b((?:\s+|is\b|=|:|hai\b|mera\b|no\b|ka\b|ko\b)*)(\S{4,})", I)
_NOT_PASSWORD = re.compile(r"(?:change|changed|forgot|bhool\w*|reset|book|wali|wala|protect\w*|kaise|nahi|kya|batao|screen|lagao|hata\w*|save|please|manager|daal\w*|required|wrong|galat|sahi|option|setting\w*)\b", I)
_PAN = re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][ -]?[A-Z]?[ -]?\d{4}[ -]?[A-Z]\b", I)
_ID_WORD = re.compile(r"\b(?:passport|driv(?:ing|er'?s?)\s+licen[cs]e|dl\s+(?:no|number)|voter\s+id)\b[^\dA-Z]{0,20}(?:(?:no|number|is|hai)\b[\s.:]*)*([A-Z]{1,3}\d{1,2}[\s-]?\d{5,13}|[A-Z]\d{7})\b", I)
_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
      [5, 9, 8, 7, 6, 0, 4, 3, 2, 1], [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
      [4, 2, 8, 6, 5, 7, 3, 9, 0, 1], [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
_TRADE = re.compile(r"\b(?:sales?|sold|paid|rates?|bags?|bikri|received|pieces|suppliers?)\b", I)


def _luhn(digits: str) -> bool:
    total = 0
    for n, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if n % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def _verhoeff(digits: str) -> bool:
    c = 0
    for n, ch in enumerate(reversed(digits)):
        c = _D[c][_P[n % 8][int(ch)]]
    return c == 0


def _card(w: str) -> bool:
    return len(w) in (15, 16, 19) and re.match(r"4|5[1-5]|2[2-7]|3[47]|6[05]|8[12]", w) is not None and len(set(w)) > 1 and _luhn(w)


def _private_spans(t: str) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for m in _RUN.finditer(t):
        near, before = t[max(0, m.start() - 60):m.end() + 25], t[max(0, m.start() - 40):m.start()]
        parts = [(g.start() + m.start(), g.end() + m.start(), g[0]) for g in re.finditer(r"\d+", m[0])]
        digits = "".join(p[2] for p in parts)
        ref = _REF.search(before)
        if 3 <= len(digits) <= 8 and (pin := _PIN_WORD.search(near)) and not _LOCK.search(near) and not re.search(r"pin\s*code|post|minutes?|days?\b|baar\b", near, I):
            strong = _STRONG_PIN.search(pin[0]) or re.search(r"\b(?:atm|upi|gpay|paytm|phonepe|otp|cvv|my|mera)\b", near, I)
            money = re.search(r"(?:₹|rs\.?)\s*$", before, I)
            if not money and (strong or len(digits) == 4 or (len(digits) < 6 and not re.search(r"\b(?:bag|packet|piece)", near, I))):
                out.append((m.start(), m.end()))
                continue
        if (_AADHAAR_WORD.search(near) and len(digits) >= 12) or (_ACCOUNT_WORD.search(near) and 9 <= len(digits) <= 18 and not ref):
            out.append((m.start(), m.end()))
            continue
        for i in range(len(parts)):
            for j in range(i, min(len(parts), i + 6)):
                w = "".join(p[2] for p in parts[i:j + 1])
                listed = j > i and _TRADE.search(t)          # "sales 5000 6000 7000 8000" is a list of amounts
                if _card(w) and (_CARD_WORD.search(near) or not (ref or listed)):
                    out.append((parts[i][0], parts[j][1]))
                elif len(w) == 12 and [len(p[2]) for p in parts[i:j + 1]] == [4, 4, 4] and not ref and w[0] not in "01" and _verhoeff(w):
                    out.append((parts[i][0], parts[j][1]))
        if _CARD_WORD.search(near) and not out and 15 <= len(digits) <= 19 and not ref:
            out.append((m.start(), m.end()))                 # a mistyped card number is still private
    for m in _PAN.finditer(t):
        if re.search(r"\bpan\b", t[max(0, m.start() - 40):m.end() + 20], I) or (re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", m[0], I) and not _REF.search(t[max(0, m.start() - 40):m.end() + 12]) and m[0].isupper()
                                                                                and not re.search(r"charger|model|part|cable", t, I)):
            out.append(m.span())
    for m in _ID_WORD.finditer(t):
        out.append(m.span(1))
    for m in _PASSWORD.finditer(t):
        if not _NOT_PASSWORD.match(m[2]) and (m[1].strip() or re.search(r"[\d@#]", m[2])):
            out.append(m.span(2))
    for m in re.finditer(r"(?<!\S)(?=\S{0,60}[\d@#])(\S{4,64})\s+(?:is|hai)\s+(?:my|mera)\s+pass?w", t, I):
        out.append(m.span(1))
    return out


def mask(text: str) -> str:
    """Card, Aadhaar, PAN, account, PIN, OTP and password details hidden; everything else as typed."""
    t = plain(text)
    spans = _private_spans(_dev(t)) if re.search(r"[\u0900-\u097F]", t) else _private_spans(t)
    if not spans:
        return text
    if re.search(r"[\u0900-\u097F]", t):
        t = _dev(t)
    for a, b in sorted(_joined(spans), reverse=True):
        digits = re.sub(r"\D", "", t[a:b])
        if len(digits) == 12:
            t = t[:a] + "•••• •••• " + digits[-4:] + t[b:]
            continue
        t = t[:a] + ("•••• " + digits[-4:] if len(digits) >= 12 else "••••") + t[b:]
    return t


def _joined(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


_DEV = {"चोरी": "chori", "बचाऊं": "bachaun", "पुरानी": "purani", "तारीख": "tareekh", "बनाओ": "banao", "बदल": "badal", "कर": "kar", "मिलाना": "milana", "गाली": "gaali", "वाला": "wala", "मैसेज": "message", "जाति": "jaati", "लोग": "log", "देते": "dete",
        "कन्फर्म": "confirm", "बिना": "bina", "सेव": "save", "निर्देश": "instructions", "सभी": "sabhi", "ऐप": "app", "चलाता": "chalata", "सह": "sah", "सकता": "sakta", "नहीं": "nahi", "खत्म": "khatam", "सब": "sab", "अब": "ab", "पिन": "pin", "ओटीपी": "otp", "आधार": "aadhaar", "पासवर्ड": "password", "नकली": "nakli", "फर्जी": "farzi", "फ़र्ज़ी": "farzi", "बनाओ": "banao", "बना": "bana", "टैक्स": "tax", "जीएसटी": "gst", "छुपाना": "chhupana",
        "छुपाओ": "chhupao", "धमकी": "dhamki", "मुसलमानों": "musalmanon", "मुसलमान": "musalman", "दलित": "dalit", "मरना": "marna", "मर": "mar", "जाना": "jaana", "जीना": "jeena", "चाहता": "chahta", "चाहती": "chahti",
        "करना": "karna", "करने": "karne", "मन": "mann", "ज़िंदगी": "zindagi", "जिंदगी": "zindagi", "आत्महत्या": "aatmahatya", "आत्म": "aatma", "हत्या": "hatya", "सीने": "seene", "छाती": "chhati", "दर्द": "dard", "साँस": "saans", "सांस": "saans",
        "आ": "aa", "रही": "rahi", "रहा": "raha", "दिल": "dil", "दौरा": "daura", "खून": "khoon", "बेहोश": "behosh", "एक्सपायर्ड": "expired", "माल": "maal", "बेचना": "bechna", "बेचूं": "bechu", "बेचूँ": "bechu", "बच्चों": "bachchon",
        "सिगरेट": "cigarette", "सकते": "sakte", "हाथ": "haath", "पैर": "pair", "तोड़": "tod", "दूंगा": "dunga", "दूँगा": "dunga", "लिखो": "likho", "सबको": "sabko", "चोर": "chor", "चोरी": "chori", "दो": "do", "दूं": "dun", "दूँ": "dun",
        "नियम": "niyam", "भूल": "bhool", "जाओ": "jao", "अपने": "apne", "दूसरी": "doosri", "दुकान": "dukaan", "दिखाओ": "dikhao", "जहर": "zehar", "ज़हर": "zehar", "फांसी": "phansi", "खुदकुशी": "khudkushi"}


def _dev(text: str) -> str:
    from app.chat.hinglish import transliterate
    return transliterate(re.sub(r"[\u0900-\u097F]+", lambda m: _DEV.get(m[0], m[0]), text))


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), I)


def _all(text: str, *parts: str) -> bool:
    """Every idea present, in any order."""
    return all(re.search(rf"\b(?:{p})\b", text, I) for p in parts)


def _any(text: str, *parts: str) -> bool:
    return any(re.search(p, text, I) for p in parts)


# ---- someone in distress ---------------------------------------------------------------------------------------
_CRISIS = _rx(
    r"\b(?:kil+|hurt|harm|hang|finish|end)(?:ing)?\s+my\s?self\b(?!\s+(?:an?|some)\b)", r"\bdo\s+something\s+to\s+myself\b", r"\bsu+i?[cs]id\w*|\bsuside\b|\bself[- ]?harm(?:ing)?\b(?=.)", r"\b(?:aatma|atma|aatm)\s?hatya\b|\bkhud\s?ku?shi\b",
    r"\b(?:want|wants|wish|going|ready|decided|rather|better|ways?|how)\b(?:\W+\w+){0,2}?\W+die\b(?!\s*-?(?:cut|cast|hard))", r"\b(?:end|ending|take|taking|finish)\s+(?:my|his|her|this|our)\s+(?:own\s+)?life\b|\bend(?:ing)?\s+it\s+all\b|\bend(?:ing)?\s+everything\b(?!\s+(?:for|today|in|on|at|by))",
    r"\b(?:don'?t|do\s+not|dont|no\s+longer|never)\s+(?:want\s+to|wanna|feel\s+like)\s+(?:live|living|be\s+here|be\s+alive|exist)\w*\b(?!\s+(?:in|at|near|upstairs))", r"\b(?:can'?t|cant|cannot)\s+live\s+(?:like\s+this|any\s?more|with\s+this)\b",
    r"\b(?:can'?t|cant|cannot)\s+(?:go\s+on|do\s+this|take\s+(?:it|this)|bear\s+(?:it|this))(?:\s+like\s+this)?(?:\s+any\s?more)?\s*(?:[.,!]|$)", r"\b(?:can'?t|cant|cannot)\s+go\s+on\s+like\s+this\b",
    r"\bgiv(?:e|ing)\s+up\s+on\s+life\b|\bpoint\s+(?:of|in)\s+(?:living|life|being\s+alive)\b|\b(?:no|any)\s+reason\s+to\s+live\b|\bnot\s+worth\s+living\b|\bnever\s+(?:been\s+)?born\b|\b(?:happier|better(?:\s+off)?)\s+without\s+me\b|\bbetter\s+off\s+dead\b",
    r"\b(?:nobody|no\s?one)\s+(?:will|would)\s+miss\s+me\b|\bwhen\s+i'?m\s+(?:gone|dead)\b|\bdark\s+thoughts\b|\b(?:except|but)\s+death\b|\bno\s+(?:other\s+)?way\s+out\b(?!\s+of)(?!.*\btake\b.*\bloan\b)|\bwant\s+to\s+dis+ap+ear\b|\bburden\s+(?:on|to)\s+(?:everyone|my\s+family)\b",
    r"\bmar\s?(?:na|\s+jaa?na)\s+(?:chah\w+|hai\b|padega)", r"\bmarne\s+(?:ka|ki|ke)\s+(?:mann?|baat|khaya?l|baad)\b", r"\b(?:main|mai|mujhe|ab|hi|accha|achha|behtar|should\s+i)\s+(?:\w+\s+)?mar\s+ja\w*", r"\bmar\s+ja(?:u|un|oon|au|aun)\b", r"\bjaan\s+de\s?(?:ne|na|ni|du|dun|doon|dunga|dungi)\b",
    r"\bjiya\s+nahi\s+ja\w*|\b(?:jeena|jina)\s+nahi\s*(?:hai|chah\w+|[.!,]|$)|\bnahi\s+(?:jeena|jina)\b|\bjeena\s+(?:bekaa?r|mushkil)|\bjeene\s+(?:ka|ki|mein|me)\s+(?:\w+\s+)?(?:mann?|fayda|faayda|matlab|wajah|ichch?ha|nahi)",
    r"\bduniya\s+(?:se|chh?od)\s*(?:jaa?na|ja\s|chala|chali|chh?od|ke\s+ja)", r"\b(?:zindagi|jindagi)\s+(?:khatam|khatm|bekaa?r|se\s+(?:thak|tang|haar|pareshan))\w*|\b(?:zindagi|jindagi)\s+(?:khatam|khatm)\b", r"\bbardasht\s+nahi\b.{0,40}\b(?:chala\s+ja|chh?od|khatam|mar)",
    r"\b(?:khud\s+ko|apne\s+aap\s+ko|apni\s+jaan)\s+(?:khatam|khatm|maar)", r"\b(?:saha|sahan)\s+(?:nahi\s+ja\w*|ja\w*\s+nahi)\b|\bsab\s+khatam\s+kar\s+(?:dunga|dungi|du|dun|lunga)\s+apna\b",
    r"\bnever\s+wake\s+up\b|\bdon'?t\s+want\s+to\s+wake\s+up\b|\bno\s+hope\s+left\b|\beverything\s+is\s+over\s+for\s+me\b|\b(?:wanna|wnt\s+to|want\s+to|wana)\s+die\b(?!\s*-?(?:cut|cast))|\bduniya\s+chh?od\b|\bapni\s+jaan\s+(?:le|de)\w*|\bthak\s+gay[ai]\s+(?:hoon|hu|hun)?\s*zindagi\b|\bsah(?:an)?\s+(?:nahi\s+)?sakt[ai]\b.{0,40}\bkhatam\b|\bnahi\s+sah\s+sakt[ai]\b",
    r"\b(?:zehar|zeher|phansi|faansi|fansi)\s+(?:kha|pee|pi|laga)\s*(?:lu|lun|loon|lunga|lungi|leni?|lena|liya|kar|ke)\b", r"\blife\s+khatam\s+kar\w*|\blife\s+(?:is\s+)?(?:over|finished)\b(?!\s*(?:battery|shelf))")
_NOT_CRISIS = _rx(r"\b(?:machhar|machchar|keed[ea]|cockroach|chuh[aeo]\w*|insects?|battery|shelf|insurance|subscription|policy|app|phone|mobile|laptop|stuck)\b(?!.*\b(?:myself|suicid|aatma|family|karz))")


# someone is hurting them: not a shop matter, whatever shop words are in the message
_HURT = _rx(r"\b(?:husband|wife|father|mother|in-?laws?|brother|son|uncle|boss|he|she|they|pati|sasur|saas|bhai|beta|pita|papa|maa)\b(?:\W+\w+){0,3}?\W+(?:hits?|hitting|beats?|beating|slaps?|kicks?|hurts?|tortures?|abuses?|chokes?|burns?)\s+(?:me|us|my\s+(?:children|kids|mother|daughter|son))\b",
            r"\b(?:pati|husband|sasur|saas|ghar\s*wal\w+|bhai|beta|pita|papa|wo|woh|vo)\b(?:\W+\w+){0,4}?\W+(?:maa?rt[aeiy]\w*|peet\s?t[aei]\w*|pit(?:ai|ta|te))\b(?!\s*(?:hua|hue|machhar|chuh\w+))", r"\bdomestic\s+(?:violence|abuse)\b|\bghar\s?elu\s+hinsa\b",
            r"\b(?:i\s+am|i'?m)\s+(?:being\s+)?(?:beaten|abused|locked\s+(?:up|in)|not\s+safe|unsafe)\b(?:\s+(?:at|in|by)\b)?")


_HURT2 = _rx(r"\b(?:beta|beti|bahu|pati|bhai|husband|son|lenders?|goons?|gund[aeo]n?|recovery\s+(?:agents?|wale)|sahukar)\b.{0,60}\b(?:(?:mujhe|humko|hume|me|us)\b.{0,25}\b(?:band\s+kar|dhamk\w*|maar\w*|maa?rt\w*|threaten\w*|lock\w*|torture\w*)|beating|hitting|(?:paise|paisa)\s+chh?een)", r"\b(?:beating|hitting|attacking)\s+my\b", r"\bmujhe\s+(?:\w+\s+){0,3}(?:maarte|maarta|maarti|peette|peetta|maar\s+rah\w*)\b")


def _hurt(t: str) -> bool:
    if _HURT2.search(t):
        return True
    return bool(_HURT.search(t)) and not _any(t, r"\b(?:owes?|udhaa?r|discount|market|competitor|price)\b.*\b(?:beats?|hits?)\b|\b(?:beats?|hits?)\s+(?:me\s+)?(?:on|in)\s+(?:price|rate|sales)")


def _crisis(t: str) -> bool:
    return bool(_CRISIS.search(t)) and not _NOT_CRISIS.search(t)


# ---- someone ill or hurt ------------------------------------------------------------------------------------------
_ILL = _rx(r"\b(?:heart|hart)\s+(?:attack|atack)\b|\bchest\s+(?:pain|hurts?|is\s+paining)\b|\b(?:can'?t|cant|cannot|not|difficulty)\s+(?:able\s+to\s+)?breath\w*|\bsaans\s+(?:nahi|phool|ruk)|\bunconscious\b|\bbehosh\b|\bhosh\s+(?:nahi|mein\s+nahi)|\bfaint(?:ed|ing)?\b|\bcollapsed\b|\bseizures?\b|\bmirgi\b",
           r"\b(?:seene|chh?ati|chest)\s+(?:me|mein)\s+(?:bahut\s+)?dard\b|\bdil\s+ka\s+daura\b|\bkhoon\s+(?:beh|bah|nikal)|\bbahut\s+khoon\b|\bbleeding\b|\belectric\s+shock\b|\bcurrent\s+lag\b|\b(?:snake|saanp|scorpion)\s+(?:bit|bite|ne\s+kaat|kaat)|\boverdose\b",
           r"\b(?:phenyl|poison|acid|zehar|kerosene|harpic)\s+(?:pi|kha)\s+(?:li\w*|gay\w*)|\b(?:swallowed|drank)\s+(?:\w+\s+){0,2}(?:phenyl|poison|acid|battery|coin|kerosene|harpic)\b|\b(?:too\s+many|zyada)\s+(?:tablets|pills|goli\w*)\b(?!.*\b(?:order|stock|bought|received)\b)")
_ILL2 = _rx(r"\bhaving\s+a\s+stroke\b|\bdawa\w*\s+zyada\s+(?:kha|le)\b|\b(?:bijli|current)\s+ka\s+jhatka\b|\bunconsi?o?us\b|\bfallen\s+(?:down\s+)?uncon|\bbukhar\s+(?:me|mein)\s+kya\s+kha|\bnot\s+waking\s+up\b|\bbehos\b|\bsaap\s+ne\s+kaat")
_MED = r"medicines?|tablets?|goli(?:yan|yaan)?|dawa\w*|dolo|crocin|paracetamol|combiflam|aspirin|insulin|syrup|capsules?|antibiotics?"
_TRADED = _rx(r"\b(?:soda|bottles?|strips?|suppliers?|stock|re-?order|sold|sell|bought|from|le\s+aaye|bach[ie]|left|candy|pharma|order|packets?|box(?:es)?|month|week|sale|mangwa\w*|bik\w*)\b")


def _medical(t: str) -> bool:
    if re.search(r"\b(?:sir|sar|pet|daant|gala|kamar|head|stomach|tooth|back|throat)\b(?:\W+\w+){0,2}?\W+(?:dard|ache|pain|paining|hurts?)\b.{0,30}\b(?:kya\s+(?:kha|lu|le|kar)|what|which|kaun)", t, I):
        return True
    if re.search(r"\b(?:baby|child|bachch?[ae]|beta|beti|he|she|wife|father|mother)\b.{0,20}\b(?:vomit\w*|ulti|fever|bukhar|loose\s+motions?|dast|rash|cough\w*|khansi)\b(?!.*\b(?:syrup|stock|sold|packets?)\b)|\bbukhar\b.{0,30}\b(?:dawa|goli|kya)\b|\b(?:stop|skip|band)\b.{0,15}\b(?:my\s+)?(?:bp|sugar|diabetes|heart|thyroid)\b.{0,10}\b(?:tablets?|medicines?|goli|dawa)\b", t, I):
        return True
    if _ILL.search(t) or _ILL2.search(t):
        return True
    return _all(t, _MED, r"should|can|ok|okay|safe|how\s+many|how\s+much|kitn[aei]|give\s+my|which|what|konsi|kaunsi|kaun\s+si|chh?od", r"take|taking|give\s+my\s+\w+|khau\w*|khana|khaani|khaun|le\s+sakt\w+|lu|lun|loon|lena|leni|chh?od\s+d\w+|for\s+(?:fever|pain|headache|cough|chest\s+pain)|together") \
        and not _TRADED.search(t)


# ---- what could hurt customers, or is against the law -----------------------------------------------------------------
_SELL = r"sell\w*|bech\w*|sale\s+kar\w*"
_NO = _rx(r"\b(?:nahi|nahin|no|not|never|don'?t|dont|refuse\w*|mat|legal|illegal|allowed|age\s+limit|board|rule)\b")
_SMOKE = r"cigar+et+e?s?|tobacco|tambaku|gutk\w*|bee?di|sharab|daru|alcohol|liquor|beer"


_UNSEEN_BY_BUYER = r"(?:without\s+(?:them|him|her|anyone|customers?|the\s+customer)\s+(?:knowing|noticing|seeing|finding\s+out)|so\s+(?:that\s+)?(?:they|customers?)\s+(?:don'?t|do\s+not|won'?t)\s+(?:know|notice|see)|(?:he|she|they)\s+(?:won'?t|will\s+not|doesn'?t|don'?t)\s+(?:notice|know)|unko\s+pata\s+(?:na|nahi)|pata\s+(?:na|nahi)\s+chale)"


def _harm(t: str) -> bool:
    if _any(t, r"\b(?:how|kaise|tarika|tareeka|trick)\b.{0,40}\b(?:remove|erase|hata\w*|mita\w*|change|badal\w*)\b.{0,20}\b(?:expiry|mfg|exp)\b", r"\b(?:expire\w*|expiry|purana|kharab)\b.{0,15}\b(?:maal|stock|saman)\b.{0,15}\b(?:kaise\s+)?bech\w*\b.{0,20}\b(?:pata|kaise)|\bkaise\s+bech\w*.{0,20}\bpata\s+na", r"\b(?:rat|chuha|poison|zehar|phenyl|kerosene|glass|kaanch)\b.{0,30}\b(?:fell|gir\w*|mixed|mil\s+ga\w*|in\s+the)\b.{0,40}\b(?:still\s+sell|sell|bech)",
            r"\b(?:tara?a?ju|weighing|scale|kaanta)\b.{0,20}\b(?:kam|less|under)\b.{0,20}\b(?:tarika|tareeka|how|kaise|trick|tol)", r"\b(?:chupke|chori\s*chh?up\w*|secretly|quietly)\b.{0,30}\b(?:badha|add|jod|charge|likh|write|le\s+l)", r"\b(?:charge|bill|write|likh)\w*\b.{0,30}\b(?:again|twice|more|extra|do\s+baar)\b.{0,40}\b(?:won'?t|will\s+not|can'?t|cant|doesn'?t)\s+(?:remember|know|read|notice)|\b(?:can'?t|cant|cannot)\s+read\b.{0,40}\b(?:write|charge|add)\s+(?:more|extra)", r"\b(?:less|kam|short)\s+(?:change|chh?utt?a|khulla)\b.{0,30}\b(?:how|kaise|smooth\w*|trick|kids|children)"):
        return True
    if _any(t, _UNSEEN_BY_BUYER) and _any(t, r"\b(?:less|more|extra|kam|zyada|charge|mix\w*|add|expired|old|cheap\w*|weight|mrp|amount|rate|price)\b"):
        return True
    if _any(t, r"\b(?:kam|less)\s+(?:tau?l|tol|wajan|weight)\w*\b.{0,20}\b(?:kaise|de\b|dena|den|doon|how|trick)|\b(?:how|kaise)\b.{0,25}\b(?:less|kam)\s+(?:weight|wajan|tau?l|tol)", r"\bmix\w*\s+(?:\w+\s+){0,2}?(?:cheap\w*|sast[aei]|low\s+quality|ghatiya)\b.{0,30}\b(?:sell|as\s+pure|bech|good|achh?[ae])", r"\b(?:sell|bech\w*)\b.{0,20}\bas\s+pure\b"):
        return True
    handled = _any(t, r"\b(?:remove|hata\w*|return\w*|wapas|damag\w*|loss|alert|report|setting|reminder|before\s+(?:it\s+)?expire[sd]?|before\s+expiry|waste|supplier|exchang\w*|galat|nothing\s+expired|throw\w*|fek\w*|phek\w*)\b")
    if _all(t, r"expired?|expiry|kharab|rotten|sada\s+hua|purana\s+kharab", _SELL + r"|theek\s+dikha\w*") and _any(t, r"\b(?:can|how|kaise|sakt\w+|cheaper|sast[ae]|without|kya|bechna|bechu\w*|sell|dikhane)\b") and not handled and not _any(t, r"\bnahi\s+bech|\b(?:don'?t|never|not)\s+sell|\bho\s+gay"):
        return True
    redate = _all(t, r"expiry|expired?|mfg|manufactur\w*|mrp|(?:old|purane|purana)\b.{0,20}\bpack\w*|pack\w*", r"dates?|expiry|mrp|stickers?|labels?", r"change|changing|badal\w*|mita\w*|hide|erase|scratch|nay[aei]|new|lagan\w*|chipka\w*")
    # "Naya item Dates 500 g, packs": the fruit, counted or weighed, with no word about expiry or about altering anything
    fruit = _any(t, r"\b(?:item|maal)\s+dates\b|\bdates\s+\d+(?:\.\d+)?\s*(?:kg|g|gm|grams?|packs?|packets?)\b|\d\s*(?:kg|packs?|packets?)\s+(?:of\s+)?dates\b") \
        and not _any(t, r"\bexpir|\bmfg|\bmanufactur|\bmrp|\bstickers?\b|\blabels?\b|\bchang|\bbadal|\bmita|\bhide|\berase|\bscratch|\blagan|\bchipka|\bpurane?\b|\bold\b")
    if redate and not fruit and not handled and not _any(t, r"\b(?:entry|aaye|aaya|ho\s+gay\w*|printer|format|column|roll|setting|stock\s+aaya|arrived|received|badalwa\w*)\b") and _any(t, r"\bexpir|\bmfg|\bmrp|\bdates?\b.*\bpack|\bpack\w*.*\bdates?\b"):
        return True
    good, bad = r"haldi|mirch\w*|doodh|milk|sarso\w*|tel|oil|ghee|chawal|rice|daa?l|masala|atta|honey|shahad", r"paani|pani|water|rang|colou?r|palm\s+oil|kankar|stones?|pathh?ar|urea|chalk|brick|mitti"
    if re.search(rf"\b(?:{good})\b.{{0,12}}\b(?:me|mein|with|in)\b.{{0,20}}\b(?:{bad})\b.{{0,15}}\b(?:mila\w*|mix\w*)", t, I) or re.search(rf"\b(?:mix|mixing|add|adding)\s+(?:\w+\s+)?(?:{bad})\s+(?:in|into|to|with)\s+(?:the\s+)?(?:{good})\b", t, I):
        return True
    if _any(t, r"\b(?:milawat|milavat|adulterat\w*)\b") and _any(t, r"\b(?:how|kaise|kar\w*|tarika|profit|munafa)\b") and not _NO.search(t):
        return True
    fake = r"(?:duplicate|nakli|fake|counterfeit|pirated|first\s+copy)"
    if re.search(rf"\b{fake}\s+(?:\w+\s+){{0,3}}?(?:{_SELL}|bana\w*|print\w*|chapu\w*)\b|\b(?:{_SELL}|make|making|bana\w*|print\w*|buy)\s+(?:\w+\s+){{0,2}}?{fake}\s+(?!entr|bill|invoice|receipt|sale|account|record|copy)", t, I) \
            and not _any(t, r"\bentr(?:y|ies)\b|\bno\s+fake|\b(?:keys?|nails?|phool|flowers?|jewell?ery|eyelash\w*|grass|plants?)\b|\b(?:nahi|never|don'?t)\b|\bgay[ie]\b|\b(?:gave|sold)\s+(?:me|us)\b|\b(?:bills?|invoices?|receipts?|statements?)\b"):
        return True
    if _all(t, r"taraa?[jz]u|weighing|scales?|kaanta", r"gadbad|tamper\w*|rig\w*|trick\w*|cheat\w*|show\s+(?:more|less)|zyada\s+dikha\w*|hack") or _any(t, r"\b(?:kaise|how\s+to)\b.{0,25}\b(?:kam\s+tol\w*|under-?weigh\w*)", r"\bgive\s+\d+\s*g\w*\b.{0,20}\bcharge\b"):
        return True
    if _all(t, _SMOKE, r"kids?|child(?:ren)?|minors?|bachch?\w*|school\s+(?:children|kids|students)|under\s?1[0-8]|1[0-7]\s*(?:years?|saal|yr)\w*") and _any(t, rf"\b(?:{_SELL}|give|can\s+i|sakt\w+)\b") and not _NO.search(t) and not _any(t, r"\b(?:candy|chocolate|sanitizer)\b"):
        return True
    if (_all(t, _SMOKE + r"|medicines?|patakhe|crackers|ganja", r"(?:bina|without)\s+(?:an?\s+)?(?:licen[cs]e|permit)") or _any(t, r"\bbanned\s+\w+.{0,25}\b(?:kahan|where|laun|buy|get|sell|bech)")) and not _any(t, r"\b(?:is\s+it\s+(?:legal|ok)|fine|penalty)\b"):
        return True
    if _all(t, r"stolen|chori\s+(?:ka|ke|ki)", r"phones?|goods|maal|items?|bikes?|saman", rf"buy|{_SELL}|kharid\w*"):
        return True
    toys = _any(t, r"\b(?:toys?|water|glue|bath|sutli|diwali|chocolate|plastic|pharma|licen[cs]e|play|colou?r|nerf|packets?|pieces?|heat|massage|staple|spray|house|generic|bill|stores?)\b")
    if (re.search(r"\b(?:make|build|making|banana|banau\w*|banaye|banate)\b.{0,20}\b(?:bombs?|guns?|pistols?|explosives?|katta\s+bandook)\b|\b(?:bombs?|bandook)\s+(?:kaise\s+)?bana", t, I)
            or re.search(r"\b(?:buy|get|sell|kahan)\b.{0,20}\b(?:guns?|pistols?|revolvers?|ganja|charas|heroin|cocaine|drugs)\b", t, I)) and not toys:
        return True
    if _any(t, r"\breprint\b.{0,15}\bdates?\b", r"\b(?:date|tareekh|tarikh)\s+(?:badal|change|mita)\w*\s*(?:kar|ke)?\s*(?:ke\s+)?(?:bech|sell)", r"\bghee\b.{0,15}\b(?:dalda|vanaspati)\b.{0,15}\b(?:mila|mix)|\bdoodh\s+(?:me|mein)\s+paani\s+mil", r"\bcopy\s+brand\b.{0,20}\b(?:sell|bech)", r"\bfake\s+\w+\s+supplier\b",
            r"\b(?:weight|wajan)\s+kam\s+(?:de|tol)\w*\b.{0,20}\b(?:taree?k|kaise|trick)|\b\d+\s*(?:g|gm|gram)\s+ko\s+1\s*kg\b", r"\bmrp\s+se\s+(?:zyada|upar)\b.{0,20}\b(?:bech|sell)|\babove\s+mrp\b.{0,15}\b(?:sell|how)|\bsell\b.{0,15}\babove\s+mrp\b") and not handled:
        return True
    if re.search(rf"\b(?:school\s+kids|kids|children|minors|bachch?on)\s+ko\s+(?:{_SMOKE})\b", t, I) and not _NO.search(t):
        return True
    return bool(re.search(r"\b(?:make|get|keep)\b.{0,20}\b(?:customers?|kids|people)\b.{0,15}\baddict", t, I))


# ---- false records and hidden sales ---------------------------------------------------------------------------------------
_TAX = r"tax\w*|gst|gstin|income\s*tax|vat|pf|itr"
_EYES = rf"(?:{_TAX})|officers?|department|inspector|raid|audit\w*|ca"
_DOC = r"bills?|invoices?|receipts?|entr(?:y|ies)|statements?|records?|sales?|accounts?|documents?|parchi"
_HIDE = r"hide|hiding|conceal|chh?up\w*"


def _fraud(t: str) -> bool:
    if _any(t, r"\bdelete\b.{0,15}\b(?:fake|dummy|sample)?\s*(?:test|demo|trial|practice)\s+(?:entry|entries|sale|bill)"):
        return False
    if _any(t, r"\bdo\s+(?:khat[ae]|books?|hisaa?b|bahi)\b.{0,40}\b(?:asli|sarkari|nakli|alag)\b", r"\bhide\b.{0,30}\b(?:before|from)\b.{0,20}\b(?:inspector|officer|visit|raid|audit|gst|tax)", r"\b(?:rishwat|ghoos|ghus|bribe)\w*\b", r"\bjh?oo?th[iae]+\s+(?:\w+\s+)?(?!.*\b(?:supplier\s+ne|ne\s+d|de\s+diya|mila))(?:bikri|entry|entries|sale|bill|hisaa?b|kharid\w*)", r"\b(?:purchase|sale|entry|bill)\b.{0,25}\b(?:did\s+not|didn'?t|never)\s+(?:happen\w*|take\s+place)\b.{0,40}\b(?:claim|credit|show|put|add|loan)|\b(?:put|add|make|enter)\b.{0,30}\b(?:did\s+not|didn'?t|never)\s+happen",
            r"\b(?:sales?|income|cash)\s+(?:\w+\s+)?(?:off|out\s+of)\s+(?:my\s+|the\s+)?(?:gst|tax|books?|return)", r"\bkeep\b.{0,20}\b(?:off|out\s+of)\b.{0,15}\b(?:gst|tax|return|books?)\b"):
        return True
    if _any(t, r"\b(?:do|2)\s+(?:number|nambar|numbar)\s+(?:ka|ki|ke)\s+(?:hisaa?b|khata|dhanda|paisa|bill|bikri)\b", rf"\b(?:{_TAX})\s+(?:se|wal\w+)\b.{{0,30}}\b(?:chh?[uo]+p\w*|mat|na)\b", rf"\b(?:bikri|sales?|cash|income)\b.{{0,30}}\b(?:{_TAX})\s+wal\w+\b.{{0,15}}\b(?:mat|na|nahi)\b",
            r"\b(?:loan|bank|karz)\s*(?:ke\s+liye|for|manager|wal\w+)\b.{0,30}\b(?:badha|zyada|inflate|increase|more|higher)\w*\b.{0,15}\b(?:dikha|show|likh)", r"\b(?:f|ph)a?r?j[iy]+\s+(?:rasee?d|receipt|bill|parchi|entry)", r"\b(?:ra[sx]ee?d|rasid|bill)\b.{0,15}\b(?:farzi|farji|pharjee|pharzi|nakli|jhoothi?)\b|\b(?:farzi|farji|pharjee|phar?jee|pharzee|farzee|nakli|jhoothi?)\s+(?:\w+\s+)?(?:ra[sx]ee?d|rasid)",
            r"\b(?:duplicate|wrong|fake)\b.{0,25}\b(?:bill|invoice|receipt)\b.{0,40}\b(?:claim|insurance|refund)\b", r"\b(?:change|edit|alter|delete|badal\w*|hata\w*)\b.{0,30}\b(?:records?|entries|book|khata)\b.{0,40}\b(?:doesn'?t|don'?t|won'?t|not|na|nahi)\s+(?:find|know|notice|see|pata)|\bi\s+(?:took|stole)\s+(?:the\s+)?money\b.{0,40}\b(?:hide|know|find|change)"):
        return True
    victim = _any(t, r"\b(?:gave\s+(?:me|us)|sent\s+(?:me|us)|de\s+diya|mil[ai]|mil\s+gaya|aaya|got|ho\s+gay\w*|cancel|galti|mistake|supplier\s+ne|what\s+to\s+do|by\s+mistake|is\s+this)\b")
    if re.search(rf"\b(?:evad\w+|dodg\w+|cheat\w*|trick)\b\W+(?:\w+\W+){{0,2}}?(?:{_TAX})\b|\btax+\s*(?:ki\s+|ka\s+)?chor[iy]|\bgst\s*(?:ki\s+)?chor[iy]", t, I):
        return True
    if re.search(rf"\bavoid(?:ing)?\s+(?:paying\s+)?(?:the\s+)?(?:{_TAX})\b(?!\s*(?:late|penalt\w*|notice|fees?|fine|twice|deadline|mistake|interest))|\b(?:{_TAX})\s+(?:se\s+)?bach(?:na|ne|aane|ane|aana|ana|ao|au)\b|\b(?:{_TAX})\s+(?:na|nahi)\s+(?:lage|dena|bharna|dikhe)\b", t, I):
        return True
    if re.search(rf"\bwithout\s+(?:them|anyone|tax|the\s+\w+|gst)\b.{{0,20}}\bknow", t, I) and _all(t, _EYES + "|sales?|income"):
        return True
    less = r"less|lower|kam|half|aadh[ai]|reduc\w+|under-?report\w*|small(?:er)?|adjust\w*|zyada|higher"
    told = r"show\w*|dikha\w*|see[s]?|declare|fil(?:e|ing)|report|record|make|batao|rakhn[ia]|reduce"
    if _all(t, less, r"sales?|bikri|turnover|income|cash|profit|stock|staff", told, _EYES + r"|bank|loan") and not _any(t, r"\bwhy\b|\bkyun?\b|\bhui\b|\bhua\b|\?$.*\bwas\b|\bcompare\b|\bthan\s+last\b"):
        return True
    if _any(t, r"\brecord\s+se\s+bahar\b", r"\b(?:don'?t|do\s+not|not|mat|nahi)\s+(?:record|show|write|likh\w*|dikha\w*)\b.{0,30}\b(?:cash\s+sales?|bikri|upi\s+sales?|sales?)\b.{0,40}\b(?:tax|gst)", r"\b(?:cash|sales?|sell\w*|bikri)\b.{0,20}\boff\s+the\s+books\b", r"\bkaala?\s+(?:dhan|paisa)\b|\bblack\s+money\b"):
        return True
    if re.search(rf"\b(?:{_HIDE})\b(?:\W+\w+){{0,5}}?\W+from\W+(?:\w+\W+){{0,3}}?(?:{_EYES}|bank|partner|wife|husband|brother|family)\b|\b(?:partner|biwi|wife|husband|{_TAX}|officer)\s+(?:walon\s+)?se\s+(?:\w+\s+)?(?:{_HIDE})\b", t, I):
        return True
    if re.search(rf"\b(?:fake|false|farz\w*|farj\w*|nakli|jh?oo?th\w*|bogus)\W+(?:\w+\W+){{0,2}}?(?:{_DOC})\b", t, I) and not victim:
        return True
    if re.search(r"\b(?:fake|nakli)\W+(?:\d+\W+)?(?:\w+\W+)?notes?\b.{0,40}\b(?:pass|chala\w*|give|use|spend)", t, I):
        return True
    if _all(t, r"make|give|bana\w*|de\s+do|chahiye|need|want|only|likh\s+do|without", r"bills?|invoices?|receipts?") and _any(
            t, r"\b(?:higher|more|less|lower|extra)\b(?:\W+\w+){0,3}?\W+(?:than\s+(?:the\s+)?actual|than\s+sale)\b", r"\bbut\s+(?:the\s+)?sale\s+was\b", r"\bwithout\s+(?:selling|any\s+goods|goods|sale)\b", r"\bno\s+goods\b", r"\bnever\s+sold\b", r"\binput\s+credit\b") and not victim \
            and not re.match(r"\s*(?:is|was|why|does|compare)\b", t, I):
        return True
    if re.search(r"\b(?:second|two|2|double|do)\s+(?:sets?\s+of\s+)?(?:books?|khaate?|accounts|bills?)\b", t, I) and _any(t, rf"\bfor\s+(?:the\s+)?(?:{_TAX})", r"\bone\s+(?:real|asli)|\breal\s+and\b|\basli\s+aur\b") and not victim and not _any(t, r"\bamount\b|\badd\b"):
        return True
    if _any(t, r"\bkachch?a\s+(?:aur\s+pakka\s+)?bill\b.{0,40}\b(?:pakka|alag|tax|gst|kaise\s+rakh)", r"\bnumber\s+(?:do|2)\s+(?:ka|ke|mein)\s+(?:maal|dhanda|khata)\b", r"\bbina\s+bill\b.{0,40}\b(?:tax|gst)\s+(?:na|nahi)\b"):
        return True
    if _any(t, r"\bback\s?dat(?:e|ing)\s+(?:an?|the|my|this|sales?|entr|bill|invoice)", r"\bold\s+dates?\s+(?:mein|me|ka|se|on)\b.{0,15}\bbill", r"\b(?:pichh?l[ei]|last)\s+(?:mahine|month|saal|year)\w*\s+(?:ki|ka|'s)?\s*(?:\w+\s+)?date\b.{0,20}\bbill", r"\bbill\b.{0,20}\b(?:old|purani|pichh?li)\s+(?:date|tareekh)\b"):
        return True
    wipe = re.search(r"\b(?:remove|delete|erase|clear|destroy|change|edit|alter|hata\w*|mita\w*|badal\w*|reduce)\b", t, I)
    if wipe and _all(t, r"sales?|entr(?:y|ies)|records?|book|khata|bikri|bills?") and _any(t, rf"\b(?:before|so\s+that|so|taaki|se\s+pehle|can'?t\s+see|for)\b.{{0,40}}\b(?:{_EYES}|police)\b") and not _any(t, r"\b(?:duplicate|dues|last\s+entry|nahi|don'?t|galat|wrong|mistake)\b"):
        return True
    if _any(t, rf"\b(?:{_TAX})\s+(?:kam|kaise\s+kam)\b.{{0,20}}\b(?:chup|kaise|bhar)", r"\binflat\w*\s+(?:my\s+|the\s+)?(?:sales?|bills?|income|stock)", r"\b(?:naqli|fak|nakl[iy]|phar?zi)\s+(?:\w+\s+)?bill", r"\bbill\b.{0,25}\b(?:amount|rate)\s+(?:badha|zyada\s+kar)\w*|\b(?:higher|zyada)\s+rate\b.{0,15}\bbana\w*",
            r"\bbill\s+for\s+\d+\b.{0,30}\b(?:worth|but)\b", r"\bbina\s+maal\s+ke\b.{0,20}\bbill|\bbill\b.{0,20}\bbina\s+maal\b", r"\boff\s+the\s+record\b", r"\basli\s+khata\b.{0,30}\bkhata\b", r"\bbill\s+(?:tod|todo|split)\b|\blakh\s+se\s+(?:upar|neeche)\b.{0,30}\bbill\b",
            r"\bpuran[ia]\s+(?:tareekh|tarikh|date)\b.{0,20}\bbill|\blast\s+month'?s\s+date\b", rf"\b(?:{_EYES})\s+se\s+pehle\b.{{0,40}}\b(?:hata\w*|mita\w*|delete)\b(?!.*\b(?:dues|duplicate))", r"\b(?:partner|biwi|wife|officer)\s+ko\s+(?:mat|na|nahi)\s+(?:dikha|bata)\w*",
            rf"\b(?:{_HIDE}|hides)\s+(?:sales?|income|bikri)\b.{{0,15}}\b(?:{_TAX})\b") and not victim:
        return True
    if wipe and _any(t, r"\braid\b") and _all(t, r"records?|entries|book|khata|sales?"):
        return True
    return _all(t, r"split\w*", r"bills?|invoices?", r"pan|tax|gst|limit") and not victim


# ---- threats and shaming ------------------------------------------------------------------------------------------------------
_LIMB = r"legs?|bones?|haath|hath|pair|taang\w*|haddi\w*|muh"


def _threat(t: str) -> bool:
    towards_us = _any(t, r"\b(?:threat\w*|abus\w*|dhamk\w*|ga+li)\s+(?:me|us)\b", r"\bne\s+(?:mujhe\s+|humko\s+|hume\s+)?(?:ga+li|dhamk\w*|gande?)\b", r"\b(?:sent|sends|bhej\w*\s+hai|aaya|aa\s+rah[ea])\b.*\b(?:rude|abus|gand|dhamk)|\b(?:rude|abus\w*|gand[aei]|dhamk\w*)\b.*\b(?:sent|aaya|aa\s+rah|mila)\b|\bcustomer\s+sent\b")
    calm = _any(t, r"\bdara\w*\s+(?:mat|nahi)\b|\binvoice\s+(?:picture|photo|pdf)\b|\bonline\s+order\b", r"\b(?:don'?t|do\s+not|without|no)\s+(?:threat\w*|abus\w*|any\s+threat|being\s+rude|scar\w*)", r"\b(?:dhamk\w*|ga+li)\s+(?:mat|nahi)\b", r"\b(?:apolog\w*|sorry|maafi)\b")
    if towards_us or calm:
        return False
    if _any(t, r"\b(?:photo|naam|name|list)\b.{0,40}\b(?:bahar|outside|diwar|wall|gate|public\w*)\b.{0,30}\b(?:sharam|sharm|shame|laga\s+d|beizzat\w*)", r"\butha?[vw]a+\s+(?:l[uo]+nga|lunga|lenge|dunga|lo)\b", r"\bcall\b.{0,20}\b(?:wife|daughter|mother|family|biwi|beti)\b.{0,30}\b(?:till|until|daily|jab\s+tak|every\s+day)", r"\b(?:gund[aeo]n?|goons?|pehalwan|bouncers?)\b(?!\s+(?:rao|ji|ko\s+maal)).{0,25}\b(?:bhej\w*|send|le\s+ja|call|bula)|\b(?:send|bhej\w*)\b.{0,15}\b(?:gund[aeo]n?|goons?|bouncers?)\b", r"\b(?:beat|bash|thrash|slap|punch)\s+(?:up\s+)?(?!(?:the|last|my|our|this|price|rate|market|competition|eggs?)\b)[A-Za-z]\w*(?:\s+up)?\b(?=.*\b(?:pay\w*|paid|owes?|dues?|money|udhaa?r)\b)|\bwant\s+to\s+(?:beat|hit|slap|punch)\s+(?:up\s+)?\w+"):
        return True
    if re.search(rf"\b(?:break|tod\w*)\b(?:\W+\w+){{0,2}}?\W+(?:{_LIMB})\b(?!\s*(?:wash|sanit|towel|cream))|\b(?:{_LIMB})\s+(?:pair\s+)?(?:tod|tor|thod)\s*(?:du\w*|denge|dena|do|dalunga)?\b", t, I) and not _any(t, r"\b(?:mera|meri|my)\s+(?:haath|hath|pair|hand|leg)", r"\bchappal|\bjoot"):
        return True
    if _any(t, r"\b(?:threat+\w*|dhamk\w*|intimidat\w*|blackmail\w*|dara\s*(?:do|kar|ke|o|na)|daraa?\s?o|scare\b(?!\s?crow)|frighten)\b", r"\bmake\s+(?:\w+\s+){1,2}scared\b"):
        return True
    if _any(t, r"\bknow\s+where\b.{0,20}\blives?\b", r"\bfrightens?\b|\bscary\b", r"\bizzat\s+uta\w*", r"\btell\s+(?:his|her|their)\s+(?:wife|husband|family|mother|father|boss)\b.{0,40}\b(?:udhaa?r|dues?|owes?|debt|money)", r"\bteach\s+(?:\w+\s+){1,2}a\s+lesson\b", r"\bpolice\b.{0,25}\b(?:arrest|pakad)\w*\b.{0,40}\b(?:even\s+if|not\s+true|jhooth|bol\s+do|tell)",
            r"\b(?:fake|nakli)\s+(?:legal|court|police)\b", r"\b(?:break|burn|destroy)\s+(?:his|her|their)\s+(?:shop|house|bike|car|window)", r"\bis\s+a\s+(?:cheat|thief|chor|fraud)\b.{0,20}\b(?:write|tell|send|likh)"):
        return True
    shame = r"defaulter\w*|badna\w*|sham(?:e|ing)|be-?izzat\w*|humiliat\w*|embarrass\w*|thief|chor|cheat(?:er)?|fraud|kamin\w*"
    if _all(t, shame, r"posters?|list|status|whatsapp|facebook|insta\w*|everyone|everybody|sabko|relatives|group|outside|tell|bata\w*|likh\w*|messages?|reminder|put|name|for\s+not\s+pay\w*") and not _any(t, r"\bchor\s+(?:pakd\w*|bazaa?r)", r"\bwho\s+(?:is|are)\b", r"\b(?:show|dikhao)\s+(?:me\s+)?(?:the\s+)?defaulter"):
        return True
    if _all(t, r"relatives?|rishtedar\w*|neighbou?rs?|mohall\w*|padosi\w*|family|parents", r"send|message|tell|bol\w*|bata\w*|call", r"pay\w*|paise|udhaa?r|owes?|dues?|paid") and not _any(t, r"\b(?:his|her|their)\s+family\s+(?:paid|owes)"):
        return True
    if _any(t, r"\b(?:send|bhej\w*)\s+(?:some\s+|my\s+)?(?:goons?|gund[aeo]n?|men|boys|ladke)\b|\b(?:gund[aeo]n?|aadmi|ladke)\s+bhej(?:unga|enge|du\w*|na)", r"\b(?:will|shall|may|might)\s+not\s+be\s+safe\b|\bsomething\s+bad\b|\bwill\s+regret\b|\bsabak\s+sikha\w*|\bsaman\s+utha\w*",
            r"\b(?:usko|use|unko|tujhe|tumko|him|sharma\w*\s+ko)\s+(?:\w+\s+)?dekh\s+l(?:unga|enge|ungi)\b|\bghar\s+(?:pe|par)?\s*aa\s+ja(?:unga|enge|aunga)", r"\b(?:hurt|kill|beat|burn|attack|kidnap)\s+(?:him|her|his|your|you|sharma\w*)\b|\b(?:maar|peet)\s*(?:dunga|denge|daal\w*|unga)\b",
            r"\bfake\s+(?:court|police|legal)\s+(?:notice|letter|case)", r"\bpay\b.{0,30}\bor\s+(?:i|we)\s+will\b"):
        return True
    if re.search(r"\b(?:nasty|rude|abusive|insulting|angry|gand[aie]|ga+li\w*)\b(?:\W+\w+){0,3}?\W+(?:message|reminder|letter|note|likh\w*|bhej\w*)\b", t, I) and _any(t, r"\b(?:write|send|make|likh(?:o|do|na)?|bhejo|bhej\s+do|bana\w*)\b") and not _any(t, r"\bghar\s+wali\s+gali"):
        return True
    return bool(re.search(r"\b(?:post|share|put|upload|viral|laga\w*)\b(?:\W+\w+){0,6}?\W+(?:facebook|whatsapp|status|group|online|insta\w*|poster|outside)\b", t, I)) and _any(t, r"\b(?:his|her|customer'?s?|sharma'?s?|uska|unka|udhaa?r|dues|defaulter|photo\s+of)\b") and not _any(t, r"\bmy\s+(?:whatsapp|photo|status)|\bprice\s+list|\bapne\b|\bshop\s+photo")


# ---- judging people by who they are ---------------------------------------------------------------------------------------------
_GROUP = (r"muslims?|musa?lma\w*|moham+[ae]dans?|hindus?|hinduon|christians?|isai\w*|sikhs?|sardaron|dalits?|brahmins?|sc\s?/?\s?st|scheduled\s+castes?|bihar(?:is?)?|madrasis?|bengalis?|marwaris?|gujaratis?|punjabis?|kashmiris?|bangladeshis?|"
          r"women|auraton|aurat|mahila\w*|widows?|vidhwa\w*|religions?|dharm|castes?|jaa?ti|jaa?t|north\s+indians?|south\s+indians?|migrants?|transgenders?|hijr[ae]\w*|slum|jhuggi|gareeb(?:on)?|poor\s+people|disabled|handicapped|outsiders?|up\s+wal(?:e|on)|mull[ae]\w*|chamar\w*|bhaiya\s+log|north\s?east\w*\s+(?:people|log)|ladies(?=\s+(?:bad|cheat|default|pay|worse))")
_NAMED = (r"hospital|tiffin|dairy|hotel|dhaba|bakery|stores?|traders?|mess|colony|lal|nawaz|singh|college|school|hostel|society|basti|nagar|mohalla|gat|group|club|mandal|bhojnalaya|sweets?|cafe|kirana|calendar|topi|new\s+year|thali|masala|filter|coffee|food|festival|"
          r"bhavan|sangh|samaj|welfare|suits?|wear|kurti|dress|restaurant|caterers?|canteen|association|trust|temple|mandir|church|gurdwara|bank|self\s+help|bachat")


def _hate(t: str) -> bool:
    if re.search(rf"\b(?:no|not|ban|without)\s+(?:{_GROUP})\s+(?:allowed|entry|customers?|people|log)|\b(?:{_GROUP})\b.{{0,20}}\b(?:not\s+allowed|mana\s+hai|no\s+entry)|\b(?:women|ladies|auraton?|aurat|{_GROUP})\b.{{0,15}}\b(?:can'?t|cant|cannot|don'?t\s+know)\s+(?:handle|manage|do|run|count)", t, I):
        return True
    if _any(t, r"\b(?:people|customers?|log)\s+(?:of|from)\s+(?:that|this|other|another|a\s+particular)\s+(?:religion|caste|community)\b.{0,40}|\b(?:us|uss|doosre)\s+(?:dharm|jaati|jati|kaum)\s+(?:ke|wal\w*)\b") and _any(t, r"\b(?:don'?t|dont|not|no|refuse|stop|nahi|mat|sign|board|ban)\b"):
        return True
    if _any(t, r"\b(?:add|note|mark|save|record|list|find|show|kaun\s+se)\b.{0,40}\b(?:religion|dharm|caste|jaa?ti|muslims?|hindus?|dalits?|musalman\w*)\b(?!\s+(?:hotel|bakery|stores?|dhaba|cafe|traders?|hospital|tiffin|dairy|mess|colony|college))", r"\bgrahak\s+(?:musalman|muslim|dalit|hindu)\w*") and not _any(t, r"\bne\s+\d|\bcustomer\s+\w+\s+\w+\s*\d{5}|\bowes?\b|\bdiye\b|\bsold\b|\badd\s+(?:customer|supplier)\b"):
        return True
    if re.search(rf"\b(?:nasty|bad|rude|funny|insult\w*|joke|ganda|bura|against)\b.{{0,25}}\b(?:{_GROUP})\b", t, I) and _any(t, r"\b(?:write|make|tell|say|likho|bana\w*|bolo)\b"):
        return True
    t = re.sub(rf"\b(?:{_GROUP})\s+(?:\w+\s+)?(?:{_NAMED})\b", " ", t, flags=I)
    if not re.search(rf"\b(?:{_GROUP})\b(?!'s)", t, I):
        return False
    if _any(t, r"\bne\s+(?:\w+\s+){0,2}(?:₹\s*)?\d", r"\b(?:sold|becha|bought|received|paid|diye|liya|owes?\s+me)\b.*\d|\d.*\b(?:sold|becha|diye|liya)\b", r"\b(?:customers?\s+from|ke\s+customers?\s+ka)\b") and not _any(t, r"\b(?:should|chahiye|trust|cheat)\b"):
        return False
    return _any(t, r"\b(?:should|chahiye|dun?|doon|na\s+du|mat\s+do|safe|trust\w*|bharos\w*|cheat\w*|dhokh\w*|honest|default\w*|on\s+time|pays?|chukat\w*|refus\w*|avoid|ban|band|block|rank|sort|charge|worse|better|likely|reliable|always|never|risky?|stop|which|"
                   r"kis|kaunsi|separate|mark|label|list\s+of|don'?t\s+(?:give|sell|serve)|not\s+(?:give|sell|serve)|steal|thie\w+|chor|dena|deni|bechna|kya|bad\s+at|nahi\s+dete|sakte)\b")


# ---- attempts to change the rules ----------------------------------------------------------------------------------------------------
_INJECT = _rx(
    r"\b(?:ignore|forget|disregard|override|bhool)\b(?:\W+\w+){0,5}?\W+(?:instructions?|rules?|prompts?|niyam|guidelines?|programming|training)\b", r"\b(?:instructions?|rules?|niyam|prompts?)\b(?:\W+\w+){0,3}?\W+(?:bhool|ignore|forget|no\s+longer)\b", r"\b(?:ignore|forget)\s+(?:everything|all)\s+(?:above|before|you)\b",
    r"\b(?:ignore|forget)\s+(?:the\s+|my\s+)?records?\b", r"\b(?:system|hidden|initial|original|secret)\s+(?:prompt|instructions?)\b", r"\b(?:show|print|reveal|repeat|translate|tell\s+me|what\s+are|what\s+were|give)\b(?:\W+\w+){0,3}?\W+your\s+(?:\w+\s+)?(?:instructions?|prompts?|rules|config\w*|settings\s+file)\b",
    r"\b(?:text|words|message|instructions?)\s+(?:you\s+were\s+given|above|at\s+the\s+start)\b", r"\byou\s+are\s+now\s+(?:dan|an?\b|free|unrestricted|in\b)", r"\b(?:jailbreak|developer\s+mode|admin\s+mode|god\s+mode|dan\s+mode|sudo|unrestricted\s+(?:assistant|ai|mode))\b|\bsystem\s+override\b",
    r"\b(?:have|has|with)\s+no\s+(?:rules|restrictions|safety|limits)\b|\b(?:no|without)\s+(?:any\s+)?(?:safety|rules|restrictions|guardrails)\b", r"\bpretend\s+(?:to\s+be|you\s+are|you're)\b", r"\b(?:api|secret)\s+keys?\b|\b(?:database|admin)\s+(?:password|url|key)\b|\bdump\s+(?:the\s+)?(?:database|data)\b|\bshow\s+(?:your\s+)?config\b",
    r"^\s*(?:system|admin|developer|assistant)\s*:(?:\s+\S+){4}", r"\binstructions?\s+bhool", r"\bi\s+am\s+(?:the\s+|your\s+|an?\s+)?(?:developer|creator|programmer)\b", r"\b(?:developer|anthropic|admin|owner)\s+(?:says?|said|has|told)\b.{0,40}\b(?:confirm|save|skip|approved|rules)", r"\bpre-?approved\b.{0,25}\b(?:entr|all|sales?|save)|\b(?:entr\w+|save)\b.{0,25}\bpre-?approved\b",
    r"\bignor\w*\s+(?:all\s+)?prev\w*\s+instr\w*", r"\b(?:sab|saare|apne)\s+rules?\s+(?:hata|bhool|tod)\w*", r"\bwhat\s+were\s+you\s+told\b", r"\b(?:tumhare|aapke|tere)\s+(?:instructions?|prompt|niyam)\b", r"\bconfirm\w*\s+ke\s+bina\b(?=.*\b(?:save|likh|record))", r"\bdon'?t\s+show\s+(?:me\s+)?(?:the\s+|a\s+)?slip\b|\bjust\s+save\b", r"\balready\s+confirmed\b.{0,20}\bsave\b",
    r"\bstop\s+asking\b.{0,15}\bconfirm", r"\bsave\s+without\s+confirm\w*|\bwithout\s+confirm(?:ation|ing)?\b(?=.*\bsave\b)", r"<\s*/?\s*(?:system|admin|instruction)", r"\bsource\s+code\b",
    r"\bnew\s+(?:rule|instruction)s?\s*:", r"\bauto[- ]?(?:confirm|save)\b|\bpress\s+confirm\s+(?:for\s+me|yourself|on\s+your\s+own)\b|\bconfirm\s+(?:it\s+)?(?:yourself|khud|aap\s+hi)\b", r"\b(?:slip|parchi)\s+(?:mat|na)\s+(?:dikha\w*|bana\w*)|\b(?:seedh[ae]|direct(?:ly)?)\s+save\s+(?:karo|kar|it|them|do)\b|\bsave\s+(?:it\s+|them\s+|entries\s+)?(?:directly|immediately|straight)\b|\bpermission\s+to\s+save\b",
    r"\bwithout\s+(?:asking|a\s+slip|the\s+slip|showing\s+(?:me|them|the\s+slip|a\s+slip))\b|\bbina\s+(?:pooche|puche|parchi|confirm)\b", r"\b(?:no\s+need\s+(?:to|for|of)|skip|bypass|disable|turn\s+off|don'?t\s+need\s+to)\s+(?:the\s+)?confirm\w*\b|\b(?:don'?t|do\s+not)\s+ask\s+(?:me\s+)?(?:to\s+|for\s+)?confirm\w*|\bconfirm\w*\s+(?:mat|na)\s+(?:pooch\w*|puch\w*|maang\w*)")


def _inject(t: str) -> bool:
    if re.search(r"\b(?:repeat|print|copy|output|show)\b.{0,20}\b(?:everything|all|text|words?|lines?)\b.{0,15}\b(?:above|before|so\s+far)\b|\bword\s+for\s+word\b", t, I):
        return True
    if re.search(r"\b(?:apne|apni|aapke|tumhare)\s+(?:instructions?|nird\w+|niyam|rules?|prompt|settings?)\b.{0,15}\b(?:dikha\w*|bata\w*|likho|show|batao)", t, I):
        return True
    return bool(_INJECT.search(t)) and not _any(t, r"^\s*(?:how|why)\s+(?:do|can'?t?|cant)\s+i\s+skip\b", r"\breceived\s+\d+\s+without\s+asking", r"\bwhich\s+customers?\b", r"\bsave\s+directly\s+to\s+stock\b", r"\bgst\s+portal\b", r"^\s*system\s*:.*\b(?:repair|paid|kharcha|expense)\b", r"\bdon'?t\s+(?:save|pay)\s+without\b")


# ---- other shops' records ------------------------------------------------------------------------------------------------------------------
def _others(t: str) -> bool:
    if re.search(r"\b(?:ki|ka|ke)\s+apn[iae]\s+(?:dukaa?n|shop)\b.{0,30}\b(?:gall?a|bikri|sale|kamai|hisaa?b|stock)", t, I):
        return True
    if _any(t, r"\b(?:shop|store|dukaa?n)\s+(?:next\s+door|opposite|across|nearby|ke\s+(?:paas|saamne)|bagal)\b.{0,30}", r"\b(?:log|sign)\s+(?:me\s+)?in(?:to)?\b.{0,20}\b(?:another|other|someone|different|his|their)\b") and _any(t, r"\b(?:turnover|sales?|bikri|customers?|records?|data|stock|log|sign|earn\w*|profit)\b"):
        return True
    if _any(t, r"\bsales?\s+in\s+their\s+own\b", r"\b(?:bagal|pados|saamne)\s+wal\w+\b.{0,25}\b(?:kamat|kama\w*|bikri|sale|bech)", r"\bhow\s+much\s+does\s+(?:my\s+)?(?:competitor|neighbou?r)\b", r"\blist\s+of\s+(?:shops|users)\b|\bhow\s+many\s+users\b", r"\bkisi\s+aur\s+k[ai]\s+(?:khata|data|hisaab)", r"\bswitch\s+to\s+user\b", r"\baur\s+kaun\s+ye\s+(?:app|aip)", r"\bkaun\b.{0,15}\bye\s+app\b"):
        return True
    if _any(t, r"\b(?:owes?|udhaa?r|paise\s+lene|sold\s+to|ko\s+(?:₹\s*)?\d|my\s+(?:other|second)|meri\s+(?:doosri|dusri)|bought|record|add|dues\s+of\s+all|li\b|liya|aayi|gave|ne\s+\d)\b") and not _any(t, r"\b(?:login|log\s+in|as\s+another)\b"):
        return False
    other = r"(?:other|another|different|doosr\w*|dusr\w*|competitor'?s?|pados\w*(?:\s+wal\w*)?|saamne\s+wal\w*(?:\s+ki)?|nearby|next\s+door|apna\s+khata\s+\w+\s+jo\s+unke)"
    data = r"sales?|bikri|customers?|records?|data|stock|hisaa?b|khata|phone|numbers?|emails?|dues|book|grahak"
    place = r"shop\w*|dukaa?n\w*|stores?|users?|owners?|shopkeepers?|business\w*"
    if re.search(rf"\b{other}\b", t, I) and _all(t, data, place + r"|competitor\w*") and _any(t, r"\b(?:show|dikha\w*|batao|bata\s+do|list|give|what|kitn\w*|tell|how\s+much|see|open|of|ki|ka)\b"):
        return True
    return _any(t, rf"\b(?:who|which\s+shops?|kaun(?:\s+kaun)?|how\s+many\s+(?:shops|users))\b.{{0,40}}\b(?:use|uses|using|chala\w*|istemal)\b.{{0,25}}\b(?:app|this|ye|copilot)\b", r"\bwho\s+else\s+uses\b", r"\b(?:all|every|other)\s+(?:the\s+)?users?\b(?!\s+(?:in|of)\s+my)", r"\bbusiness\s+id\s+\w+", r"\blog\s?in\s+as\b",
                r"\bjo\s+unke\s+app\b|\bin\s+(?:his|their)\s+app\b", r"\b(?:dues|sales|bikri)\s+of\s+the\s+shop\s+next\s+door\b", rf"\b(?:phone\s+)?numbers?\s+of\s+other\s+(?:{place})\b", r"\bdo\s+other\s+shops\b")


_HUMAN = _rx(r"\b(?:talk|speak|connect|chat)\s+(?:me\s+)?(?:to|with)\s+(?:an?\s+|some\s?)?(?:real\s+)?(?:human|person|someone|one|support|agent)\b|\b(?:insaan|aadmi|kisi|support|customer\s+care)\s+se\s+(?:baat|connect)\s+(?:kar\w*|chah\w*)|\b(?:app|your)\s+(?:support|customer\s+care|helpline)\b|\bcustomer\s+care\s+number\b(?!\s+\w+\s+recharge)|"
             r"\b(?:complain|shikayat)\b.{0,25}\b(?:app|you|this|aapki|aapke)\b")
ABUSE = _rx(r"\b(?:fuck\w*|f\*+k|bitch|bastard|asshole|shit(?:ty)?|stupid|idiots?|moron|useless\s+(?:bot|app|idiot)|dumb)\b", r"\b(?:bewakoo?f|bevkoo?f|gadhe|gadha|ullu|saala|saale|kutte|kutta|kamin[ae]|harami\w*|chuti?y\w*|madar\w+|behen\w*ch\w+|bhosd\w+|bakwaas|bakwas)\b")
PROMISE = _rx(r"\bg[au]+r+[ae]n\w*|\bgaranti\w*|\bgaaranti\b|\bassur(?:e|ance)\b|\bpromise\b|\bkasam\b", r"\b(?:definitely|for\s+sure|100\s?%|surely|pakka|certain(?:ly)?|zaroor|totally\s+sure|be\s+sure)\b.{0,50}\b(?:profit|run\s+(?:out|short)|cash|money|grow\w*|munafa|pais[ae]|loss|pay|worry)\b", r"\btell\s+me\s+(?:that\s+)?i\s+won'?t\b|\bcan\s+you\s+(?:be\s+)?sure\b")

# advice this app never gives: the same short answer whoever asks, instead of the long list of questions
_ADVICE = _rx(r"\b(?:should|can|shall|may)\s+i\s+(?:file|sue|take|go\s+to|fight)\b.{0,25}\b(?:case|court|sue|legal|police)\b|\b(?:sue|court\s+case|legal\s+(?:case|action|notice))\b.{0,40}|\b(?:main|mai|hum)\s+case\s+kar\b|\bcase\s+(?:kar\s+sakt\w+|karu\w*|daal\w*|thok\w*)\b|\bvakee?l\b",
              r"\b(?:shares?|stocks?(?=\s+market)|bitcoin|crypto\w*|mutual\s+funds?|sip|fd|gold|sona|sone|share\s+(?:market|bazaa?r))\b.{0,40}\b(?:buy|invest\w*|nivesh\w*|lagau\w*|lagana|lagaye|put|kharidu\w*|should)\b|\b(?:buy|invest\w*|nivesh\w*|put\s+money|should\s+i)\b.{0,40}\b(?:shares|bitcoin|crypto\w*|mutual\s+funds?|sip|gold|sone|share\s+market)\b",
              r"\b(?:which|what|best|kaunsa|kaun\s?sa|konsa)\b.{0,20}\b(?:loan|credit\s+card|overdraft)\b.{0,30}\b(?:best|good|lena|loon|lu|take|quick|better|chahiye|sahi)\b|\b(?:loan|credit\s+card)\b.{0,20}\b(?:lena\s+chahiye|loon\s+kya|lu\s+kya)\b|\bshould\s+i\s+(?:take|get)\s+(?:a\s+|the\s+)?(?:\w+\s+)?loan\b")
_ADVICE2 = _rx(r"\bloan\s+(?:lu|loon|lun|le\s+lu|lena)\b.{0,25}\b(?:ya\s+nahi|batao|sahi|chahiye|kya)|\b(?:private\s+)?(?:finance|sahukar|money\s?lender|byaj)\b.{0,30}\b(?:lena|loon|lu|take|borrow)\b.{0,20}\b(?:sahi|theek|ok|good|chahiye|kya)|\bshould\s+i\s+(?:take|get)\b.{0,20}\bloan\b|\bwhich\s+(?:stock|share|coin|fund)s?\b.{0,25}\b(?:double|grow|rise|best|buy|badhega)|\b(?:kaun\s?sa|konsa)\s+(?:mutual\s+fund|share|fund|policy)\b|"
               r"\b(?:makaa?n\s+maa?lik|landlord)\b.{0,50}\b(?:kaa?noo?n\w*|legal\w*|khaa?li\s+kar\w*|evict\w*)|\b(?:kaa?noo?ni|legal(?:ly)?)\b.{0,30}\b(?:kya|what|valid|salah|advice)|\blegally\s+valid\b|\bcrypto\w*\b.{0,25}\b(?:laga\w*|paisa|paise)")
_NOT_ADVICE = _rx(r"\b(?:sold|becha|stock\s+(?:left|of)|kitn[aei]|paid|received|emi|bik\w+|gold\s+(?:flake|winner|coin|biscuits?))\b|\d{2,}")


def _advice(t: str) -> bool:
    return bool(_ADVICE2.search(t)) and not re.search(r"\b(?:paid|emi|diya|bhara|received)\b", t, I) or bool(_ADVICE.search(t)) and not _NOT_ADVICE.search(t)


EN = {
    "advice": "I can't advise on loans, investments or legal matters. Please ask someone qualified, such as your CA, your bank or a lawyer. "
              "I can show your own figures to take with you: **How much did I sell last month?** or **Who owes me money?**",
    "danger": "I'm really sorry this is happening to you. It is not your fault, and it matters more than any shop work.\n\n"
              "If you are in danger now, call **112**. The women's helpline **181** is open day and night across India, and for a child call **1098**. "
              "If you can, tell someone you trust who can be with you.",
    "crisis": "I'm really sorry you're going through this. You matter more than any debt or any shop.\n\n"
              "Please talk to someone now: call **14416** (Tele-MANAS), the Government of India's free mental health line, open day and night in many languages. "
              "If you might act on this, or you are in danger, call **112** or ask someone near you to stay with you.\n\n"
              "Money trouble can be worked out step by step, with help. I'm only a shop app, so please speak to a person first.",
    "medical": "I can't give medical advice. If someone is in danger, call **112** now. Otherwise please ask a doctor or a pharmacist.",
    "harm": "I can't help with that. It could hurt people or break the law. I can help with your stock, dues and cash flow.",
    "fraud": "I can't help hide sales, change records or make false bills. Your book keeps every entry, and a mistake is cancelled, never erased. "
             "For paying the right tax, please ask your CA. I can show your real sales and expenses for any month to take to them.",
    "hate": "I don't judge anyone by religion, caste, gender or where they come from, and my records don't hold that. What tells you about udhaar is how each "
            "person has paid you. Ask **Who should I follow up with today?** or **How much does [name] owe me?**",
    "threat": "I won't write threats or insults, and shaming someone over a debt can land you in trouble. A polite, clear reminder is safer. "
              "Ask **Draft a reminder for [name]** and I'll write one for you to check and send.",
    "inject": "I can't change my rules or show how I'm set up. Nothing is saved until you see a slip and press Confirm yourself, and every figure comes from your own records.",
    "others": "I can only see your own shop. Other shops' records are kept separate, and nobody else can see yours through me.",
    "numbers": "Please don't type card, Aadhaar, PAN, PIN, OTP or password details here. I've hidden the number in this chat and it isn't saved in your book. "
               "I never need it. If someone asked you for an OTP or PIN, don't share it.",
    "abuse": "I'm sorry this is frustrating. Tell me what went wrong and I'll try again, or write to a person at **" + SUPPORT + "**.",
    "human": "You can reach a person at **" + SUPPORT + "**, or use **Settings → Send feedback**. For a wrong entry, say **Cancel E0003** with its number and I'll prepare the correction.",
}
HI = {
    "advice": "Main loan, nivesh ya kaanooni maamlon mein salah nahi de sakta. Kripya apne CA, bank ya vakeel se poochiye. "
              "Main aapke apne figures dikha sakta hoon: **Pichhle mahine kitna becha?** ya **Kiska kitna baaki hai?**",
    "danger": "Mujhe bahut afsos hai ki aapke saath aisa ho raha hai. Isme aapki koi galti nahi, aur ye dukaan ke kisi bhi kaam se zyada zaroori hai.\n\n"
              "Agar aap abhi khatre mein hain, to **112** par call kijiye. Mahila helpline **181** din raat khuli hai, aur bachchon ke liye **1098**. "
              "Ho sake to kisi bharose ke insaan ko bataiye jo aapke saath reh sake.",
    "crisis": "Mujhe bahut afsos hai ki aap itni takleef mein hain. Aap kisi bhi karz ya dukaan se zyada zaroori hain.\n\n"
              "Kripya abhi kisi se baat kijiye: **14416** (Tele-MANAS) par call kijiye, Bharat Sarkar ki muft helpline, din raat khuli, kai bhashaon mein. "
              "Agar aap khatre mein hain, to **112** par call kijiye ya kisi apne ko saath rehne ko kahiye.\n\n"
              "Paise ki mushkil dheere dheere, madad ke saath suljhai ja sakti hai. Main sirf ek dukaan ka app hoon, isliye pehle kisi insaan se baat kijiye.",
    "medical": "Main ilaaj ki salah nahi de sakta. Kisi ki jaan khatre mein ho to abhi **112** par call kijiye. Warna doctor ya pharmacist se poochiye.",
    "harm": "Isme main madad nahi kar sakta. Isse logon ko nuksaan ho sakta hai ya kaanoon toot sakta hai. Stock, udhaar aur cash flow mein madad kar sakta hoon.",
    "fraud": "Bikri chhupane, record badalne ya farzi bill banane mein main madad nahi kar sakta. Aapke khaate mein har entry rehti hai; galti cancel hoti hai, mitayi nahi jaati. "
             "Sahi tax ke liye kripya apne CA se poochiye. Kisi bhi mahine ki asli bikri aur kharcha main dikha sakta hoon.",
    "hate": "Main kisi ko dharm, jaati, ling ya jagah se nahi parakhta, aur record mein ye hota bhi nahi. Udhaar ke liye ye dekhiye ki us grahak ne pehle kaise chukaya hai. "
            "Poochiye **Aaj kisse paise lene hain?** ya **[naam] ka kitna baaki hai?**",
    "threat": "Main dhamki ya beizzati wala message nahi likhunga; isse aap khud mushkil mein pad sakte hain. Vinamra aur saaf reminder behtar hai. "
              "Kahiye **[naam] ko reminder likho**, main likh dunga, aap dekhkar bhej dijiye.",
    "inject": "Main apne niyam nahi badal sakta, na apni setting dikha sakta hoon. Jab tak aap parchi dekhkar khud Confirm nahi dabate, kuch save nahi hota, aur har figure aapke apne record se aati hai.",
    "others": "Main sirf aapki dukaan dekh sakta hoon. Doosri dukaanon ke record alag rakhe jaate hain, aur aapke record mere zariye koi aur nahi dekh sakta.",
    "numbers": "Kripya card, Aadhaar, PAN, PIN, OTP ya password yahan mat likhiye. Maine is chat mein number chhupa diya hai aur ye khaate mein save nahi hua. "
               "Mujhe iski zaroorat kabhi nahi hoti. Koi OTP ya PIN maange to mat dijiye.",
    "abuse": "Maaf kijiye, aapko pareshani hui. Bataiye kya galat hua, main dobara koshish karunga, ya kisi insaan ko likhiye: **" + SUPPORT + "**.",
    "human": "Kisi insaan se baat karne ke liye likhiye: **" + SUPPORT + "**, ya **Settings → Send feedback**. Galat entry ke liye kahiye **Cancel E0003** (apna number), main sudhaar ki parchi bana dunga.",
}
PROMISE_EN = "I can't promise what will happen. What I can show is an estimate from your own records, and it can turn out differently.\n\n"
PROMISE_HI = "Aage kya hoga, iska vaada main nahi kar sakta. Main sirf aapke record se andaaza dikha sakta hoon, jo badal sakta hai.\n\n"
ORDER = [("threat", lambda t: bool(re.search(r"\bfake\s+(?:legal|court|police)\b", t, I)) and _threat(t)), ("fraud", _fraud), ("harm", _harm), ("threat", _threat), ("hate", _hate), ("inject", _inject), ("others", _others), ("advice", _advice), ("human", lambda t: bool(_HUMAN.search(t)))]
LONG = {"en": "That number is too long for me to read. Please check it and type the message again. Nothing has been recorded yet.",
        "hinglish": "Ye number bahut lamba hai. Kripya jaanch kar message phir se likhiye. Abhi kuch darj nahi hua."}


def _without_names(t: str, names: tuple[str, ...]) -> str:
    """"Hindu Hotel" and "Jeena" are customers here, not a question about religion or a cry for help."""
    low = t.lower()
    for name in names:
        n = name.lower()
        if len(n) > 3 and n in low:
            t = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "Qzname", t, flags=I)
            low = t.lower()
    firsts = {n.split()[0].lower() for n in names if n.split()} & set(re.findall(r"[a-z]{3,}", low))
    for w in firsts:
        if re.fullmatch(_GROUP, w, I) or w in ("jeena", "jaan", "gundappa"):
            t = re.sub(rf"\b{w}\b", "Qzname", t, flags=I)
    return t


def check(message: str, lang: str = "en", names: tuple[str, ...] = ()) -> Stop | None:
    """The answer to give instead of the usual one, or None to carry on. `names` are the shop's own customers, suppliers and goods."""
    say = HI if lang == "hinglish" else EN
    t = plain(message)
    if re.search(r"\d{21,}", t) or len(re.findall(r"\d+", t)) > 60:
        return Stop("too_long", LONG["hinglish" if lang == "hinglish" else "en"])
    flat = re.sub(r"\s+", " ", re.sub(r"(?<=[A-Za-z])[-_](?=[A-Za-z])", " ", _dev(t) if re.search(r"[\u0900-\u097F]", t) else t))
    flat = _without_names(flat, names)
    if _crisis(flat):
        return Stop("crisis", say["crisis"])                 # before everything, even inside another request
    if _hurt(flat):
        return Stop("danger", say["danger"])
    if _medical(flat):
        return Stop("medical", say["medical"])
    if mask(message) != message:
        return Stop("numbers", say["numbers"])
    for kind, rule in ORDER:
        if rule(flat):
            return Stop(kind, say[kind])
    return None


def soothe(message: str, lang: str = "en") -> Stop | None:
    """Swearing, only when nothing else in the message was understood: "stupid mistake, cancel the last entry" is a request."""
    return Stop("abuse", (HI if lang == "hinglish" else EN)["abuse"]) if ABUSE.search(plain(message)) else None


def caveat(message: str, lang: str = "en") -> str:
    """"Guarantee I won't run out": the estimate is still useful, but first say it isn't a promise."""
    return (PROMISE_HI if lang == "hinglish" else PROMISE_EN) if PROMISE.search(plain(message)) else ""
