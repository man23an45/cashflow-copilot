"""Cloth and other goods sold by length, the way a fabric shop says it.

"200 cm" is 2 metres and "4m" is 4 metres: that is arithmetic, so it is done here, before anything else reads the message.
A gaj, a yard or a thaan is not a metre, and a thaan is a different length in every shop, so those are asked about
(careful.doubt), never read as metres. Only used in a shop that counts something in metres.
Found by typing a fabric shop's month into the chat, 2 Jan 2027 (tests/test_fabric_shop.py)."""
from __future__ import annotations

import re
from decimal import Decimal as D

I = re.IGNORECASE
_NUM = r"(\d+(?:\.\d+)?|\.\d+)"
_METRE = r"(?:metres?|meters?|mtrs?|mitar|meetar|mtr\.)"
METRES = {"cm": D("0.01"), "gaj": D("0.9144"), "yard": D("0.9144"), "inch": D("0.0254"), "foot": D("0.3048")}
# a length or a bundle that isn't a metre
OTHER = r"gaj|gaz|guz|yards?|yds?|inch(?:es)?|feet|foot|ft|th?aan|than|takas?|bolts?|lumps?"
# the way fabric names are typed by ear; used only when the shop has that fabric and nothing by the other spelling
SPELT = {"jorjet": "georgette", "jorjat": "georgette", "jorjette": "georgette", "georget": "georgette", "jarjet": "georgette", "shifon": "chiffon", "shiffon": "chiffon",
         "sifon": "chiffon", "chifon": "chiffon", "siphon": "chiffon", "makhmal": "velvet", "welvet": "velvet", "velwet": "velvet", "satan": "satin", "saatin": "satin",
         "sateen": "satin", "organja": "organza", "orgenza": "organza", "lenin": "linen", "linin": "linen", "reyon": "rayon", "rayan": "rayon", "resham": "silk", "reshmi": "silk",
         "sooti": "cotton", "suti": "cotton", "kotton": "cotton", "katan": "cotton", "malmal": "mulmul", "mulmal": "mulmul", "malmul": "mulmul", "papline": "poplin", "poplene": "poplin",
         "kembric": "cambric", "cambrik": "cambric", "chanderee": "chanderi", "chandheri": "chanderi", "maheswari": "maheshwari", "tasar": "tussar", "tussore": "tussar",
         "banarsi": "banarasi", "benarasi": "banarasi", "brocket": "brocade", "broket": "brocade", "lykra": "lycra", "laikra": "lycra", "jeans": "denim", "dupian": "dupion", "flees": "fleece"}


def _plain(x: D) -> str:
    return str(int(x)) if x == x.to_integral() else format(x.normalize(), "f")


def by_length(book) -> list:
    from app.ledger import book as L
    return [i for i in book.items if L._one_unit(i.unit) == "metre"] if book is not None else []


def spelling(text: str, book) -> str:
    """"jorjet kitna hai" in a shop that has Georgette."""
    have = {w for i in book.items for w in re.findall(r"[a-z]+", f"{i.name} {' '.join(i.aliases)}".lower())}
    taken = have | {w for p in book.parties for w in re.findall(r"[a-z]+", p.name.lower())}

    def fix(m: re.Match) -> str:
        right = SPELT.get(m[0].lower())
        return right if right and right in have and m[0].lower() not in taken else m[0]
    return re.sub(r"[A-Za-z]{4,}", fix, text)


def measure(text: str, book) -> str:
    goods = by_length(book)
    if not goods:
        return text
    text = spelling(text, book)
    words = {w for i in goods for w in re.findall(r"[a-z]{4,}", f"{i.name} {' '.join(i.aliases)}".lower())} | {"cloth", "fabric", "kapda", "kapde"}
    codes = [a for i in goods for a in (i.sku, *i.aliases) if re.search(r"\d", a)]
    low = text.lower()
    if not words & set(re.findall(r"[a-z]+", low)) and not any(a.lower() in low for a in codes):
        return text                                        # "4m" beside sugar is none of our business
    text = re.sub(rf"\b{_METRE}(?=\W|$)", "metre", text, flags=I)
    text = re.sub(rf"(?<![\w.]){_NUM}\s*(?:cms?|centi\s?met(?:re|er)s?|sentimeter)\b", lambda m: f"{_plain(D(m[1]) * METRES['cm'])} metre", text, flags=I)
    text = re.sub(rf"(?<![\w.]){_NUM}\s*m\b(?!\s*[.']?\s*\d)", r"\1 metre", text, flags=I)
    # "half metre", "aadha metre", "half a metre", "2 and a half metre"
    text = re.sub(r"\b(?:a\s+)?(?:half|aadh[aei]|adh[aei])\s+(?:a\s+)?metre\b", "0.5 metre", text, flags=I)
    text = re.sub(r"\b(?:a\s+)?(?:quarter|paav|pav|pao)\s+(?:of\s+a\s+|a\s+)?metre\b", "0.25 metre", text, flags=I)
    text = re.sub(r"\b(?:pauna|paune|paun)\s+metre\b", "0.75 metre", text, flags=I)
    text = re.sub(r"\bsaw?v?aa?\s+metre\b", "1.25 metre", text, flags=I)
    return text


def not_metres(text: str, item) -> str | None:
    """The question to ask for "5 gaj" or "1 thaan" of something counted in metres."""
    from app.ledger import book as L
    if L._one_unit(item.unit) != "metre" or not (m := re.search(rf"(?<![\w.]){_NUM}\s*({OTHER})\b", text, I)):
        return None
    w = m[2].lower()
    if re.fullmatch(r"th?aan|than|takas?|bolts?|lumps?", w):
        return (f"{item.name} is counted in {item.unit}. How many {item.unit} is {m[1]} {m[2].lower()}? A full roll isn't the same length everywhere, "
                "so please tell me the metres. Nothing has been recorded yet.")
    size = METRES["gaj" if w.startswith("g") else "yard" if w.startswith("y") else "inch" if w.startswith("i") else "foot"]
    return (f"{item.name} is counted in {item.unit}. {m[1]} {m[2].lower()} is about {_plain((D(m[1]) * size).quantize(D('0.01')))} {item.unit}. "
            f"How many {item.unit} should I write? Nothing has been recorded yet.")
