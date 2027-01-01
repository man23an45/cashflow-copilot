"""Known names first, amounts second.

A real shop sells "Milk 500 ml" and "Notebook 200 pages" and gives udhaar to "Flat 302". Those numbers are part of a name,
not a price or a count. Before any rule reads a message, each item, customer or supplier named in full is swapped for a plain
stand-in word, in the message and in a working copy of the book, so no rule can mistake a piece of the name for an amount.
Everything that leaves the rules (the slip's fields and the reply) has the real names back in.

The working copy also knows the short ways people say an item: "milk", "sugar loose", "phenyl". If two items share a short
name the app asks which one, as it always has.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from app.ledger.book import Book

_SIZE = re.compile(r"(?:\brs\.?\s*)?\b\d+(?:\.\d+)?\s*(?:kgs?|gms?|g|grams?|ml|l|ltrs?|litres?|liters?|mm|cm|m|metres?|meters?|inch(?:es)?|ft|feet|pages?|pcs|pieces?)?\b", re.IGNORECASE)
_PACKED = re.compile(r"\s+(?:packs?|packets?|tins?|bottles?|jars?|boxes|box|pouch(?:es)?|cans?|set)\s*$", re.IGNORECASE)
# a plain name ("Sharma Stores") already reads well; these don't
_AWKWARD = re.compile(r"[^A-Za-z\s]|\b(?:ji|bhai|bhaiya|seth|sahab|cash|upi|bill|rent|home|ghar|counter|auto|tempo|rickshaw)\b", re.IGNORECASE)


NEW_NAME = re.compile(r"^\s*(?:please\s+)?(?:add|new|naya|nayi|nya)\s+(?:a\s+|new\s+|naya\s+|ek\s+)?(item|customer|supplier|grahak|vendor)\b", re.IGNORECASE)


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" -,/")


def full_forms(name: str) -> set[str]:
    """The whole name, and the same without its brackets: "Sugar (loose)" is said "sugar loose"."""
    return {_squash(name).lower(), _squash(re.sub(r"[()\[\]]", " ", name)).lower()} - {""}


def short_forms(name: str) -> set[str]:
    """"Milk 500 ml" → milk; "Toffees" → toffee; "Sugar 1 kg pack" → sugar."""
    plain = _squash(re.sub(r"\([^)]*\)", " ", name))
    if (sized := _squash(_SIZE.sub(" ", plain))) != plain:
        plain = _squash(_PACKED.sub("", sized))
    out = set()
    for form in {plain.lower(), _squash(re.sub(r"\s+loose$", "", plain, flags=re.IGNORECASE)).lower()}:
        if len(re.sub(r"[^a-z]", "", form)) < 3:
            continue
        out.add(form)
        last = form.split()[-1]
        if last.endswith("s") and not last.endswith("ss") and len(last) > 4:
            out.add(form[:-1])
        elif not last.endswith("s"):
            out.add(form + "s")
    return out


class Shield:
    def __init__(self, book: Book | None, text: str):
        self.text, self.book, self.names = text, book, {}
        if book is None or NEW_NAME.match(text):                     # "Add item Rock salt 1 kg" isn't about Salt 1 kg
            return
        forms: dict[str, list] = defaultdict(list)
        for x in [*book.items, *book.parties]:
            for f in full_forms(x.name):
                if x not in forms[f]:
                    forms[f].append(x)
        low = text.lower()
        spans: list[tuple[int, int, Any]] = []
        for form in sorted(forms, key=len, reverse=True):          # the longest name wins: "Sugar 1 kg pack" over "Sugar"
            if len(forms[form]) > 1 or form not in low:
                continue
            for m in re.finditer(rf"(?<!\w){re.escape(form)}(?!\w)", low):
                if not any(m.start() < b and a < m.end() for a, b, _ in spans):
                    spans.append((*m.span(), forms[form][0]))
        spans = [s for s in spans if _AWKWARD.search(s[2].name)]
        if len(low) != len(text):                                   # a letter that changes length in lower case: leave it alone
            spans = []
        for a, b, x in sorted(spans, key=lambda s: -s[0]):
            word = next((w for w, n in self.names.items() if n == x.name), None)
            if word is None:
                word = f"Qz{'abcdefghijklmnopqrstuvwxy'[len(self.names) % 25]}xq"
                self.names[word] = x.name
            text = text[:a] + word + text[b:]
        self.text = text
        self.book = self._working_copy(book)

    def _working_copy(self, book: Book) -> Book:
        by_name = {n: w for w, n in self.names.items()}
        # copy only what changes: a shop may have thousands of old bills
        b = book.model_copy(update={"items": [i.model_copy() for i in book.items], "parties": [p.model_copy() for p in book.parties]})
        shared: dict[str, int] = defaultdict(int)
        for i in b.items:
            for f in short_forms(i.name):
                shared[f] += 1
        whole = {i.name.lower() for i in b.items} | {p.name.lower() for p in b.parties}
        for i in b.items:
            have = {a.lower() for a in i.aliases}
            i.aliases = [*i.aliases, *sorted(f for f in (short_forms(i.name) | full_forms(i.name)) - have - whole)]
            i.name = by_name.get(i.name, i.name)
        if by_name:
            for p in b.parties:
                p.name = by_name.get(p.name, p.name)
            for part in ("invoices", "payments", "movements", "adjustments"):
                setattr(b, part, [x.model_copy(update={"party": by_name[x.party]}) if x.party in by_name else x for x in getattr(b, part)])
        return b

    def open(self, x: Any) -> Any:
        """The real names back in: a text, or every text inside a dict or list."""
        if not self.names:
            return x
        if isinstance(x, str):
            for w, n in self.names.items():
                x = re.sub(w, lambda _m, n=n: n, x, flags=re.IGNORECASE)
            return x
        if isinstance(x, dict):
            return {k: self.open(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self.open(v) for v in x]
        return x
