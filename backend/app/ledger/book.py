"""Business records: stock, customers/suppliers, invoices, payments and an activity log.

All reads and maths are deterministic code (the chatbot only calls these). Writes
happen in two steps so nothing is saved without the user's say-so:

    prepare_*(book, ...) -> Pending     validates and builds a summary; changes nothing
    commit(book, pending) -> Book       re-validates, rejects duplicates, saves, logs

The book is plain JSON so it can live in the browser (prototype) or a database later.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, PrivateAttr, field_validator, model_validator

from app.clock import today as _today
from app.engine.summary import inr


# ---------------------------------------------------------------- model --
def _sane(v: Decimal) -> Decimal:
    """A number a shop could really have. 1E+999999 is short to send but takes minutes to write out."""
    if v and (abs(v.adjusted()) > 15 or v.as_tuple().exponent < -15):
        raise ValueError("That number is too large or too small.")
    return v


Num = Annotated[Decimal, AfterValidator(_sane)]


class Item(BaseModel):
    sku: str
    name: str
    unit: str                         # plural, e.g. "cartons"
    unit_note: str = ""               # e.g. "25 kg each"
    reorder_level: Num
    aliases: list[str] = Field(default_factory=list)
    added_by: str = ""                # entry that added this item from the chat ("" = set up with the book)
    # what the shop's own stock report says about it, when it says so (never worked out by the app)
    cost: Num | None = None           # what one costs the shop
    price: Num | None = None          # what one is sold for
    supplier: str = ""
    place: str = ""                   # rack or shelf


class Party(BaseModel):
    name: str
    kind: Literal["customer", "supplier"]
    phone: str = ""
    added_by: str = ""                # entry that added this party from the chat ("" = set up with the book)


class Movement(BaseModel):
    id: str
    date: date
    type: Literal["opening", "received", "sold", "adjustment"]
    sku: str
    qty: Num                      # always positive; type gives the direction
    party: str = ""
    note: str = ""


class Invoice(BaseModel):
    id: str
    kind: Literal["sale", "purchase"]
    party: str
    date: date
    due: date
    amount: Num
    note: str = ""


class Allocation(BaseModel):
    invoice: str
    amount: Num


class Payment(BaseModel):
    id: str
    date: date
    direction: Literal["in", "out"]   # in = from a customer, out = to a supplier
    party: str
    amount: Num
    allocations: list[Allocation] = Field(default_factory=list)
    note: str = ""


METHODS = ("cash", "upi", "card", "bank")


class CashSale(BaseModel):
    """Money taken at the counter (cash, UPI, card or bank), with or without item lines."""
    id: str
    date: date
    amount: Num
    method: Literal["cash", "upi", "card", "bank"] = "cash"
    sku: str = ""                     # set when the sale names an item (stock goes down)
    qty: Num | None = None
    customer: str = ""
    note: str = ""


class Expense(BaseModel):
    id: str
    date: date
    amount: Num
    category: str
    paid_from: Literal["cash", "upi", "card", "bank"] = "cash"
    note: str = ""


ADJUSTMENTS = ("sales_return", "purchase_return", "stock_loss", "own_use", "owner_in")


class Adjustment(BaseModel):
    """Goods or money that moved without a sale, purchase or expense:
    sales_return     a customer brought goods back (stock up unless damaged; dues down, or money given back)
    purchase_return  goods sent back to a supplier (stock down; what you owe down, or money received back)
    stock_loss       damaged, expired or lost goods (stock down, no money)
    own_use          goods or money the owner took for home (never an expense or a sale)
    owner_in         the owner's own money put into the shop (never a sale)"""
    id: str
    date: date
    kind: Literal["sales_return", "purchase_return", "stock_loss", "own_use", "owner_in"]
    sku: str = ""
    qty: Num | None = None
    restock: bool = True              # sales_return only: False when the goods came back damaged
    party: str = ""
    amount: Num | None = None         # None: no money changed
    method: Literal["", "cash", "upi", "card", "bank"] = ""      # "" with an amount: taken off the dues
    allocations: list[Allocation] = Field(default_factory=list)
    note: str = ""


class Reversal(BaseModel):
    """A correction: entry `id` cancels entry `reverses`. Nothing is edited or deleted;
    every figure is worked out without the cancelled entry (see effective())."""
    id: str
    reverses: str
    date: date
    reason: str = ""


class LogEntry(BaseModel):
    id: str
    at: str                           # ISO timestamp (UTC)
    action: str
    summary: str
    fingerprint: str
    pending_id: str


SOFTWARE = {"none": "no other app", "khatabook": "Khatabook", "vyapar": "Vyapar", "mybillbook": "myBillBook",
            "tally": "TallyPrime", "zoho": "Zoho Books", "other": "another app"}


class BookSetup(BaseModel):
    """Where the shop keeps its books, chosen at setup (owner can change it in Settings).
    mode "copilot": this book is the shop's main book; exports go to Tally/Zoho for the CA.
    mode "mirror": the other app stays the main book; this one only reads its exports, so it never
    records sales, udhaar or payments of its own (that would be a second book that drifts)."""
    software: Literal["none", "khatabook", "vyapar", "mybillbook", "tally", "zoho", "other"] = "none"
    mode: Literal["copilot", "mirror"] = "copilot"
    # the shop's own UPI ID, for a pay link in reminder drafts (the customer pays the shop directly)
    upi_id: str | None = Field(default=None, max_length=80)

    @field_validator("upi_id")
    @classmethod
    def _upi(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if not UPI_ID.fullmatch(v):
            raise ValueError("That UPI ID doesn't look right. It looks like name@bank, for example shopname@okaxis.")
        return v.lower()


MIRROR_ALLOWED = {"import_rows", "correction"}
MOVE_HEADLINE = "Moved balances from"


def mirror_refusal(book: "Book", action: str) -> str | None:
    """Why this entry can't be saved here, if the shop's other app is its main book."""
    if book.setup.mode != "mirror" or action in MIRROR_ALLOWED:
        return None
    app = SOFTWARE[book.setup.software] if book.setup.software not in ("none", "other") else "your other app"
    return (f"Your main book is in {app}, so I don't save entries here; that would make a second book that "
            f"can drift. Please record it in {app}, then share a fresh report here (Records → Parties → "
            f"Update balances from {app}). To keep your book here instead, change it in Settings → Where you keep your books.")


def balances_moved(book: "Book") -> LogEntry | None:
    """The one-time move of old balances, if it was done and not undone."""
    gone = {r.reverses for r in book.reversals}
    return next((e for e in book.log if e.action == "import_rows" and e.summary.startswith(MOVE_HEADLINE)
                 and e.id not in gone), None)


class Book(BaseModel):
    business: str = "My business"
    setup: BookSetup = Field(default_factory=BookSetup)
    items: list[Item] = Field(default_factory=list)
    parties: list[Party] = Field(default_factory=list)
    movements: list[Movement] = Field(default_factory=list)
    invoices: list[Invoice] = Field(default_factory=list)
    payments: list[Payment] = Field(default_factory=list)
    cash_sales: list[CashSale] = Field(default_factory=list)
    expenses: list[Expense] = Field(default_factory=list)
    adjustments: list[Adjustment] = Field(default_factory=list)
    reversals: list[Reversal] = Field(default_factory=list)
    log: list[LogEntry] = Field(default_factory=list)
    _ahead: Any = PrivateAttr(default=None)               # see _advances(): never saved, never sent
    _seen: Any = PrivateAttr(default=None)                # see _index(): never saved, never sent

    @model_validator(mode="after")
    def _no_blank_names(self) -> "Book":
        """A customer or an item with no name can't be asked about, and would break every lookup by name."""
        if any(not p.name.strip() for p in self.parties):
            self.parties = [p for p in self.parties if p.name.strip()]
        if any(not i.name.strip() for i in self.items):
            self.items = [i for i in self.items if i.name.strip()]
        return self


class Pending(BaseModel):
    """A validated entry waiting for the user's Confirm."""
    id: str
    action: Literal["receive_goods", "sell_goods", "payment_in", "payment_out", "cash_sale", "expense",
                    "add_party", "opening_due", "correction", "add_item", "import_rows",
                    "sales_return", "purchase_return", "stock_loss", "own_use", "owner_in"]
    summary: str                      # what the user sees before confirming
    lines: list[str]                  # the summary as bullet lines
    data: dict                        # exactly what will be saved
    fingerprint: str
    signature: str = ""


class LedgerError(ValueError):
    """A validation problem the user can fix (shown to them as is)."""


def _q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _num(x: Decimal) -> str:
    x = Decimal(x)
    return str(int(x)) if x == x.to_integral() else f"{x.normalize()}"


def _many(q: Decimal, unit: str) -> str:
    """'1 bag', '2 bags', '3 kg'."""
    one = None if UNIT_PLURALS.get(unit) == unit else next((k for k, v in UNIT_PLURALS.items() if v == unit and len(k) < len(v)), None)
    if one is None and re.fullmatch(r"(?:cup|tube|tub|sachet|bar|strip|can|crate|pair|plate|tablet|pad|book|pen)s", unit):
        one = unit[:-1]
    return f"{_num(q)} {one if one and q == 1 else unit}"


# ---------------------------------------------------------------- lookups --
def find_item(book: Book, text: str) -> Item:
    """Match an item by name, SKU or alias; raise a friendly error if none or several."""
    t = text.lower().strip()
    if not t:
        raise LedgerError("Which item? " + _item_list(book))
    exact = [i for i in book.items if t in (i.name.lower(), i.sku.lower())]
    if exact:
        return exact[0]
    hits = [i for i in book.items
            if t in i.name.lower() or i.name.lower() in t
            or any(a.lower() == t or re.search(rf"\b{re.escape(a.lower())}\b", t) for a in i.aliases)]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise LedgerError(f"Did you mean {', '.join(i.name for i in hits)}?")
    raise LedgerError(f"I couldn't find an item called “{text}”. " + _item_list(book))


def item_mentions(book: Book, text: str) -> list[tuple[int, int, list[Item]]]:
    """Each place an item is named: (start, end, the items it could mean).

    A full name wins over a nickname inside it ("Mustard oil" is not "oil"), and a nickname
    shared by several items is returned with all of them so the caller can ask which one."""
    t = text.lower()
    full: list[tuple[int, int, Item]] = []
    nick: list[tuple[int, int, Item]] = []
    for i in book.items:
        for m in re.finditer(rf"(?<!\w){re.escape(i.name.lower())}(?!\w)", t):
            full.append((*m.span(), i))
        for a in i.aliases:
            for m in re.finditer(rf"(?<!\w){re.escape(a.lower())}(?!\w)", t):
                nick.append((*m.span(), i))
    full = [f for f in full if not any(g is not f and g[0] <= f[0] and f[1] <= g[1] and g[1] - g[0] > f[1] - f[0]
                                       for g in full)]
    # "sugar loose" is one nickname, not also "sugar"
    nick = [n for n in nick if not any(m[0] <= n[0] and n[1] <= m[1] and m[1] - m[0] > n[1] - n[0] for m in nick)]
    out: dict[tuple[int, int], list[Item]] = {}
    for a, b, i in full:
        out.setdefault((a, b), []).append(i)
    for a, b, i in nick:
        if any(a < y and x < b for x, y, _ in full):
            continue
        group = out.setdefault((a, b), [])
        for k in [i, *(o for o in book.items if re.search(rf"\b{re.escape(t[a:b])}\b", o.name.lower()))]:
            if k not in group:
                group.append(k)
    return [(a, b, g) for (a, b), g in sorted(out.items(), key=lambda kv: kv[0])]


def items_in_text(book: Book, text: str) -> list[Item]:
    """Items named in the text, in the order they are mentioned."""
    found: list[Item] = []
    for _, _, group in item_mentions(book, text):
        for i in group:
            if i not in found:
                found.append(i)
    return found


def size_unsaid(name: str, note: str) -> bool:
    """"Milk 500 ml" already says 500 ml, so its size isn't said again beside the name."""
    return bool(note) and note.lower().replace(" ", "") not in name.lower().replace(" ", "")


def _some(names: list[str], most: int = 8) -> str:
    """A shop with 70 items: name a few and say how many more."""
    return ", ".join(names) if len(names) <= most + 2 else ", ".join(names[:most]) + f" and {len(names) - most} more"


def _item_list(book: Book) -> str:
    return "Items I know: " + _some([i.name for i in book.items]) + "."


def find_party(book: Book, text: str, kind: str | None = None) -> Party:
    t = text.lower().strip()
    pool = [p for p in book.parties if kind is None or p.kind == kind]
    exact = [p for p in pool if p.name.lower() == t]
    if exact:
        return exact[0]
    # A first name alone ("Sharma") is enough; a different full name ("Gupta Traders") is someone else.
    hits = [p for p in pool if t and (re.search(rf"\b{re.escape(t)}", p.name.lower())
                                      or re.search(rf"\b{re.escape(p.name.lower())}\b", t))]
    if not hits and len(t) > 5:                 # a small slip of the finger in a full name
        hits = [p for p in pool if " " in t and SequenceMatcher(None, t, p.name.lower()).ratio() >= 0.88]
    if len(hits) == 1:
        return hits[0]
    who = {"customer": "customer", "supplier": "supplier", None: "customer or supplier"}[kind]
    if len(hits) > 1:
        raise LedgerError(f"Which {who}: {', '.join(p.name for p in hits)}?")
    other = [p for p in book.parties if kind and p.kind != kind and t and t in p.name.lower()]
    if other:
        raise LedgerError(f"{other[0].name} is a {other[0].kind}, not a {who}.")
    names = _some([p.name for p in pool])
    near = next((p.name for p in pool if t and SequenceMatcher(None, t.split()[0], p.name.lower().split()[0]).ratio() >= 0.75
                 and t.split()[0] != p.name.lower().split()[0]), None)
    if near:
        raise LedgerError(f"I couldn't find a {who} called “{text}”. Did you mean {near}? "
                          f"If {text.strip()} is new, say “Add {kind or 'customer'} {text.strip()}” first.")
    hint = f" If {text.strip()} is new, say “Add {kind or 'customer'} {text.strip()}” first." if text.strip() else ""
    raise LedgerError(f"I couldn't find a {who} called “{text}”. I know: {names}.{hint}")


# Words that make "Gupta Traders" a different business from "Gupta Kirana".
_BUSINESS = (r"traders?|stores?|sweets?|kirana|electricals?|electronics|agenc(?:y|ies)|enterprises?|brothers|bros|marts?|"
             r"supermart|provisions?|general|trading|wholesalers?|foods?|medicals?|hardware|bakery|dairy|co|company|"
             r"sons|textiles?|garments?|agro|industries|bhandar|emporium|supermarket")

# "Gupta & Sons", "Patel and Co": one business, not Gupta or Patel. "Sharma and Gupta" stays two people.
_JOINED = r"\s*&\s*\w|\s+(?:and|aur|n)\s+(?:sons?|co|company|brothers|bros|daughters?)\b"


_COUNTED = re.compile(r"\d\s*(?:[a-z]+\s+)?(?:of\s+)?$")          # "2 kg ", "3 packs of ", "4 "


_EVERYDAY = set("old new big small good best fresh cold hot dry cash sale paid stock balance one two all my our home shop market today green red city royal super daily first last next total main".split())


def party_mentions(book: Book, text: str) -> list[tuple[int, int, list[Party]]]:
    """Each place a party is named: (start, end, who it could mean). Full names win over first names."""
    t = text.lower()
    full: list[tuple[int, int, Party]] = []
    for p in book.parties:
        for m in re.finditer(rf"(?<!\w){re.escape(p.name.lower())}(?!\w)", t):
            full.append((*m.span(), p))
    full = [f for f in full if not any(g is not f and g[0] <= f[0] and f[1] <= g[1] and g[1] - g[0] > f[1] - f[0]
                                       for g in full)]
    out: dict[tuple[int, int], list[Party]] = {}
    for a, b, p in full:
        out.setdefault((a, b), []).append(p)
    goods = {re.split(r"[^\w]+", i.name.lower().strip())[0] for i in book.items}
    for p in book.parties:
        words = p.name.lower().split()
        for m in re.finditer(rf"(?<!\w){re.escape(words[0])}(?!\w)", t):
            if any(m.start() < y and x < m.end() for x, y, _ in full):
                continue
            if words[0] in _EVERYDAY and len(words) > 1 and not re.match(rf"\W+{re.escape(words[1])}", t[m.end():]):
                continue                          # "against old dues" isn't Old Quarter No. 7
            if words[0] in goods and len(words) > 1 and (full or _COUNTED.search(t[:m.start()]) or not (
                    re.search(r"\b(?:to|from|for|does|is|of|with|and|owe|remind\w*|pay|paid|customer|supplier)\s+$", t[:m.start()])
                    or re.match(r"\s+(?:ko|ne|se|ka|ki|ke|pe|par|owes?|paid|has|ji|wal[aei])\b", t[m.end():]))):
                continue                          # "3 kg of Poha to Flat 105": the goods, not Poha Point
            if re.match(_JOINED, t[m.end():]) and not re.search(r"&|\band\b", p.name.lower()):
                continue                          # "Gupta & Sons" is not Gupta Kirana either
            nxt = re.match(rf"\s+({_BUSINESS})\b", t[m.end():])
            if nxt and nxt.group(1) not in words and SequenceMatcher(None, " ".join(words), words[0] + " " + nxt.group(1)).ratio() < 0.88:
                continue                          # "Gupta Traders" is not Gupta Kirana
            out.setdefault(m.span(), []).append(p)
    return [(a, b, g) for (a, b), g in sorted(out.items(), key=lambda kv: kv[0])]


def parties_in_text(book: Book, text: str) -> list[Party]:
    found: list[Party] = []
    for _, _, group in party_mentions(book, text):
        for p in group:
            if p not in found:
                found.append(p)
    return found


# ---------------------------------------------------------------- reads --
LESS = "LESS"      # an "adjustment" movement whose id starts like this lowers the stock (quantities are always positive)


def _sign_of(m: Movement) -> int:
    return -1 if m.type == "sold" or (m.type == "adjustment" and m.id.startswith(LESS)) else 1


def _index(book: Book) -> tuple[dict[str, Decimal], dict[str, "StockChange"]]:
    """Stock in hand and last change of every item, worked out in one pass and kept until an entry is added:
    a shop with hundreds of items asks for each of them on one screen."""
    key = (len(book.movements), len(book.adjustments), id(book.movements), id(book.adjustments))
    if book._seen is None or book._seen[0] != key:
        have: dict[str, Decimal] = {}
        for m in book.movements:
            have[m.sku] = have.get(m.sku, Decimal("0")) + _sign_of(m) * m.qty
        for a in book.adjustments:
            if a.sku and a.qty:
                have[a.sku] = have.get(a.sku, Decimal("0")) + ((a.qty if a.restock else 0) if a.kind == "sales_return" else -a.qty)
        last: dict[str, StockChange] = {}
        for c in stock_changes(book):
            if c.sku not in last or (c.date, c.id) > (last[c.sku].date, last[c.sku].id):
                last[c.sku] = c
        book._seen = (key, have, last)
    return book._seen[1], book._seen[2]


def stock_of(book: Book, sku: str, on: date | None = None) -> Decimal:
    """In hand now, or at the end of a past day."""
    if on is None:
        return _index(book)[0].get(sku, Decimal("0"))
    total = Decimal("0")
    for m in book.movements:
        if m.sku != sku or (on and m.date > on):
            continue
        total += _sign_of(m) * m.qty
    for a in book.adjustments:
        if a.sku == sku and a.qty and not (on and a.date > on):
            total += (a.qty if a.restock else 0) if a.kind == "sales_return" else -a.qty
    return total


class StockChange(BaseModel):
    id: str
    date: date
    type: str
    sku: str
    qty: Decimal
    party: str = ""


ADJ_WORD = {"sales_return": "returned by", "purchase_return": "returned to", "stock_loss": "damaged or lost",
            "own_use": "taken home"}


def stock_changes(book: Book) -> list[StockChange]:
    """Everything that moved stock after it was first counted, whichever kind of entry it came from."""
    return ([StockChange(**{**m.model_dump(exclude={"note"}),
                            "type": m.type if m.type != "adjustment" else ("taken off" if _sign_of(m) < 0 else "added") + " by a stock update"})
             for m in book.movements if m.type != "opening"]
            + [StockChange(id=a.id, date=a.date, type=ADJ_WORD[a.kind], sku=a.sku, qty=a.qty, party=a.party)
               for a in book.adjustments if a.sku and a.qty])


def last_movement(book: Book, sku: str) -> StockChange | None:
    return _index(book)[1].get(sku)


def stock_report(book: Book, item: Item) -> dict:
    qty = stock_of(book, item.sku)
    last = last_movement(book, item.sku)
    return {
        "item": item.name, "sku": item.sku, "quantity": _num(qty), "unit": item.unit,
        "unit_note": item.unit_note, "reorder_level": _num(item.reorder_level),
        "below_reorder_level": qty < item.reorder_level,
        "last_movement": None if last is None else {
            "date": last.date.isoformat(), "type": last.type, "quantity": _num(last.qty),
            "party": last.party},
    }


def low_stock(book: Book) -> list[dict]:
    out = []
    for i in book.items:
        qty = stock_of(book, i.sku)
        if qty < i.reorder_level:
            out.append({"item": i.name, "quantity": _num(qty), "unit": i.unit,
                        "reorder_level": _num(i.reorder_level),
                        "short_by": _num(i.reorder_level - qty),
                        "usual_supplier": usual_supplier(book, i.sku)})
    return sorted(out, key=lambda r: Decimal(r["quantity"]) / Decimal(r["reorder_level"]))


def usual_supplier(book: Book, sku: str) -> str:
    ms = [m for m in book.movements if m.sku == sku and m.type == "received" and m.party]
    return max(ms, key=lambda m: m.date).party if ms else next((i.supplier for i in book.items if i.sku == sku), "")


def _advances(book: Book) -> tuple[dict[tuple[str, str], Decimal], dict[str, Decimal]]:
    """Money taken (or given) before there was a bill for it. It settles that person's later bills by itself, oldest first:
    (what is still held for each party, how much of each bill it has covered). Worked out, never written down twice."""
    key = (len(book.payments), len(book.invoices), len(book.adjustments), id(book.payments), id(book.invoices))
    if book._ahead is None or book._ahead[0] != key:
        held: dict[tuple[str, str], Decimal] = {}
        for p in book.payments:
            extra = p.amount - sum((a.amount for a in p.allocations), Decimal("0"))
            if extra > 0:
                k = ("sale" if p.direction == "in" else "purchase", p.party)
                held[k] = held.get(k, Decimal("0")) + extra
        cover: dict[str, Decimal] = {}
        for inv in sorted(book.invoices, key=lambda i: (i.date, i.id)) if held else []:
            k = (inv.kind, inv.party)
            if held.get(k, 0) > 0:
                left = inv.amount - returned_on(book, inv.id) - _allocated(book, inv.id)
                take = min(held[k], max(left, Decimal("0")))
                if take > 0:
                    cover[inv.id], held[k] = take, held[k] - take
        book._ahead = (key, held, cover)
    return book._ahead[1], book._ahead[2]


def advance_held(book: Book, p: Party) -> Decimal:
    return _advances(book)[0].get(("sale" if p.kind == "customer" else "purchase", p.name), Decimal("0"))


def _allocated(book: Book, invoice_id: str) -> Decimal:
    return sum((a.amount for p in book.payments for a in p.allocations if a.invoice == invoice_id), Decimal("0"))


def paid_on(book: Book, invoice_id: str) -> Decimal:
    return _allocated(book, invoice_id) + _advances(book)[1].get(invoice_id, Decimal("0"))


def returned_on(book: Book, invoice_id: str) -> Decimal:
    """How much of this bill was settled by goods coming back, not by money."""
    return sum((a.amount for r in book.adjustments for a in r.allocations if a.invoice == invoice_id), Decimal("0"))


def outstanding(book: Book, inv: Invoice) -> Decimal:
    return _q(inv.amount - paid_on(book, inv.id) - returned_on(book, inv.id))


def open_invoices(book: Book, kind: str = "sale", party: str | None = None,
                  as_of: date | None = None) -> list[dict]:
    as_of = as_of or _today()
    rows = []
    for inv in sorted(book.invoices, key=lambda i: (i.due, i.id)):
        if inv.kind != kind or (party and inv.party != party):
            continue
        left = outstanding(book, inv)
        if left <= 0:
            continue
        rows.append({"invoice": inv.id, "party": inv.party, "date": inv.date.isoformat(),
                     "due": inv.due.isoformat(), "amount": _money(inv.amount),
                     "paid": _money(paid_on(book, inv.id)), "outstanding": _money(left),
                     **({"returned": _money(back)} if (back := returned_on(book, inv.id)) else {}),
                     "days_overdue": max((as_of - inv.due).days, 0)})
    return rows


def party_balance(book: Book, party: Party, as_of: date | None = None) -> dict:
    kind = "sale" if party.kind == "customer" else "purchase"
    rows = open_invoices(book, kind, party.name, as_of)
    total = sum((Decimal(r["outstanding"]["value"]) for r in rows), Decimal("0"))
    return {"party": party.name, "kind": party.kind,
            "owes_you" if party.kind == "customer" else "you_owe": _money(total),
            **({"advance": _money(a)} if (a := advance_held(book, party)) > 0 else {}),
            "open_invoices": rows}


def balances_summary(book: Book, as_of: date | None = None) -> dict:
    rec = open_invoices(book, "sale", as_of=as_of)
    pay = open_invoices(book, "purchase", as_of=as_of)
    by_party: dict[str, Decimal] = {}
    for r in rec:
        by_party[r["party"]] = by_party.get(r["party"], Decimal("0")) + Decimal(r["outstanding"]["value"])
    return {
        "customers_owe_you": _money(sum((Decimal(r["outstanding"]["value"]) for r in rec), Decimal("0"))),
        "you_owe_suppliers": _money(sum((Decimal(r["outstanding"]["value"]) for r in pay), Decimal("0"))),
        "by_customer": [{"party": k, "owes_you": _money(v)}
                        for k, v in sorted(by_party.items(), key=lambda kv: -kv[1])],
        "unpaid_sales_invoices": rec,
        "unpaid_purchase_bills": pay,
    }


def follow_ups(book: Book, as_of: date | None = None) -> list[dict]:
    """Collections help: who to chase today, most overdue and largest first."""
    as_of = as_of or _today()
    rows = [r for r in open_invoices(book, "sale", as_of=as_of) if r["days_overdue"] > 0
            or date.fromisoformat(r["due"]) <= as_of + timedelta(days=2)]
    return sorted(rows, key=lambda r: (-r["days_overdue"], -Decimal(r["outstanding"]["value"])))


UPI_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{1,63}@[a-zA-Z][a-zA-Z0-9]{1,31}")


def pay_link(book: Book, amount: Decimal, note: str) -> str | None:
    """A link to the app's pay page for the shop's own UPI ID; it opens the customer's UPI app.
    No money passes through Cashflow Copilot, and the page keeps nothing."""
    upi = book.setup.upi_id if book.setup else None
    if not upi:
        return None
    from urllib.parse import urlencode

    from app import config
    q = urlencode({"pa": upi, "pn": book.business[:60], "am": f"{_q(amount):.2f}", "tn": note[:60]})
    return f"{config.pay_base()}/pay?{q}"


def reminder_draft(book: Book, party: Party, as_of: date | None = None) -> dict:
    """A polite reminder the owner can copy. Never sent automatically."""
    bal = party_balance(book, party, as_of)
    rows = bal["open_invoices"]
    if party.kind != "customer" or not rows:
        raise LedgerError(f"{party.name} has no unpaid invoices, so there's nothing to remind them about.")
    lines = [f"- {r['invoice']} dated {date.fromisoformat(r['date']):%d %b %Y}: "
             f"{r['outstanding']['display']} (due {date.fromisoformat(r['due']):%d %b})" for r in rows]
    text = (f"Namaste {party.name} ji,\n\nA gentle reminder that the following "
            f"{'payment is' if len(rows) == 1 else 'payments are'} pending with us:\n"
            + "\n".join(lines) +
            f"\n\nTotal due: {bal['owes_you']['display']}. Kindly arrange the payment at your earliest "
            f"convenience. Please ignore this if already paid.\n\nThank you,\n{book.business}")
    link = pay_link(book, Decimal(bal["owes_you"]["value"]), ", ".join(r["invoice"] for r in rows))
    if link:
        text = text.replace(f"\n\nThank you,\n{book.business}",
                            f"\n\nTo pay by UPI: {link}\n\nThank you,\n{book.business}")
    return {"party": party.name, "phone": party.phone, "total_due": bal["owes_you"], "draft": text, "pay_link": link,
            "note": "Draft only: copy and send it yourself. Cashflow Copilot never sends messages."}


def _money(x: Decimal) -> dict:
    x = _q(Decimal(x))
    return {"value": f"{x:.2f}", "display": inr(x)}


# ---------------------------------------------------------------- writes --
def _secret() -> bytes:
    # With server storage on, the public development secret is refused, so a
    # forged slip can't be signed (Stage A risk 1, master prompt 2 rule 13).
    from app import config
    if not config.ledger_secret_ok():
        raise LedgerError("Saving is switched off until the app's LEDGER_SECRET is set. "
                          "Nothing was saved.")
    return os.environ.get("LEDGER_SECRET", config.DEV_LEDGER_SECRET).encode()


def _sign(p: Pending) -> str:
    body = json.dumps({"id": p.id, "action": p.action, "data": p.data, "fp": p.fingerprint, "summary": p.summary},
                      sort_keys=True, default=str)
    return hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()


def is_ours(p: Pending) -> bool:
    """Made by this app and unchanged since."""
    return hmac.compare_digest(p.signature.encode(), _sign(p).encode())


def _pending(action: str, lines: list[str], data: dict, headline: str | None = None) -> Pending:
    fp_src = json.dumps({"action": action, **{k: v for k, v in data.items() if k not in ("note",)}},
                        sort_keys=True, default=str)
    fp = hashlib.sha256(fp_src.encode()).hexdigest()[:16]
    pid = hashlib.sha256(f"{fp}{datetime.now(timezone.utc).isoformat()}".encode()).hexdigest()[:12]
    summary = "; ".join(([headline] if headline else []) + lines)
    p = Pending(id=pid, action=action, summary=summary, lines=lines, data=data, fingerprint=fp)
    p.signature = _sign(p)
    return p


_SAME_UNIT = {"packet": "pack", "pkt": "pack", "ctn": "carton", "btl": "bottle", "ltr": "litre", "liter": "litre", "kilo": "kg",
              "kilogram": "kg", "pc": "piece", "no": "piece", "darjan": "dozen", "meter": "metre", "mtr": "metre", "m": "metre", "gram": "g", "gm": "g", "boxe": "box", "pouche": "pouch"}
_HOLDS_MANY = {"tray", "dozen", "carton", "case", "crate", "kg", "litre", "metre"}


def _one_unit(u: str) -> str:
    """'Packets' and 'pkts' are both a pack."""
    w = u.lower().strip(" .")
    w = w[:-1] if w.endswith("s") and len(w) > 1 else w
    return _SAME_UNIT.get(w, w)


def _qty(value, item: Item, unit_word: str | None) -> Decimal:
    try:
        q = Decimal(str(value))
    except Exception:
        raise LedgerError("Please give the quantity as a number.") from None
    if q <= 0:
        raise LedgerError("The quantity must be more than zero.")
    if q > 100000:
        raise LedgerError("That quantity looks too large. Please check it.")
    if q != q.quantize(Decimal("0.001")):
        raise LedgerError("Please give the quantity with at most 3 decimals.")
    q = Decimal(_num(q))                      # 20.0 -> 20
    if unit_word:
        u, own = _one_unit(unit_word), _one_unit(item.unit)
        if (u, own) in (("g", "kg"), ("ml", "litre")):      # 500 g of loose sugar is 0.5 kg
            q = q / 1000
            if q != q.quantize(Decimal("0.001")):
                raise LedgerError("Please give the quantity with at most 3 decimals.")
            return Decimal(_num(q))
        if u == "pack" and own in ("bag", "tin", "sack", "piece", "drum"):      # a packet of sugar is not a 50 kg bag of it
            note = f" ({item.unit_note})" if size_unsaid(item.name, item.unit_note) else ""
            raise LedgerError(f"{item.name} is counted in {item.unit}{note}. How many {item.unit}?")
        single = own not in _HOLDS_MANY                      # "6 pieces" of eggs counted in trays is not 6 trays
        if u != own and not (u == "unit" or (single and u in ("piece", "pack"))):
            note = f" ({item.unit_note})" if size_unsaid(item.name, item.unit_note) else ""
            raise LedgerError(f"{item.name} is counted in {item.unit}{note}. How many {item.unit}?")
    return q


def _amount(value) -> Decimal:
    try:
        a = _q(Decimal(str(value).replace(",", "").replace("₹", "")))
    except Exception:
        raise LedgerError("Please give the amount as a number in rupees.") from None
    if a <= 0:
        raise LedgerError("The amount must be more than zero.")
    if a > Decimal("100000000"):
        raise LedgerError("That amount looks too large. Please check it.")
    return a


def _on(d: str | date | None) -> date:
    if d is None or d == "":
        return _today()
    day = d if isinstance(d, date) else date.fromisoformat(str(d))
    if day > _today() + timedelta(days=1):
        raise LedgerError("That date is in the future. Entries record what has already happened.")
    return day


def _low_note(it: Item, now: Decimal) -> str:
    level = _num(it.reorder_level)
    return (f"⚠ {it.name} is already below its reorder level of {level}" if now < it.reorder_level
            else f"⚠ This takes {it.name} below its reorder level of {level}")


def _bill(q: Decimal, rate, total, data: dict, unit: str) -> str | None:
    """The bill line for goods with a price: a rate for each, or one total for the lot."""
    if rate not in (None, ""):
        r = _amount(rate)
        data["rate"] = str(r)
        return f"{_num(q)} × {inr(r)} = {inr(_q(q * r))}"
    if total not in (None, ""):
        a = _amount(total)
        if _q(a / q) * q == a:                    # the total is a round rate: keep the rate too
            data["rate"] = str(_q(a / q))
            return f"{_num(q)} × {inr(a / q)} = {inr(a)}"
        data["total"] = str(a)
        return f"{inr(a)} for {_num(q)} {unit}"
    return None


def prepare_receive(book: Book, item: str, qty, supplier: str = "", unit: str | None = None,
                    rate=None, on: str | date | None = None, total=None) -> Pending:
    if not item.strip() and supplier:
        sup = find_party(book, supplier, "supplier")
        supplied = sorted({m.sku for m in book.movements if m.type == "received" and m.party == sup.name})
        if len(supplied) == 1:
            it = next(i for i in book.items if i.sku == supplied[0])
        else:
            raise LedgerError(f"Which item did {sup.name} deliver? " + _item_list(book))
    else:
        it = find_item(book, item)
    sup = find_party(book, supplier, "supplier") if supplier else None
    q = _qty(qty, it, unit)
    day = _on(on)
    now = stock_of(book, it.sku)
    lines = [f"Goods received: {_many(q, it.unit)} of {it.name}"
             + (f" ({it.unit_note})" if size_unsaid(it.name, it.unit_note) else ""),
             f"From: {sup.name}" if sup else "From: (no supplier given)",
             f"Date: {day:%d %b %Y}",
             f"Stock after saving: {_num(now)} → {_num(now + q)} {it.unit}"]
    data = {"sku": it.sku, "qty": str(q), "party": sup.name if sup else "", "date": day.isoformat()}
    if (bill := _bill(q, rate, total, data, it.unit)):
        if not sup:
            raise LedgerError("Which supplier was this from? I need the name to keep the bill, for example "
                              "“Bought 20 bags of sugar from Shree Sugar Co at ₹1,800 each”.")
        lines.append(f"Purchase bill: {bill} (due in 15 days)")
    return _pending("receive_goods", lines, data)


def prepare_sale(book: Book, item: str, qty, customer: str = "", unit: str | None = None,
                 rate=None, on: str | date | None = None, total=None) -> Pending:
    it = find_item(book, item)
    cust = find_party(book, customer, "customer") if customer else None
    q = _qty(qty, it, unit)
    day = _on(on)
    now = stock_of(book, it.sku)
    if q > now:
        raise LedgerError(f"Only {_num(now)} {it.unit} of {it.name} in stock, so I can't record "
                          f"a sale of {_num(q)}. Record the goods received first if stock arrived.")
    lines = [f"Goods sold: {_many(q, it.unit)} of {it.name}",
             f"To: {cust.name}" if cust else "To: walk-in / cash customer",
             f"Date: {day:%d %b %Y}",
             f"Stock after saving: {_num(now)} → {_num(now - q)} {it.unit}"]
    if now - q < it.reorder_level:
        lines.append(_low_note(it, now))
    data = {"sku": it.sku, "qty": str(q), "party": cust.name if cust else "", "date": day.isoformat()}
    if (bill := _bill(q, rate, total, data, it.unit)):
        if not cust:
            raise LedgerError("To raise an invoice, tell me which customer bought it.")
        lines.append(f"Sales invoice: {bill} (due in 15 days)")
    return _pending("sell_goods", lines, data)


def _allocate(book: Book, party: Party, amount: Decimal, invoice: str | None) -> list[dict]:
    kind = "sale" if party.kind == "customer" else "purchase"
    open_ = [i for i in sorted(book.invoices, key=lambda i: (i.due, i.id))
             if i.kind == kind and i.party == party.name and outstanding(book, i) > 0]
    if invoice:
        match = [i for i in book.invoices if i.id.lower() == invoice.lower()]
        if not match:
            raise LedgerError(f"I couldn't find invoice {invoice}.")
        inv = match[0]
        if inv.party != party.name:
            raise LedgerError(f"Invoice {inv.id} belongs to {inv.party}, not {party.name}.")
        left = outstanding(book, inv)
        if left <= 0:
            raise LedgerError(f"Invoice {inv.id} is already fully paid.")
        if amount > left:
            raise LedgerError(f"Invoice {inv.id} has only {inr(left)} outstanding, less than {inr(amount)}.")
        return [{"invoice": inv.id, "amount": str(amount)}]
    total_open = sum((outstanding(book, i) for i in open_), Decimal("0"))
    if not open_:
        who = "owes you nothing" if party.kind == "customer" else "has no unpaid bills"
        raise LedgerError(f"{party.name} {who} right now, so there's no invoice to apply this to.")
    if amount > total_open:
        raise LedgerError(f"That's more than the {inr(total_open)} outstanding for {party.name}. "
                          f"Please check the amount.")
    allocs, left = [], amount
    for inv in open_:                      # oldest due first
        take = min(left, outstanding(book, inv))
        if take > 0:
            allocs.append({"invoice": inv.id, "amount": str(_q(take))})
            left -= take
        if left <= 0:
            break
    return allocs


def prepare_payment(book: Book, party: str, amount, direction: str, invoice: str | None = None,
                    on: str | date | None = None, method: str | None = None, advance: bool = False) -> Pending:
    """`advance`: the owner said so. Anything above what is due is then kept for the next bill."""
    kind = "customer" if direction == "in" else "supplier"
    p = find_party(book, party, kind)
    a = _amount(amount)
    day = _on(on)
    due = _owed(book, p)
    allocs = ([] if due <= 0 else _allocate(book, p, min(a, due), None)) if advance and not invoice else _allocate(book, p, a, invoice)
    before = sum((outstanding(book, i) for i in book.invoices
                  if i.party == p.name and i.kind == ("sale" if kind == "customer" else "purchase")),
                 Decimal("0"))
    verb = "Payment received from" if direction == "in" else "Payment made to"
    lines = [f"{verb} {p.name}: {inr(a)}", f"Date: {day:%d %b %Y}",
             *(["Applied to: " + ", ".join(f"{x['invoice']} ({inr(Decimal(x['amount']))})" for x in allocs)] if allocs else []),
             *([f"{'They owe you' if kind == 'customer' else 'You owe them'} after saving: "
                f"{inr(before)} → {inr(before - sum(Decimal(x['amount']) for x in allocs))}"] if allocs else [])]
    if (extra := a - sum((Decimal(x["amount"]) for x in allocs), Decimal("0"))) > 0:
        lines.append(f"Advance: {inr(extra)}, taken off {'their next udhaar sale' if kind == 'customer' else 'their next bill'} by itself")
    data = {"party": p.name, "amount": str(a), "allocations": allocs, "date": day.isoformat()}
    if method:                                    # only when the owner said how it was paid
        m = _method(method)
        lines.insert(2, f"Paid by: {METHOD_WORD[m]}")
        data["method"] = m
    return _pending("payment_in" if direction == "in" else "payment_out", lines, data)


# ---------------------------------------------------- counter sales and expenses --
# Shop expense categories (Stage A list), with English and Hinglish words that point to them.
EXPENSE_CATEGORIES: list[tuple[str, str]] = [
    (r"\brent\b|kiraya|kiraaya|\blease\b", "Rent"),
    (r"salar|wage|tankhwah|tankha|pagar|\bstaff pay|helper", "Salaries & wages"),
    (r"electric|bijli|light bill|\bwater bill|pani ka bill|\butilit", "Electricity & utilities"),
    (r"transport|delivery|freight|bhada|bhaada|tempo|\bauto\b|rickshaw|petrol|diesel|fuel|courier|porter|hamali|loading",
     "Transport & delivery"),
    (r"packing|packaging|polythene|carry ?bags?|\bthaili|stationery|register|bill book|\bjhadu\b|\bpocha\b|\bbroom", "Shop supplies & packing"),
    (r"repair|maintenance|mistri|plumber|electrician|\bfix|\bcleaning\b|\bsafai\b", "Repairs & maintenance"),
    (r"\btea\b|\bchai\b|snacks?|\bfood\b|lunch|nashta|khana", "Tea, food & staff"),
    (r"marketing|advert\w*|\bads?\b|pamphlets?|banners?|promotion|visiting cards?|hoarding", "Marketing & ads"),
    (r"\bphone\b|mobile (bill|recharge)|recharge|internet|broadband|wifi|data pack", "Phone & internet"),
    (r"bank charges?|\bcharges\b|\bfees?\b|commission", "Bank charges & fees"),
    (r"\bgst\b|\btax\b|licen[cs]e|municipal|trade licen", "Taxes, licences & fees"),
]
OTHER_EXPENSE = "Other"


def expense_category(text: str) -> str:
    t = text.lower()
    for rx, name in EXPENSE_CATEGORIES:
        if re.search(rx, t):
            return name
    return OTHER_EXPENSE


def payment_method(text: str, default: str = "cash") -> str:
    t = text.lower()
    if re.search(r"\bupi\b|gpay|g pay|google pay|phonepe|phone pe|paytm|bhim|\bqr\b|scan", t):
        return "upi"
    if re.search(r"\bcard\b|debit card|credit card|swipe", t):
        return "card"
    if re.search(r"\bbank\b|neft|rtgs|imps|cheque|check\b|transfer", t):
        return "bank"
    if re.search(r"\bcash\b|nakad|naqad|galla|counter", t):
        return "cash"
    return default


METHOD_WORD = {"cash": "cash", "upi": "UPI", "card": "card", "bank": "bank transfer"}


def _method(m: str | None) -> str:
    m = (m or "cash").lower()
    if m not in METHODS:
        raise LedgerError("Was it cash, UPI, card or a bank transfer?")
    return m


def prepare_cash_sale(book: Book, amount=None, item: str = "", qty=None, unit: str | None = None,
                      rate=None, method: str | None = "cash", customer: str = "",
                      on: str | date | None = None) -> Pending:
    """A sale paid on the spot. With an item, stock goes down; without one, it's the counter total."""
    m = _method(method)
    day = _on(on)
    cust = find_party(book, customer, "customer") if customer else None
    lines: list[str] = []
    data: dict = {"method": m, "date": day.isoformat(), "customer": cust.name if cust else ""}
    if item.strip():
        it = find_item(book, item)
        if qty in (None, ""):
            raise LedgerError(f"How many {it.unit} of {it.name}?")
        q = _qty(qty, it, unit)
        now = stock_of(book, it.sku)
        if q > now:
            raise LedgerError(f"Only {_num(now)} {it.unit} of {it.name} in stock, so I can't record "
                              f"a sale of {_num(q)}. Record the goods received first if stock arrived.")
        if amount in (None, "") and rate in (None, ""):
            raise LedgerError(f"How much did you get for the {_many(q, it.unit)} of {it.name}? "
                              f"Give the total or the rate, e.g. “at ₹2,100 each”.")
        total = _amount(amount) if amount not in (None, "") else _q(q * _amount(rate))
        lines.append(f"Goods sold: {_many(q, it.unit)} of {it.name}")
        data.update({"sku": it.sku, "qty": str(q)})
        lines.append(f"Money received: {inr(total)} by {METHOD_WORD[m]}"
                     + (f" ({_num(q)} × {inr(_amount(rate))})" if amount in (None, "") else ""))
        lines.append(f"Stock after saving: {_num(now)} → {_num(now - q)} {it.unit}")
        if now - q < it.reorder_level:
            lines.append(_low_note(it, now))
    else:
        if amount in (None, ""):
            raise LedgerError("How much was the sale? Please give the amount in rupees.")
        total = _amount(amount)
        lines.append(f"Amount: {inr(total)} by {METHOD_WORD[m]}")
        lines.append("Counter total with no items, so stock doesn't change.")
    lines.insert(1 if item.strip() else 1, f"Customer: {cust.name}" if cust else "Customer: walk-in")
    lines.insert(2, f"Date: {day:%d %b %Y}")
    data["amount"] = str(total)
    what = (f"Sold {_many(Decimal(data['qty']), it.unit)} of {it.name} for {inr(total)}" if item.strip()
            else f"Counter sales {inr(total)}")
    return _pending("cash_sale", lines, data, headline=f"{what} by {METHOD_WORD[m]}")


def prepare_expense(book: Book, amount, category: str = "", paid_from: str | None = "cash",
                    note: str = "", on: str | date | None = None) -> Pending:
    a = _amount(amount)
    m = _method(paid_from)
    day = _on(on)
    names = [n for _, n in EXPENSE_CATEGORIES] + [OTHER_EXPENSE]
    cat = next((n for n in names if n.lower() == (category or "").strip().lower()), None) \
        or expense_category(category or note)
    lines = [f"Amount: {inr(a)}", f"Category: {cat}", f"Paid by: {METHOD_WORD[m]}", f"Date: {day:%d %b %Y}"]
    if note.strip():
        lines.append(f"Note: {note.strip()[:80]}")
    data = {"amount": str(a), "category": cat, "paid_from": m, "date": day.isoformat(),
            "note": note.strip()[:80]}
    return _pending("expense", lines, data, headline=f"Expense {inr(a)} for {cat} ({METHOD_WORD[m]})")


_SAID_DAYS = {*range(2, 11), 12, 14, 15, 20, 21, 25, 28, 30, 45, 60, 90, 100, 120, 180, 365}      # the day counts people actually say


def _period(period: str | None, start: date | None = None, end: date | None = None,
            today: date | None = None) -> tuple[date, date, str]:
    today = today or _today()
    p = (period or "").lower().replace(" ", "_")
    if p in ("this_year", "last_year"):
        y = today.year - (p == "last_year")
        return date(y, 1, 1), min(date(y, 12, 31), today), "this year" if p == "this_year" else str(y)
    if start and end:
        if start > today:
            raise LedgerError("That's still to come, so nothing is recorded for it yet.")
        end = min(end, today)
        after = end + timedelta(days=1)
        if start == end:
            label = {0: "today", 1: "yesterday"}.get((today - start).days, f"{start.day} {start:%b %Y}")
        elif start.day == 1 and (start.year, start.month) == (end.year, end.month) and (after.day == 1 or end == today):
            label = f"{start:%B %Y}"
        elif (start.month, start.day) == (1, 1) and start.year == end.year and (after.year > start.year or end == today):
            label = str(start.year)
        elif end == today and (end - start).days + 1 not in _SAID_DAYS:
            label = f"since {start.day} {start:%b %Y}"
        elif end == today:
            label = f"the last {(end - start).days + 1} days"
        else:
            label = f"{start:%d %b} to {end:%d %b %Y}"
        return start, end, label
    if p in ("", "today"):
        return today, today, "today"
    if p == "yesterday":
        y = today - timedelta(days=1)
        return y, y, "yesterday"
    if p == "this_week":
        s = today - timedelta(days=today.weekday())
        return s, today, "this week"
    if p == "last_week":
        s = today - timedelta(days=today.weekday() + 7)
        return s, s + timedelta(days=6), "last week"
    if p == "this_month":
        return today.replace(day=1), today, "this month"
    if p == "last_month":
        e = today.replace(day=1) - timedelta(days=1)
        return e.replace(day=1), e, e.strftime("%B %Y")
    raise LedgerError("Which period: today, yesterday, this week, last week, this month or last month?")


def sales_and_expenses(book: Book, period: str | None = "today", start: date | None = None,
                       end: date | None = None, today: date | None = None) -> dict:
    """Sales (paid at the counter + on credit) and recorded expenses for a period."""
    s, e, label = _period(period, start, end, today)
    inside = lambda d: s <= d <= e  # noqa: E731
    counter = [c for c in book.cash_sales if inside(c.date)]
    # money owed from before (OB… invoices: old dues, imports) is a balance, not a sale
    credit = [i for i in book.invoices if i.kind == "sale" and inside(i.date) and not i.id.startswith("OB")]
    exps = [x for x in book.expenses if inside(x.date)]
    by_method: dict[str, Decimal] = {}
    for c in counter:
        by_method[c.method] = by_method.get(c.method, Decimal("0")) + c.amount
    by_cat: dict[str, Decimal] = {}
    for x in exps:
        by_cat[x.category] = by_cat.get(x.category, Decimal("0")) + x.amount
    paid = sum((c.amount for c in counter), Decimal("0"))
    on_credit = sum((i.amount for i in credit), Decimal("0"))
    spent = sum((x.amount for x in exps), Decimal("0"))
    adj = [a for a in book.adjustments if inside(a.date)]
    back = [a for a in adj if a.kind == "sales_return" and a.amount]
    returned = sum((a.amount for a in back), Decimal("0"))
    home = [a for a in adj if a.kind == "own_use" and a.amount]
    return {
        "period": label, "from": s.isoformat(), "to": e.isoformat(),
        "sales_paid_now": _money(paid), "sales_on_credit": _money(on_credit),
        "sales_total": _money(paid + on_credit),
        "paid_by_method": {k: _money(v) for k, v in sorted(by_method.items())},
        # sales stay as recorded; what came back is shown beside them, never hidden inside
        "returned_total": _money(returned), "sales_after_returns": _money(paid + on_credit - returned),
        "taken_home": _money(sum((a.amount for a in home), Decimal("0"))),
        "expenses_total": _money(spent),
        "expenses_by_category": [{"category": k, "amount": _money(v)}
                                 for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1])],
        "counts": {"counter_sales": len(counter), "credit_invoices": len(credit), "expenses": len(exps),
                   "returns": len(back), "taken_home": len(home)},
        "note": "From entries saved in this book only; bank-statement spending is separate.",
    }


def top_sellers(book: Book, start: date, end: date) -> list[tuple[Item, Decimal]]:
    """Items by quantity sold in these days, most first. What customers brought back wasn't sold."""
    sold: dict[str, Decimal] = {}
    for m in book.movements:
        if m.type == "sold" and start <= m.date <= end:
            sold[m.sku] = sold.get(m.sku, Decimal("0")) + m.qty
    for a in book.adjustments:
        if a.kind == "sales_return" and a.sku in sold and start <= a.date <= end:
            sold[a.sku] -= a.qty
    by = {i.sku: i for i in book.items}
    return [(by[k], v) for k, v in sorted(sold.items(), key=lambda kv: -kv[1]) if v > 0 and k in by]


def best_sellers(book: Book, period: str | None = None, start: date | None = None, end: date | None = None,
                 today: date | None = None) -> dict:
    s, e, label = _period(period, start, end, today)
    return {"period": label, "from": s.isoformat(), "to": e.isoformat(),
            "items": [{"item": i.name, "unit": i.unit, "sold": _num(q), "in_stock": _num(stock_of(book, i.sku))}
                      for i, q in top_sellers(book, s, e)[:5]]}


def sold_in(book: Book, sku: str = "", party: str = "", period: str | None = None, start: date | None = None,
            end: date | None = None, today: date | None = None) -> dict:
    """How much of one item was sold, or how much one customer bought, in a period. Entries saved in the book only."""
    s, e, label = _period(period, start, end, today)
    out: dict = {"period": label, "from": s.isoformat(), "to": e.isoformat(), "party": party}
    if sku:
        it = next(i for i in book.items if i.sku == sku)
        mine = lambda x: s <= x.date <= e and x.sku == sku and (not party or x.party == party)  # noqa: E731
        sold = sum((m.qty for m in book.movements if m.type == "sold" and mine(m)), Decimal("0"))
        back = sum((a.qty or 0 for a in book.adjustments if a.kind == "sales_return" and mine(a)), Decimal("0"))
        return out | {"item": it.name, "unit": it.unit, "quantity_sold": _num(sold), "quantity_returned": _num(back)}
    mine = lambda x, who: s <= x.date <= e and who == party  # noqa: E731
    credit = sum((i.amount for i in book.invoices if i.kind == "sale" and not i.id.startswith("OB") and mine(i, i.party)), Decimal("0"))
    paid = sum((c.amount for c in book.cash_sales if mine(c, c.customer)), Decimal("0"))
    back = sum((a.amount or 0 for a in book.adjustments if a.kind == "sales_return" and mine(a, a.party)), Decimal("0"))
    return out | {"sales_total": _money(credit + paid), "sales_on_credit": _money(credit), "sales_paid_now": _money(paid),
                  "returned_total": _money(back)}


def paid_to_suppliers(book: Book, period: str | None = None, start: date | None = None, end: date | None = None,
                      today: date | None = None) -> dict:
    s, e, label = _period(period, start, end, today)
    by: dict[str, Decimal] = {}
    for p in book.payments:
        if p.direction == "out" and s <= p.date <= e:
            by[p.party] = by.get(p.party, Decimal("0")) + p.amount
    return {"period": label, "from": s.isoformat(), "to": e.isoformat(), "paid_total": _money(sum(by.values(), Decimal("0"))),
            "suppliers": [{"party": k, "paid": _money(v)} for k, v in sorted(by.items(), key=lambda kv: -kv[1])]}


# ---------------------------------------------------- new parties, old dues, corrections --
def money_received(book: Book, party: str = "", start: date | None = None, end: date | None = None, period: str | None = None,
                   today: date | None = None) -> dict:
    """Payments customers made towards their dues, newest first. Entries saved in the book only."""
    s, e, label = _period(period, start, end, today)
    rows = sorted((p for p in book.payments if p.direction == "in" and s <= p.date <= e and (not party or p.party == party)),
                  key=lambda p: (p.date, p.id), reverse=True)
    return {"period": label, "from": s.isoformat(), "to": e.isoformat(), "received_total": _money(sum((p.amount for p in rows), Decimal("0"))),
            "payments": [{"party": p.party, "date": p.date.isoformat(), "amount": _money(p.amount)} for p in rows[:50]], "count": len(rows)}


def goods_moved(book: Book, kind: str, sku: str = "", party: str = "", start: date | None = None, end: date | None = None, period: str | None = None,
                today: date | None = None) -> dict:
    """Who bought or supplied what: one row for each person and item, with the last date. kind "sold" or "received"."""
    s, e, label = _period(period, start, end, today)
    by: dict[tuple[str, str], list] = {}
    for m in book.movements:
        if m.type == kind and m.party and s <= m.date <= e and (not sku or m.sku == sku) and (not party or m.party == party):
            row = by.setdefault((m.party, m.sku), [Decimal("0"), m.date])
            row[0], row[1] = row[0] + m.qty, max(row[1], m.date)
    names = {i.sku: i for i in book.items}
    return {"period": label, "from": s.isoformat(), "to": e.isoformat(), "kind": kind,
            "rows": [{"party": p, "item": names[k].name, "unit": names[k].unit, "quantity": _num(q), "last": d.isoformat()}
                     for (p, k), (q, d) in sorted(by.items(), key=lambda kv: (kv[1][1], kv[1][0]), reverse=True) if k in names]}


def goods_received(book: Book, sku: str = "", party: str = "", start: date | None = None, end: date | None = None, period: str | None = None,
                   today: date | None = None) -> dict:
    """What came in from suppliers, by item. Opening stock isn't a purchase."""
    s, e, label = _period(period, start, end, today)
    by: dict[str, Decimal] = {}
    for m in book.movements:
        if m.type == "received" and s <= m.date <= e and (not sku or m.sku == sku) and (not party or m.party == party):
            by[m.sku] = by.get(m.sku, Decimal("0")) + m.qty
    names = {i.sku: i for i in book.items}
    return {"period": label, "from": s.isoformat(), "to": e.isoformat(),
            "bills_total": _money(sum((i.amount for i in book.invoices if i.kind == "purchase" and not i.id.startswith(("OB", "BAL")) and s <= i.date <= e and (not party or i.party == party)), Decimal("0"))),
            "received": [{"item": names[k].name, "unit": names[k].unit, "quantity": _num(v)} for k, v in sorted(by.items(), key=lambda kv: -kv[1]) if k in names]}


ADJUSTED = {"sales_return": "Returned by customers", "purchase_return": "Sent back to suppliers", "stock_loss": "Damaged or lost", "own_use": "Taken for home",
            "owner_in": "Your own money put into the shop"}


def adjustments_in(book: Book, kind: str, sku: str = "", party: str = "", start: date | None = None, end: date | None = None,
                   period: str | None = None, today: date | None = None) -> dict:
    """Returns, damaged goods or home use in a period, by item, with any money."""
    s, e, label = _period(period, start, end, today)
    names = {i.sku: i for i in book.items}
    by: dict[str, Decimal] = {}
    money = Decimal("0")
    for a in book.adjustments:
        if a.kind != kind or not s <= a.date <= e or (sku and a.sku != sku) or (party and a.party != party):
            continue
        money += a.amount or 0
        if a.sku and a.qty:
            by[a.sku] = by.get(a.sku, Decimal("0")) + a.qty
    return {"period": label, "from": s.isoformat(), "to": e.isoformat(), "what": ADJUSTED[kind], "amount": _money(money),
            "items": [{"item": names[k].name, "unit": names[k].unit, "quantity": _num(v)} for k, v in by.items() if k in names]}


def _owned_by(obj_id: str, entry: str) -> bool:
    return obj_id == entry or obj_id.endswith(f"-{entry}")


def effective(book: Book) -> Book:
    """The book as it stands after corrections: objects of cancelled entries left out."""
    gone = {r.reverses for r in book.reversals}
    if not gone:
        return book
    b = book.model_copy(deep=True)
    keep = lambda x: not any(_owned_by(x.id, e) for e in gone)  # noqa: E731
    b.movements = [m for m in b.movements if keep(m)]
    b.invoices = [i for i in b.invoices if keep(i)]
    b.payments = [p for p in b.payments if keep(p)]
    b.cash_sales = [c for c in b.cash_sales if keep(c)]
    b.expenses = [x for x in b.expenses if keep(x)]
    b.adjustments = [a for a in b.adjustments if keep(a)]
    b.parties = [p for p in b.parties if p.added_by not in gone]
    b.items = [i for i in b.items if i.added_by not in gone]
    return b


def reversed_by(book: Book) -> dict[str, str]:
    return {r.reverses: r.id for r in book.reversals}


def _clean_name(name: str) -> str:
    n = re.sub(r"\s+", " ", (name or "").strip(" .,'\"")).strip()
    if not n:
        raise LedgerError("What's their name?")
    n = "".join(ch for ch in n if ch.isprintable())
    if len(n) > 60:
        raise LedgerError("That name is too long. Please use a shorter name.")
    if any(ch.isupper() for ch in n):
        return n
    return re.sub(r"(?<![\d'’])(?<!\d )\b([a-z])", lambda m: m[1].upper(), n)      # "vinegar 500 ml" → "Vinegar 500 ml"


def _phone(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return ""
    if len(digits) == 14 and digits.startswith("0091"):
        digits = digits[4:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise LedgerError("That phone number doesn't look right. Please give a 10-digit mobile number.")
    return digits


def _owed(book: Book, p: Party) -> Decimal:
    kind = "sale" if p.kind == "customer" else "purchase"
    return sum((outstanding(book, i) for i in book.invoices if i.kind == kind and i.party == p.name), Decimal("0"))


def _known(book: Book, name: str) -> Party | None:
    n = name.strip().lower()
    return next((p for p in book.parties if p.name.lower() == n), None)


def prepare_add_party(book: Book, name: str, kind: str, phone: str | None = "") -> Pending:
    if kind not in ("customer", "supplier"):
        raise LedgerError("Is this a customer or a supplier?")
    nm = _clean_name(name)
    if (have := _known(book, nm)):
        raise LedgerError(f"You already have {have.name} as a {have.kind}.")
    ph = _phone(phone)
    lines = [f"New {kind}: {nm}", f"Phone: {ph}" if ph else "Phone: not given (add it later for WhatsApp reminders)"]
    return _pending("add_party", lines, {"name": nm, "kind": kind, "phone": ph, "date": _today().isoformat()},
                    headline=f"Added {kind} {nm}")


def prepare_opening_due(book: Book, party: str, amount, direction: str = "owes_you",
                        phone: str | None = "", on: str | date | None = None) -> Pending:
    """Money owed from before the shop started using the book (an opening balance)."""
    if direction not in ("owes_you", "you_owe"):
        raise LedgerError("Do they owe you, or do you owe them?")
    kind = "customer" if direction == "owes_you" else "supplier"
    a = _amount(amount)
    day = _on(on)
    p = _known(book, party) if party.strip() else None
    if p is None and party.strip():
        try:
            p = find_party(book, party)
        except LedgerError as exc:
            if str(exc).startswith("Which "):     # two could match: ask, never guess
                raise
            p = None
    new_party = None
    if p is None:
        new_party = _clean_name(party)
        if _known(book, new_party):
            raise LedgerError(f"{new_party} is already in your book as a "
                              f"{_known(book, new_party).kind}.")
    elif p.kind != kind:
        raise LedgerError(f"{p.name} is a {p.kind} in your book, so they can't "
                          f"{'owe you' if kind == 'customer' else 'be owed'} an opening balance this way.")
    name = p.name if p else new_party
    before = _owed(book, p) if p else Decimal("0")
    lines = [f"{kind.title()}: {name}" + (" (new)" if new_party else ""),
             f"{'Owes you' if kind == 'customer' else 'You owe'} from before: {inr(a)}",
             f"{'They owe you' if kind == 'customer' else 'You owe them'} after saving: {inr(before)} → {inr(before + a)}",
             f"Date: {day:%d %b %Y}",
             "Stock and cash don't change; this only records money owed from before."]
    data = {"party": name, "kind": kind, "amount": str(a), "date": day.isoformat(),
            "new_party": bool(new_party), "phone": _phone(phone) if new_party else ""}
    return _pending("opening_due", lines, data,
                    headline=f"Old dues {inr(a)} {'from' if kind == 'customer' else 'to'} {name}")


def _entry(book: Book, entry_id: str) -> LogEntry:
    e = next((x for x in book.log if x.id.upper() == entry_id.strip().upper()), None)
    if e is None:
        raise LedgerError(f"I can't find entry {entry_id.strip().upper()}. Check the number in Records → Entries.")
    return e


def last_correctable(book: Book) -> LogEntry | None:
    gone = reversed_by(book)
    return next((e for e in reversed(book.log) if e.action != "correction" and e.id not in gone), None)


def prepare_correction(book: Book, entry_id: str, reason: str = "") -> Pending:
    e = _entry(book, entry_id)
    if e.action == "correction":
        raise LedgerError(f"{e.id} is itself a correction. To undo it, record the original entry again.")
    if (by := reversed_by(book).get(e.id)):
        raise LedgerError(f"{e.id} was already cancelled by {by}.")
    cur = effective(book)
    after = book.model_copy(deep=True)
    after.reversals.append(Reversal(id="E9999", reverses=e.id, date=_today()))
    after = effective(after)
    # nothing may depend on what is being cancelled
    for p in cur.payments:
        for al in p.allocations:
            if _owned_by(al.invoice, e.id) and not _owned_by(p.id, e.id):
                raise LedgerError(f"Payment {p.id} is applied to {al.invoice} from {e.id}. "
                                  f"Cancel that payment first.")
    for r in cur.adjustments:
        for al in r.allocations:
            if _owned_by(al.invoice, e.id) and r.id != e.id:
                raise LedgerError(f"Return {r.id} is applied to {al.invoice} from {e.id}. "
                                  f"Cancel that return first.")
    items_added = [i for i in cur.items if i.added_by == e.id]
    for it in items_added:
        if any(m.sku == it.sku and not _owned_by(m.id, e.id) for m in [*cur.movements, *cur.adjustments]):
            raise LedgerError(f"{it.name} already has stock entries, so the entry that added it can't be cancelled.")
    parties_added = [p for p in cur.parties if p.added_by == e.id]
    for pa in parties_added:
        if any(x.party == pa.name for x in [*cur.movements, *cur.invoices, *cur.payments, *cur.adjustments] if not _owned_by(x.id, e.id)):
            raise LedgerError(f"{pa.name} already has other entries, so the entry that added them can't be cancelled.")
    lines = [f"Cancels: {e.id} ({e.summary.split(';')[0]})"]
    if items_added:
        names = ", ".join(i.name for i in items_added[:6]) + (f" and {len(items_added) - 6} more" if len(items_added) > 6 else "")
        lines.append(f"Removes from your items: {names}")
    for it in cur.items:
        if it in items_added:
            continue
        b0, b1 = stock_of(cur, it.sku), stock_of(after, it.sku)
        if b1 < 0:
            raise LedgerError(f"Cancelling {e.id} would leave {it.name} below zero. Record a stock correction instead.")
        if b0 != b1:
            lines.append(f"{it.name} stock after saving: {_num(b0)} → {_num(b1)} {it.unit}")
    for p in cur.parties:
        if p in parties_added:
            continue
        b0, b1 = _owed(cur, p), _owed(after, p)
        if b0 != b1:
            word = "They owe you" if p.kind == "customer" else "You owe them"
            lines.append(f"{word} ({p.name}) after saving: {inr(b0)} → {inr(b1)}")
    if parties_added:
        names = ", ".join(p.name for p in parties_added[:6]) + (f" and {len(parties_added) - 6} more" if len(parties_added) > 6 else "")
        lines.append(f"Removes from your customers and suppliers: {names}")
    t0 = sales_and_expenses(cur, start=date.min, end=date.max)
    t1 = sales_and_expenses(after, start=date.min, end=date.max)
    if t0["sales_paid_now"] != t1["sales_paid_now"]:
        lines.append(f"Sales paid now (all time): {t0['sales_paid_now']['display']} → {t1['sales_paid_now']['display']}")
    if t0["returned_total"] != t1["returned_total"]:
        lines.append(f"Goods returned by customers (all time): {t0['returned_total']['display']} → {t1['returned_total']['display']}")
    if t0["taken_home"] != t1["taken_home"]:
        lines.append(f"Taken for home (all time): {t0['taken_home']['display']} → {t1['taken_home']['display']}")
    if t0["expenses_total"] != t1["expenses_total"]:
        lines.append(f"Expenses (all time): {t0['expenses_total']['display']} → {t1['expenses_total']['display']}")
    if reason.strip():
        lines.append(f"Reason: {reason.strip()[:80]}")
    lines.append(f"{e.id} stays in your records, marked as cancelled. Nothing is deleted.")
    return _pending("correction", lines, {"reverses": e.id, "reason": reason.strip()[:80],
                                          "date": _today().isoformat()},
                    headline=f"Cancelled {e.id}")


UNIT_PLURALS = {"carton": "cartons", "bag": "bags", "tin": "tins", "pack": "packs", "packet": "packets",
                "box": "boxes", "case": "cases", "sack": "sacks", "kg": "kg", "kgs": "kg", "kilo": "kg",
                "kilogram": "kg", "litre": "litres", "liter": "litres", "ltr": "litres", "unit": "units",
                "piece": "pieces", "pcs": "pieces", "nos": "pieces", "bottle": "bottles", "dozen": "dozen",
                "jar": "jars", "pouch": "pouches", "bundle": "bundles", "roll": "rolls", "tray": "trays",
                "metre": "metre", "meter": "metre", "mtr": "metre", "m": "metre"}


def _unit(u: str) -> str:
    w = (u or "").strip().lower().rstrip(".")
    if not w:
        raise LedgerError("What unit do you count it in: bags, cartons, tins, kg, pieces…?")
    if w in UNIT_PLURALS.values():
        return w
    if w in UNIT_PLURALS:
        return UNIT_PLURALS[w]
    if w.endswith("s") and w[:-1] in UNIT_PLURALS:
        return UNIT_PLURALS[w[:-1]]
    if not re.fullmatch(r"[a-z]{2,20}", w):
        raise LedgerError("Please give the unit as one word, like bags, cartons or kg.")
    return w


def _sku(book: Book, name: str) -> str:
    base = re.sub(r"[^A-Z0-9]+", "", name.upper())[:10] or "ITEM"
    sku, n = base, 2
    while any(i.sku == sku for i in book.items):
        sku, n = f"{base[:8]}{n}", n + 1
    return sku


def prepare_add_item(book: Book, name: str, unit: str, qty=0, reorder=0, unit_note: str = "",
                     on: str | date | None = None) -> Pending:
    """A new item, with the stock in hand right now (opening stock) and when to reorder."""
    nm = _clean_name(name)
    if any(i.name.lower() == nm.lower() or nm.lower() in [a.lower() for a in i.aliases] for i in book.items):
        raise LedgerError(f"You already have {nm} in your items.")
    u = _unit(unit)
    try:
        q = Decimal(str(qty or 0))
        r = Decimal(str(reorder or 0))
    except Exception:  # noqa: BLE001
        raise LedgerError("Please give the stock and reorder level as numbers.")
    if q < 0 or r < 0:
        raise LedgerError("Stock and reorder level can't be negative.")
    day = _on(on)
    lines = [f"New item: {nm}", f"Counted in: {u}" + (f" ({unit_note})" if unit_note else ""),
             f"Stock in hand now: {_num(q)} {u}", f"Reorder when below: {_num(r)} {u}" if r else
             "Reorder level: not set (you won't get low-stock alerts for it)"]
    data = {"name": nm, "unit": u, "unit_note": unit_note.strip()[:40], "qty": str(q), "reorder": str(r),
            "sku": _sku(book, nm), "date": day.isoformat()}
    return _pending("add_item", lines, data, headline=f"Added item {nm} ({_num(q)} {u})")


def prepare_import(book: Book, kind: str, rows: list[dict], filename: str = "",
                   updates: list[dict] | None = None, move: bool = False, notes: list[str] | None = None) -> Pending:
    """One slip for all the new rows from a checked spreadsheet (app/importers/sheet.py).
    `updates`: balance changes for parties already in the book (only when the other app is the book).
    `move`: the one-time move of old balances from the shop's other app."""
    updates = updates or []
    if kind not in ("items", "parties"):
        raise LedgerError("Unknown import type.")
    if not rows and not updates:
        raise LedgerError("There's nothing new to add from that file.")
    if move and (done := balances_moved(book)):
        raise LedgerError(f"Your old balances were already moved here (entry {done.id}). Undo that entry first "
                          "if you want to move them again, so nothing is counted twice.")
    lines = [f"From file: {filename}" if filename else "From a spreadsheet"]
    if move:
        src = SOFTWARE.get(book.setup.software) if book.setup.software not in ("none", "other") else "your other app"
        lines.insert(0, f"One-time move of your old balances from {src}. After this, keep your book here.")
    if kind == "items":
        lines.append(f"New items: {len(rows)}")
        for r in rows[:8]:
            lines.append(f"{r['name']}: {_num(Decimal(r['qty']))} {r['unit']} in stock"
                         + (f", reorder at {_num(Decimal(r['reorder']))}" if Decimal(r['reorder']) else ""))
    else:
        cust = [r for r in rows if r["kind"] == "customer"]
        lines += [f"New customers: {len(cust)}", f"New suppliers: {len(rows) - len(cust)}"]
        owed_in = sum((Decimal(r["dues"]) for r in cust), Decimal("0"))
        owed_out = sum((Decimal(r["dues"]) for r in rows if r["kind"] == "supplier"), Decimal("0"))
        if owed_in:
            lines.append(f"Old dues customers owe you: {inr(owed_in)}")
        if owed_out:
            lines.append(f"Old dues you owe suppliers: {inr(owed_out)}")
        for r in rows[:8]:
            lines.append(f"{r['name']}: {r['kind']}" + (f", {inr(Decimal(r['dues']))} from before" if Decimal(r['dues']) else ""))
    if len(rows) > 8:
        lines.append(f"…and {len(rows) - 8} more, all shown in the preview.")
    if updates:
        lines.append(f"{'Stock counts' if kind == 'items' else 'Balances'} updated: {len(updates)}")
        for u in updates[:8]:
            lines.append(f"{u['name']}: {_num(Decimal(u['before']))} → {_num(Decimal(u['after']))} {u['unit']}" if kind == "items" else
                         f"{u['name']}: {'owes you' if u['kind'] == 'customer' else 'you owe'} "
                         f"{inr(Decimal(u['before']))} → {inr(Decimal(u['after']))}")
        if len(updates) > 8:
            lines.append(f"…and {len(updates) - 8} more, all shown in the preview.")
    lines += notes or []
    lines.append("You can undo the whole import later as one correction.")
    what = "items" if kind == "items" else "customers and suppliers"
    src = SOFTWARE.get(book.setup.software, "") if book.setup.software not in ("none", "other") else ""
    headline = (f"{MOVE_HEADLINE} {src or (filename[:40] or 'a file')}: {len(rows)} {what}" if move else
                f"Updated {'stock' if kind == 'items' else 'balances'} from {filename[:40] or 'a file'}: {len(updates)} changed, {len(rows)} new" if updates
                else f"Imported {len(rows)} {what}" + (f" from {filename[:40]}" if filename else ""))
    return _pending("import_rows", lines, {"kind": kind, "rows": rows, "updates": updates, "file": filename[:80],
                                          "date": _today().isoformat()}, headline=headline)


# ---------------------------------------------------- returns, losses and home use --
def _small_unit(it: Item, qty, unit: str | None) -> tuple[Decimal, str]:
    """"2 kg" of an item counted in 50 kg bags is 0.04 bags, when that comes out exactly."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(kg|g|l|litres?|ml)\s+each", (it.unit_note or "").strip().lower())
    if m and unit:
        same = {"kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg", "litre": "l", "litres": "l",
                "liter": "l", "liters": "l", "ltr": "l", "ltrs": "l"}
        u, big = same.get(unit.lower(), unit.lower()), same.get(m.group(2), m.group(2))
        if u == big and u not in (it.unit.lower(), it.unit.lower().rstrip("s")):
            q = Decimal(str(qty)) / Decimal(m.group(1))
            if q == q.quantize(Decimal("0.001")):
                return _qty(q, it, None), f"{_num(Decimal(str(qty)))} {big} is {_num(q)} {it.unit} ({it.unit_note})"
            raise LedgerError(f"{it.name} is counted in {it.unit} ({it.unit_note}). How many {it.unit}?")
    return _qty(qty, it, unit), ""


def _take_out(book: Book, it: Item, q: Decimal, what: str) -> Decimal:
    now = stock_of(book, it.sku)
    if q > now:
        raise LedgerError(f"Only {_num(now)} {it.unit} of {it.name} in stock, so I can't record {_num(q)} {what}.")
    return now


def last_price(book: Book, sku: str, party: str = "", bought: bool = False) -> tuple[Decimal, date] | None:
    """The price for each in the latest sale (or purchase) of this item, to that party when named."""
    found: list[tuple[date, str, Decimal]] = []
    for m in book.movements:
        if m.sku != sku or m.type != ("received" if bought else "sold") or (party and m.party != party):
            continue
        total = next((i.amount for i in book.invoices if _owned_by(i.id, m.id)), None) or \
            next((c.amount for c in book.cash_sales if c.id == m.id), None)
        if total and m.qty and _q(total / m.qty) * m.qty == total:
            found.append((m.date, m.id, _q(total / m.qty)))
    return (max(found)[2], max(found)[0]) if found else None


def prepare_return(book: Book, kind: str, party: str = "", item: str = "", qty=None, unit: str | None = None,
                   rate=None, total=None, method: str | None = None, damaged: bool = False, no_money: bool = False,
                   on: str | date | None = None) -> Pending:
    """Goods back from a customer (sales_return) or sent back to a supplier (purchase_return).
    `method` says money was handed over; without it the amount comes off the dues."""
    from_customer = kind == "sales_return"
    who = "customer" if from_customer else "supplier"
    p = find_party(book, party, who) if party.strip() else None
    if p is None and not from_customer:
        raise LedgerError("Which supplier did you send it back to?")
    day = _on(on)
    lines: list[str] = []
    data: dict = {"party": p.name if p else "", "date": day.isoformat(), "restock": not damaged}
    warn: list[str] = []
    it = find_item(book, item) if item.strip() else None
    if it is not None:
        if qty in (None, ""):
            raise LedgerError(f"How many {it.unit} of {it.name}?")
        q, small = _small_unit(it, qty, unit)
        lines.append(f"Goods returned: {_many(q, it.unit)} of {it.name}")
        data.update({"sku": it.sku, "qty": str(q)})
        now = stock_of(book, it.sku) if from_customer else _take_out(book, it, q, "sent back")
        after = now + q if from_customer and not damaged else now if from_customer else now - q
        if small:
            warn.append(small)
        if from_customer and damaged:
            warn.append("They came back damaged, so they aren't added to your stock.")
        else:
            warn.insert(0, f"Stock after saving: {_num(now)} → {_num(after)} {it.unit}")
        had = sum((m.qty for m in book.movements if m.sku == it.sku and p and m.party == p.name
                   and m.type == ("sold" if from_customer else "received")), Decimal("0")) - sum(
                  (a.qty for a in book.adjustments if a.sku == it.sku and a.kind == kind and p and a.party == p.name), Decimal("0"))
        if p and q > had:
            warn.append(f"⚠ Your book shows only {_num(max(had, Decimal('0')))} {it.unit} "
                        f"{'sold to' if from_customer else 'received from'} {p.name}")
        if not from_customer and after < it.reorder_level:
            warn.append(_low_note(it, now))
    amount = None
    if not no_money:
        if total not in (None, ""):
            amount = _amount(total)
        elif rate not in (None, "") and it is not None:
            amount = _q(q * _amount(rate))
        elif it is None:
            raise LedgerError("How much money was given back?")
        else:
            was = last_price(book, it.sku, p.name if p else "", bought=not from_customer)
            hint = f" The last price in your book is {inr(was[0])} each, on {was[1]:%d %b %Y}." if was else ""
            raise LedgerError(f"What were the {_many(q, it.unit)} of {it.name} worth?{hint} Please say it again with the "
                              f"price, for example “… at ₹2,100 each”, or with “no money” if none changed.")
    lines.append((f"{'To' if from_customer == (it is None) else 'From'}: {p.name}") if p else f"{'From' if it else 'To'}: walk-in customer")
    lines.append(f"Date: {day:%d %b %Y}")
    if amount is None:
        lines.append("No money changes; only your stock does." if not damaged or not from_customer
                     else "No money and no stock changes; this only keeps a note of it.")
    elif method:
        m = _method(method)
        lines.append(f"{'Money given back' if from_customer else 'Money received back'}: {inr(amount)} by {METHOD_WORD[m]}")
        data["method"] = m
    else:
        if p is None:
            raise LedgerError("Did you give the money back? Please say how, for example “refund ₹500 cash”.")
        owed = _owed(book, p)
        if amount > owed:
            raise LedgerError((f"{p.name} owes you {inr(owed)}" if from_customer else f"You owe {p.name} {inr(owed)}")
                              + f", less than the {inr(amount)} returned. If money was given back, please say how, for example "
                              f"“refund {inr(amount).removesuffix('.00')} cash”.")
        data["allocations"] = _allocate(book, p, amount, None)
        lines.append(f"Taken off their dues: {inr(amount)}" if from_customer else f"Taken off what you owe: {inr(amount)}")
        lines.append("Applied to: " + ", ".join(f"{x['invoice']} ({inr(Decimal(x['amount']))})" for x in data["allocations"]))
        lines.append(f"{'They owe you' if from_customer else 'You owe them'} after saving: {inr(owed)} → {inr(owed - amount)}")
    if amount is not None:
        data["amount"] = str(amount)
    if it is None:
        lines.append("No item named, so stock doesn't change.")
    goods = f"{_many(Decimal(data['qty']), it.unit)} of {it.name}" if it else "Money back"
    tail = f" ({inr(amount)})" if amount is not None else ""
    side = f"returned by {p.name if p else 'a customer'}" if from_customer else f"returned to {p.name}"
    head = f"{goods} {side}{tail}" if it else f"{'Refund to' if from_customer else 'Refund from'} {p.name if p else 'a customer'}{tail}"
    return _pending(kind, lines + warn, data, headline=head)


LOSS_REASONS = [(r"expir", "Expired"), (r"stolen|theft|chori", "Stolen"), (r"\blost\b|missing|gum\b|gayab", "Lost"),
                (r"broke|toot|leak", "Broken")]


def prepare_loss(book: Book, item: str, qty, unit: str | None = None, reason: str = "",
                 on: str | date | None = None) -> Pending:
    """Damaged, expired or lost goods: stock goes down and no money moves."""
    it = find_item(book, item)
    if qty in (None, ""):
        raise LedgerError(f"How many {it.unit} of {it.name}?")
    q, small = _small_unit(it, qty, unit)
    now = _take_out(book, it, q, "as damaged or lost")
    day = _on(on)
    why = next((w for rx, w in LOSS_REASONS if re.search(rx, reason.lower())), "Damaged")
    lines = [f"Damaged or lost: {_many(q, it.unit)} of {it.name}", f"What happened: {why}", f"Date: {day:%d %b %Y}",
             f"Stock after saving: {_num(now)} → {_num(now - q)} {it.unit}"]
    if small:
        lines.append(small)
    if now - q < it.reorder_level:
        lines.append(_low_note(it, now))
    lines.append("No money changes. This isn't a sale or an expense.")
    return _pending("stock_loss", lines, {"sku": it.sku, "qty": str(q), "date": day.isoformat(), "reason": why},
                    headline=f"{_many(q, it.unit)} of {it.name} {why.lower()}")


def prepare_owner_in(book: Book, amount=None, method: str | None = "cash", on: str | date | None = None) -> Pending:
    """The owner's own money put into the shop."""
    if amount in (None, ""):
        raise LedgerError("How much did you put in? Please give the amount in rupees.")
    a, day, m = _amount(amount), _on(on), _method(method)
    return _pending("owner_in", [f"Your own money put into the shop: {inr(a)}", f"Date: {day:%d %b %Y}", f"Put in as: {METHOD_WORD[m]}",
                                 "This is your own money, so it isn't counted as a sale."],
                    {"amount": str(a), "method": m, "date": day.isoformat()}, headline=f"{inr(a)} of your own money put into the shop ({METHOD_WORD[m]})")


def prepare_own_use(book: Book, item: str = "", qty=None, unit: str | None = None, amount=None,
                    method: str | None = "cash", on: str | date | None = None) -> Pending:
    """Goods from the shop, or money from the counter or bank, that the owner took for home."""
    day = _on(on)
    if item.strip():
        it = find_item(book, item)
        if qty in (None, ""):
            raise LedgerError(f"How many {it.unit} of {it.name}?")
        q, small = _small_unit(it, qty, unit)
        now = _take_out(book, it, q, "taken home")
        lines = [f"Taken for home: {_many(q, it.unit)} of {it.name}", f"Date: {day:%d %b %Y}",
                 f"Stock after saving: {_num(now)} → {_num(now - q)} {it.unit}"]
        if small:
            lines.append(small)
        if now - q < it.reorder_level:
            lines.append(_low_note(it, now))
        lines.append("No money changes. This isn't a sale or an expense.")
        return _pending("own_use", lines, {"sku": it.sku, "qty": str(q), "date": day.isoformat()},
                        headline=f"{_many(q, it.unit)} of {it.name} taken for home")
    if amount in (None, ""):
        raise LedgerError("How much did you take for home? Please give the amount in rupees.")
    a = _amount(amount)
    m = _method(method)
    lines = [f"Taken for home: {inr(a)}", f"Date: {day:%d %b %Y}", f"Taken from: {METHOD_WORD[m]}",
             "This is your own money, so it isn't counted as a shop expense."]
    return _pending("own_use", lines, {"amount": str(a), "method": m, "date": day.isoformat()},
                    headline=f"{inr(a)} taken for home ({METHOD_WORD[m]})")


DUPLICATE_WINDOW = timedelta(minutes=10)
# Two of these really can happen minutes apart (two customers each buying one bag), so the owner may
# save the second one after being asked again. The others (a new name, an import) can't.
CAN_REPEAT = {"receive_goods", "sell_goods", "payment_in", "payment_out", "cash_sale", "expense", *ADJUSTMENTS}


class DuplicateEntry(LedgerError):
    """The same entry was saved a few minutes ago. `entry_id` is the earlier one; passing it back as
    `again` to commit() is the owner's second yes."""
    def __init__(self, message: str, entry_id: str):
        super().__init__(message)
        self.entry_id = entry_id


def _goods_total(d: dict) -> Decimal:
    return _q(Decimal(d["total"])) if d.get("total") else _q(Decimal(d["qty"]) * Decimal(d["rate"]))


def commit(book: Book, pending: Pending, now: datetime | None = None, again: str | None = None) -> tuple[Book, LogEntry]:
    """Save a confirmed entry. The only function that changes the book.
    `again`: the owner was shown that it matches this earlier entry, and said it really happened twice."""
    now = now or datetime.now(timezone.utc)
    if not hmac.compare_digest(pending.signature.encode(), _sign(pending).encode()):
        raise LedgerError("This entry was changed after it was checked. Please ask again.")
    if (why := mirror_refusal(book, pending.action)):
        raise LedgerError(why)
    if any(e.pending_id == pending.id for e in book.log):
        raise LedgerError("Already saved: this entry was confirmed once. Not saved again.")
    gone = reversed_by(book)
    for e in reversed(book.log):
        if e.id in gone:
            continue                              # cancelled, so recording it again is right
        try:
            at = datetime.fromisoformat(e.at)
            at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        except ValueError:                        # a guest's hand-edited file: not a reason to refuse
            continue
        if now - at > DUPLICATE_WINDOW:
            break
        if e.fingerprint == pending.fingerprint:
            seen = (f"This looks like a duplicate of entry {e.id}, saved at "
                    f"{at.astimezone(timezone(timedelta(hours=5, minutes=30))):%H:%M}: “{e.summary.split(';')[0]}”.")
            if pending.action not in CAN_REPEAT:
                raise LedgerError(f"{seen} Not saved.")
            if again != e.id:                     # the newest match: a third one asks again
                raise DuplicateEntry(f"{seen} Not saved yet. Did it really happen twice?", e.id)
            break
    d = pending.data
    new = book.model_copy(deep=True)
    view = effective(new)                      # checks see the book as corrected
    n = len(new.log) + 1
    entry_id = f"E{n:04d}"
    day = date.fromisoformat(d["date"])
    # re-validate against the current book (stock or balances may have changed)
    for who in {d.get("party"), d.get("customer")} - {None, ""}:
        if any(p.name == who for p in new.parties) and not any(p.name == who for p in view.parties):
            raise LedgerError(f"{who} is no longer in your book.")
    if d.get("sku") and pending.action != "add_item" and not any(i.sku == d["sku"] for i in view.items):
        raise LedgerError("That item no longer exists.")
    if pending.action == "receive_goods":
        it = next((i for i in new.items if i.sku == d["sku"]), None)
        if it is None:
            raise LedgerError("That item no longer exists.")
        new.movements.append(Movement(id=entry_id, date=day, type="received", sku=it.sku,
                                      qty=Decimal(d["qty"]), party=d["party"]))
        if d.get("rate") or d.get("total"):
            new.invoices.append(Invoice(id=f"BILL-{entry_id}", kind="purchase", party=d["party"],
                                        date=day, due=day + timedelta(days=15),
                                        amount=_goods_total(d)))
    elif pending.action == "sell_goods":
        if Decimal(d["qty"]) > stock_of(view, d["sku"]):
            raise LedgerError("Not enough stock any more. Please check and try again.")
        new.movements.append(Movement(id=entry_id, date=day, type="sold", sku=d["sku"],
                                      qty=Decimal(d["qty"]), party=d["party"]))
        if d.get("rate") or d.get("total"):
            new.invoices.append(Invoice(id=f"INV-{entry_id}", kind="sale", party=d["party"],
                                        date=day, due=day + timedelta(days=15),
                                        amount=_goods_total(d)))
    elif pending.action == "cash_sale":
        if d.get("sku"):
            if Decimal(d["qty"]) > stock_of(view, d["sku"]):
                raise LedgerError("Not enough stock any more. Please check and try again.")
            new.movements.append(Movement(id=entry_id, date=day, type="sold", sku=d["sku"],
                                          qty=Decimal(d["qty"]), party=d.get("customer", "")))
        new.cash_sales.append(CashSale(id=entry_id, date=day, amount=Decimal(d["amount"]), method=d["method"],
                                       sku=d.get("sku", ""), qty=Decimal(d["qty"]) if d.get("sku") else None,
                                       customer=d.get("customer", "")))
    elif pending.action == "expense":
        new.expenses.append(Expense(id=entry_id, date=day, amount=Decimal(d["amount"]), category=d["category"],
                                    paid_from=d["paid_from"], note=d.get("note", "")))
    elif pending.action == "add_party":
        if _known(view, d["name"]):
            raise LedgerError(f"{d['name']} is already in your book.")
        new.parties.append(Party(name=d["name"], kind=d["kind"], phone=d.get("phone", ""), added_by=entry_id))
    elif pending.action == "add_item":
        if any(i.name.lower() == d["name"].lower() for i in view.items):
            raise LedgerError(f"{d['name']} is already in your items.")
        sku = d["sku"] if not any(i.sku == d["sku"] for i in new.items) else _sku(new, d["name"])
        new.items.append(Item(sku=sku, name=d["name"], unit=d["unit"], unit_note=d.get("unit_note", ""),
                              reorder_level=Decimal(d["reorder"]), added_by=entry_id))
        if Decimal(d["qty"]) > 0:
            new.movements.append(Movement(id=entry_id, date=day, type="opening", sku=sku, qty=Decimal(d["qty"]),
                                          note="Stock in hand when added"))
    elif pending.action == "import_rows":
        names = {i.name.lower() for i in view.items} if d["kind"] == "items" else {p.name.lower() for p in view.parties}
        clash = [r["name"] for r in d["rows"] if r["name"].lower() in names]
        if clash:
            raise LedgerError(f"Already in your book now: {', '.join(clash[:5])}. Please import the file again.")
        for i, r in enumerate(d["rows"], start=1):
            if d["kind"] == "items":
                sku = _sku(new, r["name"])
                new.items.append(Item(sku=sku, name=r["name"], unit=r["unit"], unit_note=r.get("unit_note", ""),
                                      reorder_level=Decimal(r["reorder"]), added_by=entry_id,
                                      aliases=[c] if (c := r.get("code", "")) and not any(c.lower() in (x.name.lower(), x.sku.lower(), *map(str.lower, x.aliases)) for x in [*view.items, *(n for n in new.items if n.added_by == entry_id)]) else [],
                                      cost=Decimal(r["cost"]) if r.get("cost") else None, price=Decimal(r["price"]) if r.get("price") else None,
                                      supplier=r.get("supplier", ""), place=r.get("place", "")))
                if Decimal(r["qty"]) > 0:
                    new.movements.append(Movement(id=f"OPEN{i}-{entry_id}", date=day, type="opening", sku=sku,
                                                  qty=Decimal(r["qty"]), note="Stock in hand (spreadsheet import)"))
            else:
                new.parties.append(Party(name=r["name"], kind=r["kind"], phone=r.get("phone", ""), added_by=entry_id))
                if Decimal(r["dues"]) > 0:
                    new.invoices.append(Invoice(id=f"OB{i}-{entry_id}", kind="sale" if r["kind"] == "customer" else "purchase",
                                                party=r["name"], date=day, due=day, amount=Decimal(r["dues"]),
                                                note="Opening balance (spreadsheet import)"))
        for i, u in enumerate(d.get("updates", []) if d["kind"] == "items" else [], start=1):     # stock refresh, same reason
            it = next((x for x in view.items if x.sku == u["sku"]), None)
            if it is None or it.unit != u["unit"]:
                raise LedgerError(f"{u['name']} changed in your book meanwhile. Please check the file again.")
            if stock_of(view, it.sku) != Decimal(u["before"]):
                raise LedgerError(f"{it.name}'s stock changed since the file was checked. Please check it again.")
            delta = Decimal(u["after"]) - Decimal(u["before"])
            if delta:
                new.movements.append(Movement(id=f"{'MORE' if delta > 0 else LESS}{i}-{entry_id}", date=day, type="adjustment", sku=it.sku,
                                              qty=abs(delta), note=f"Stock update from {d.get('file') or 'file'}"))
        for i, u in enumerate(d.get("updates", []) if d["kind"] == "parties" else [], start=1):     # balance refresh (other app is the book)
            p = _known(view, u["name"])
            if p is None or p.kind != u["kind"]:
                raise LedgerError(f"{u['name']} changed in your book meanwhile. Please check the file again.")
            if _owed(view, p) != Decimal(u["before"]):
                raise LedgerError(f"{p.name}'s balance changed since the file was checked. Please check it again.")
            delta = Decimal(u["after"]) - Decimal(u["before"])
            if delta > 0:
                new.invoices.append(Invoice(id=f"BAL{i}-{entry_id}", kind="sale" if p.kind == "customer" else "purchase",
                                            party=p.name, date=day, due=day, amount=delta,
                                            note=f"Balance update from {d.get('file') or 'file'}"))
            elif delta < 0:
                allocs = _allocate(view, p, -delta, None)
                new.payments.append(Payment(id=f"BAL{i}-{entry_id}", date=day, party=p.name,
                                            direction="in" if p.kind == "customer" else "out", amount=-delta,
                                            note=f"Balance update from {d.get('file') or 'file'}",
                                            allocations=[Allocation(**a) for a in allocs]))
    elif pending.action == "opening_due":
        if d.get("new_party"):
            if _known(view, d["party"]):
                raise LedgerError(f"{d['party']} was added meanwhile. Please ask again.")
            new.parties.append(Party(name=d["party"], kind=d["kind"], phone=d.get("phone", ""), added_by=entry_id))
        elif not _known(view, d["party"]):
            raise LedgerError(f"{d['party']} is no longer in your book.")
        new.invoices.append(Invoice(id=f"OB-{entry_id}", kind="sale" if d["kind"] == "customer" else "purchase",
                                    party=d["party"], date=day, due=day, amount=Decimal(d["amount"]),
                                    note="Opening balance (owed from before)"))
    elif pending.action in ADJUSTMENTS:
        if d.get("sku"):
            if not any(i.sku == d["sku"] for i in view.items):
                raise LedgerError("That item no longer exists.")
            if pending.action != "sales_return" and Decimal(d["qty"]) > stock_of(view, d["sku"]):
                raise LedgerError("Not enough stock any more. Please check and try again.")
        for a in d.get("allocations", []):
            inv = next((i for i in view.invoices if i.id == a["invoice"]), None)
            if inv is None or outstanding(view, inv) < Decimal(a["amount"]):
                raise LedgerError("The balance changed since this was checked. Please ask again.")
        new.adjustments.append(Adjustment(
            id=entry_id, date=day, kind=pending.action, sku=d.get("sku", ""), qty=Decimal(d["qty"]) if d.get("sku") else None,
            restock=d.get("restock", True), party=d.get("party", ""), amount=Decimal(d["amount"]) if d.get("amount") else None,
            method=d.get("method", ""), allocations=[Allocation(**a) for a in d.get("allocations", [])], note=d.get("reason", "")))
    elif pending.action == "correction":
        target = d["reverses"]
        if target in reversed_by(new):
            raise LedgerError(f"{target} was already cancelled.")
        prepare_correction(book, target)          # re-run every check against the current book
        new.reversals.append(Reversal(id=entry_id, reverses=target, date=day, reason=d.get("reason", "")))
    else:
        for a in d["allocations"]:
            inv = next((i for i in view.invoices if i.id == a["invoice"]), None)
            if inv is None or outstanding(view, inv) < Decimal(a["amount"]):
                raise LedgerError("The balance changed since this was checked. Please ask again.")
        new.payments.append(Payment(id=entry_id, date=day, party=d["party"],
                                    direction="in" if pending.action == "payment_in" else "out",
                                    amount=Decimal(d["amount"]),
                                    note=f"By {METHOD_WORD[d['method']]}" if d.get("method") else "",
                                    allocations=[Allocation(**a) for a in d["allocations"]]))
    entry = LogEntry(id=entry_id, at=now.isoformat(), action=pending.action, summary=pending.summary,
                     fingerprint=pending.fingerprint, pending_id=pending.id)
    new.log.append(entry)
    return new, entry
