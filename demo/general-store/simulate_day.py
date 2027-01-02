"""Makes up one trading day for the demo shop, from the stock and dues it really has.

    python demo/general-store/simulate_day.py                the days not made yet, up to today (at most the last 7)
    python demo/general-store/simulate_day.py 2027-01-05     that day only
    python demo/general-store/simulate_day.py --live 2027-01-05    the day as a list for live_driver.js

Every day is drawn at random: what kind of day it is, what happens, in what order, to whom, how much, and how it is
said. It looks back at recent days and stays away from their kind of day, wording, people and goods, so two days are
never alike. The seed is kept in the day's file, only so that a day can be explained later.

Each day goes to days/<date>.json with the exact result every message must give, so rehearse.py replays it for ever
after. A day is never made twice: the same messages were typed into the live shop. A day made late gets its date
written in each message, as a shopkeeper catching up would.
"""
import csv
import json
import random
import re
import secrets
import subprocess
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).parent
DAYS = HERE / "days"
FIRST = date(2027, 1, 2)                 # 1 Jan 2027 and before are in entries.json
NOW = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
LOOK_BACK = 5                            # days whose wording, people and goods are avoided

SUPPLIER = [("Fresh Dairy Agency", ("Milk", "Curd", "Butter", "Eggs", "Bread", "Ghee")), ("National Beverages", ("Cold drink", "Drinking water")),
            ("Shree Ganesh Oil Depot", ("oil 1 L", "oil 15 L")), ("Annapurna Masala Co", ("powder 100 g", "Jeera", "Garam", "Elaichi", "Hing")),
            ("Raj Stationery & Novelties", ("Notebook", "Ball pen")), ("Om Pooja Bhandar", ("Agarbatti", "Camphor", "Candles", "Matchbox")),
            ("Mahavir Wholesale", ("Sugar", "Rice", "rice", "atta", "Maida", "Sooji", "Poha", "dal", "Rajma", "chana", "Jaggery", "Besan", "Salt"))]

# kind of day: how many things happen, how big the counter total is, and what happens more than usual
KINDS = {
    "ordinary": ((9, 14), 1.0, {}), "quiet": ((4, 8), 0.5, {}), "busy": ((15, 24), 1.5, {"credit": 3, "cash": 3}),
    "rain, few customers": ((4, 7), 0.35, {"credit": 2, "loss": 1}), "delivery vans": ((9, 14), 0.9, {"receive": 7, "pay_out": 2}),
    "collecting dues": ((9, 15), 0.9, {"pay_in": 8}), "festival rush": ((16, 26), 2.1, {"cash": 6, "credit": 4, "receive": 2}),
    "stock check": ((9, 14), 0.8, {"loss": 4, "return_in": 1, "own": 1}), "new faces": ((9, 14), 1.1, {"new_customer": 4, "new_item": 2}),
    "everything goes wrong": ((10, 17), 0.8, {"mistake": 4, "return_in": 3, "loss": 2, "return_out": 2}),
    "home needs": ((7, 12), 0.9, {"own": 4, "expense": 2}), "bills to pay": ((8, 13), 1.0, {"expense": 5, "pay_out": 4}),
    "wedding in the lane": ((12, 19), 1.4, {"credit": 7, "receive": 2, "return_in": 1}), "spring cleaning": ((8, 13), 0.7, {"expense": 4, "loss": 4, "return_out": 1}),
}
USUAL = {"credit": 6, "cash": 3, "pay_in": 3, "receive": 2, "expense": 2, "pay_out": 1, "loss": 0.8, "own": 0.6, "return_in": 0.6,
         "return_out": 0.3, "mistake": 0.8, "new_customer": 0.4, "new_item": 0.25}

# Ways a shopkeeper says it. {en} and {hi} hold the date when a day is typed late.
SAY = {
    "credit": ["Sold {q} {u} of {i} to {w} on credit at {p} each{en}", "{w} took {q} {u} of {i} on credit at {p} each{en}",
               "Gave {q} {u} {i} to {w} on credit at {p} each{en}", "Sold {q} {u} of {i} to {w} for {t} on credit{en}",
               "Sold {q} {u} {i} on credit to {w}, {p} each{en}", "{w} ko {q} {u} {i} udhaar diya {p} wala{hi}",
               "{w} {q} {u} {i} le gaya udhaar pe {p} wala{hi}", "{w} ko {q} {u} {i} udhaar di {p} ke hisaab se{hi}",
               "{w} ne {q} {u} {i} udhaar liya {p} wala{hi}", "{q} {u} {i} {w} ko udhaar diya {p} wala{hi}",
               "{w} ko {q} {u} {i} {p} wala udhaar{hi}", "{q} {u} {i} {w} ko udhaar {p} wala{hi}", "{w} ko udhaar diya {q} {u} {i} {p} wala{hi}",
               "{w} ke khate mein {q} {u} {i} likh do {p} wala{hi}", "Put {q} {u} of {i} on {w}'s account at {p} each{en}"],
    "cash": ["Sold {q} {u} of {i} for {m} at {p} each{en}", "Sold {q} {u} {i} at {p} each, paid by {m}{en}", "Sold {q} {u} of {i} for {t} by {m}{en}",
             "{q} {u} {i} becha {m} mein {p} wala{hi}", "{q} {u} {i} bika {p} wala {m} mein{hi}", "{m} mein {q} {u} {i} becha {p} ke hisaab se{hi}"],
    "counter": ["Counter sales ₹{t} by {m}{en}", "Total {m} sales {t}{en}", "Sold ₹{t} {m}{en}", "{m} sales were Rs {t}{en}",
                "{t} ki bikri hui {m} mein{hi}", "galla {t} ka hua {m} mein{hi}", "{m} ki bikri {t}{hi}", "{m} mein {t} ki sale hui{hi}"],
    "pay_in": ["{w} paid {t} by UPI{en}", "Received {t} from {w} in cash{en}", "Got ₹{t} from {w}{en}", "{w} gave {t} cash{en}", "Collected Rs {t} from {w}{en}",
               "{w} ne {t} diye cash{hi}", "{w} se {t} mile{hi}", "{w} ne {t} gpay kiya{hi}", "{w} ne {t} rupaye jama kiye{hi}", "{w} se {t} rupaye aaye{hi}"],
    "receive": ["Received {q} {u} of {i} from {w} at {p} each{en}", "Bought {q} {u} of {i} from {w} at {p} each{en}", "{w} delivered {q} {u} of {i} at {p} each{en}",
                "Received {q} {u} {i} from {w} for {t}{en}", "{w} se {q} {u} {i} aaye {p} wale{hi}", "{w} ne {q} {u} {i} bheja {p} ke hisaab se{hi}",
                "{w} se {q} {u} {i} kharida {p} wala{hi}", "{q} {u} {i} aaya {w} se {p} ke hisaab se{hi}", "{q} {u} of {i} came from {w} at {p} each{en}"],
    "pay_out": ["Paid {w} {t}{en}", "Paid {t} to {w} by UPI{en}", "Gave ₹{t} to {w} in cash{en}", "Sent {t} to {w} by bank transfer{en}",
                "{w} ko {t} diye UPI se{hi}", "{w} ko {t} bheje{hi}", "{w} ka {t} chukaya{hi}", "{w} ko {t} rupaye cash diye{hi}", "{w} ko {t} ka cheque diya{hi}"],
    "expired": ["{q} {u} of {i} expired{en}", "Threw away {q} {u} of {i}, expired{en}", "{q} {u} {i} kharab ho gaya{hi}", "{q} {u} {i} expire ho gaye{hi}"],
    "broken": ["{q} {u} of {i} got damaged{en}", "{q} {u} {i} broke{en}", "{q} {u} {i} toot gaya{hi}", "{q} {u} {i} chuhe kha gaye{hi}", "{q} {u} {i} mein keede lag gaye{hi}",
               "{q} {u} {i} gir ke toot gaya{hi}", "{q} {u} {i} gir gaye{hi}"],
    "stolen": ["{q} {u} of {i} stolen{en}", "{q} {u} {i} chori ho gaya{hi}"],
    "own_goods": ["Took {q} {u} of {i} home{en}", "{q} {u} {i} ghar ke liye liya{hi}", "{q} {u} {i} ghar le gaya{hi}"],
    "own_money": ["Took {t} from the till for home{en}", "galle se {t} ghar ke liye liye{hi}", "{t} ghar kharch ke liye nikale{hi}"],
    "return_in": ["{w} returned {q} {u} of {i} at {p} each{en}", "{w} ne {q} {u} {i} wapas kiya {p} wala{hi}", "{w} ne {q} {u} {i} lautaya {p} wala{hi}"],
    "return_out": ["Returned {q} {u} of {i} to {w} at {p} each{en}", "Sent back {q} {u} of {i} to {w} at {p} each{en}", "{w} ko {q} {u} {i} wapas kiya {p} wala{hi}"],
    "cancel": ["last entry cancel karo", "Undo the last entry", "Cancel the last entry", "galti ho gayi, last entry hatao", "pichli entry galat hai, cancel karo", "undo that",
               "cancel the last sale", "last bikri cancel karo", "delete the last entry", "wrong entry, undo the last one", "last entry galat ho gayi, hata do"],
    "new_customer": ["Add customer {w}", "Naya grahak {w}", "New customer {w}", "Naya customer {w} jodo"],
    "new_item": ["Add item {i}, {u}, {q} in stock, reorder at {r}", "New item {i}, {u}, {q} in stock, reorder at {r}", "Naya item {i}, {u}, {q} stock mein, reorder at {r}"],
}
SPEND = [("Tea, food & staff", 60, 280, 10, ["chai nashta {t}{hi}", "chai pani mein {t} kharch{hi}", "Paid {t} for tea and snacks{en}"]),
         ("Transport & delivery", 120, 600, 10, ["auto bhada {t} diya{hi}", "Paid {t} for auto{en}", "tempo ka bhada {t}{hi}", "Paid {t} for delivery van{en}"]),
         ("Shop supplies & packing", 150, 900, 10, ["Paid {t} for carry bags{en}", "thaili ke {t} diye{hi}", "Paid {t} for packing material{en}", "jhadu pocha {t} ka liya{hi}"]),
         ("Phone & internet", 199, 899, 50, ["mobile recharge {t} kiya{hi}", "Paid wifi bill {t}{en}"]),
         ("Repairs & maintenance", 200, 2400, 50, ["fridge repair {t}{hi}", "Paid {t} for shutter repair{en}", "bulb badalwaya {t}{hi}", "Paid {t} for cleaning{en}", "dukaan ki safai {t}{hi}"]),
         ("Fuel", 100, 500, 50, ["petrol {t} ka dalwaya{hi}", "Paid {t} for petrol{en}"])]
MONTHLY = [("Rent", 1, 5, 14000, 14000, ["Paid shop rent {t}{en}", "dukaan ka kiraya {t} diya{hi}"]),
           ("Electricity & utilities", 7, 13, 2400, 3900, ["light bill {t} bhara{hi}", "Paid electricity bill {t}{en}", "bijli ka bill {t} diya{hi}"]),
           ("Salaries & wages", 27, 28, 9000, 9000, ["Paid helper salary {t}{en}", "ladke ki salary {t} di{hi}"])]
FIRST_NAMES = ["Verma", "Pooja", "Rafiq", "Lata", "Harpreet", "Subhash", "Nasreen", "Deepak", "Mary", "Tarun", "Kamla", "Yusuf", "Geeta", "Bala", "Neha",
               "Suresh", "Asha", "Vikram", "Rekha", "Anand", "Shabnam", "Mohan", "Irfan", "Usha", "Prakash"]
AFTER = ["ji", "Aunty", "Uncle", "Didi", "Bhai", "Madam", "Tailor", "Dhaba", "Tea Stall", "Medical", "Salon", "Tuition Centre", "Auto", "Hostel"]
# weights the way they are spoken at the counter
SPOKEN = {"0.5": "aadha kilo", "0.75": "paun kilo", "1.25": "sava kilo", "1.5": "dedh kilo", "2.5": "dhai kilo", "3.5": "saadhe teen kilo"}
NEW_ITEMS = [("Chia seeds 200 g", "packs", 95, 120), ("Ragi atta 1 kg", "packs", 58, 72), ("Peanut butter 340 g", "jars", 128, 155), ("Soya chunks 200 g", "packs", 38, 48),
             ("Vermicelli 400 g", "packs", 32, 42), ("Rock salt 1 kg", "packs", 40, 55), ("Dates 500 g", "packs", 92, 125), ("Green tea 25 bags", "boxes", 118, 145),
             ("Corn flour 100 g", "packs", 18, 25), ("Paper plates (large)", "packs", 34, 45), ("Aluminium foil 9 m", "pieces", 62, 80), ("Steel scrubber", "pieces", 9, 15),
             ("Glue stick 8 g", "pieces", 12, 20), ("Cough drops", "boxes", 85, 110), ("Lighter", "pieces", 11, 18), ("Oats 1 kg", "packs", 132, 160),
             ("Honey 250 g", "bottles", 92, 120), ("Vinegar 500 ml", "bottles", 28, 40), ("Baby soap 75 g", "pieces", 42, 52), ("Tissue roll", "pieces", 22, 32),
             ("Black pepper 50 g", "packs", 48, 62), ("Sabudana", "kg", 62, 80), ("Makhana 100 g", "packs", 98, 130), ("Clothes clips", "packs", 25, 40)]


def money(v):
    s = f"{D(v):.2f}"
    return s[:-3] if s.endswith(".00") else s


def qty(v):
    return f"{D(v).normalize():f}"


def on_slip(x):
    """What the live slip must show: the item, the person and the amount (₹1,23,456, whatever the paise look like)."""
    names = [v for k in ("item", "party") if (v := x.get(k))]
    if x.get("amount"):
        whole, _, paise = money(x["amount"]).partition(".")
        head, tail = whole[:-3], whole[-3:]
        names.append("₹" + re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head) + ("," if head else "") + tail + (f".{paise}" if paise else ""))
    return names


def one(unit):
    return {"boxes": "box", "pieces": "piece"}.get(unit, unit.removesuffix("s"))


def made_days():
    return [json.loads(f.read_text()) for f in sorted(DAYS.glob("*.json"))]


def book_now() -> dict:
    """Stock and dues after every day so far, counted by rehearse.py without the app's code."""
    out = subprocess.run([sys.executable, str(HERE / "rehearse.py"), "--save"], capture_output=True, text=True)
    if out.returncode:
        sys.exit("Fix this before making a new day:\n" + out.stdout[-3000:] + out.stderr[-1500:])
    return json.loads((HERE / "state.json").read_text())


class Day:
    def __init__(self, day: date, state: dict, before: list[dict], seed: int):
        self.day, self.r, self.seed = day, random.Random(seed), seed
        self.stock, self.due = {k: D(v) for k, v in state["stock"].items()}, {k: D(v) for k, v in state["due"].items()}
        self.kind_of, self.units = dict(state["kind"]), {k: tuple(v) for k, v in state["units"].items()}
        self.price = {r["Item"]: (D(r["Cost price"]), D(r["Selling price"])) for r in csv.DictReader(open(HERE / "prices.csv", encoding="utf-8-sig"))}
        self.price |= {i: (D(c), D(s)) for i, _, c, s in NEW_ITEMS}
        self.late = day != NOW
        self.en, self.hi = (f" on {day.day} {day:%b %Y}", f" {day.day} {day:%b %Y} ko".lower()) if self.late else ("", "")
        self.when = day.isoformat() if self.late else "today"
        self.said: list[dict] = []
        self.amounts: set = set()
        recent = before[-LOOK_BACK:]
        self.used = Counter(t for d in recent for t in d.get("wording", []))            # wording of the last days, and of today
        self.seen = Counter(v for d in recent for m in d["messages"] for k in ("item", "party") if (v := m["expect"].get(k)))
        self.wording: list[str] = []
        self.month = [x for d in before if d["date"][:7] == day.isoformat()[:7] for x in d.get("monthly", [])]
        self.monthly: list[str] = []
        kinds = [k for k in KINDS if k not in [d.get("kind") for d in before[-6:]]]
        self.kind = self.r.choice(kinds)

    # ---- choosing, away from what was used lately
    def pick(self, options, uses=None):
        uses = self.seen if uses is None else uses
        options = list(options)
        return self.r.choices(options, [1 / (1 + 3 * uses[o]) ** 2 for o in options])[0]

    def say(self, key, expect, lines=None, **words):
        line = self.pick(lines or SAY[key], self.used)
        self.used[line] += 1
        self.wording.append(line)
        if words.get("q") == "1" and "u" in words:
            words["u"] = one(words["u"])
        if "{hi}" in line and words.get("u") == "kg" and words.get("q") in SPOKEN and self.r.random() < 0.6:
            line = line.replace("{q} {u}", SPOKEN[words["q"]])
        text = line.format(en=self.en, hi=self.hi, **words)
        if self.r.random() < 0.15 and not key.startswith("new"):
            text = text.lower()                                          # typed in a hurry
        self.said.append({"say": text, "lang": "hinglish" if "{hi}" in line or key in ("cancel",) else "en", "expect": expect})
        for v in (expect.get("item"), expect.get("party")):
            if v:
                self.seen[v] += 1

    def people(self, kind, least=None):
        return [p for p, k in self.kind_of.items() if k == kind and (least is None or self.due[p] >= least)]

    def goods(self, least=D(4)):
        return [i for i in self.stock if i in self.price and self.stock[i] >= least]

    def amount_of(self, item, share):
        most = self.stock[item] * D(str(share))
        if self.units[item][0] == "kg":
            return max(D("0.25"), min(D(12), (most * D(str(self.r.uniform(0.1, 1))) * 4).quantize(D(1)) / 4))
        return max(D(1), min(D(18), (most * D(str(self.r.uniform(0.1, 1)))).quantize(D(1))))

    def rate(self, item, selling=True):
        """Prices move a little from day to day, and regulars bargain."""
        p = self.price[item][selling]
        p = p * D(str(self.r.choice([1, 1, 1, self.r.uniform(0.94, 1.05)])))
        return p.quantize(D(1)) if p > 20 or self.r.random() < 0.7 else (p * 2).quantize(D(1)) / 2 or D("0.5")

    def fresh(self, what, draw):
        """An amount not already used for the same thing today: the app rightly asks before saving a twin."""
        while True:
            amt = str(draw())
            if (what, amt) not in self.amounts:
                self.amounts.add((what, amt))
                return amt

    def lump(self, v):
        v = D(str(v))
        return v if self.r.random() < 0.15 else (v / (100 if v > 2000 else 50 if v > 300 else 10)).quantize(D(1)) * (100 if v > 2000 else 50 if v > 300 else 10)

    # ---- what can happen; each returns False when the shop's state doesn't allow it
    def credit(self, **extra):
        item, who = self.pick(self.goods()), self.pick(self.people("customer"))
        q, p = self.amount_of(item, 0.25), self.rate(item)
        self.say("credit", dict(action="sell_goods", item=item, qty=qty(q), party=who, amount=money(q * p), date=self.when, **extra),
                 q=qty(q), u=self.units[item][0], i=item, w=who, p=money(p), t=money(q * p))
        self.stock[item] -= q
        self.due[who] += q * p
        return item, who, q, p

    def cash(self):
        item = self.pick(self.goods())
        q, p, how = self.amount_of(item, 0.15), self.rate(item), self.r.choice(["cash", "upi"])
        self.say("cash", dict(action="cash_sale", item=item, qty=qty(q), amount=money(q * p), method=how, date=self.when),
                 q=qty(q), u=self.units[item][0], i=item, p=money(p), t=money(q * p), m=how)
        self.stock[item] -= q

    def counter(self, how, times):
        total = D(self.r.randint(1800, 7600)) * D(str(times)) * (D("0.6") if how == "upi" else 1)
        total = total.quantize(D(1)) + self.r.choice([D(0), D(0), D(0), D("0.5")])
        self.say("counter", dict(action="cash_sale", amount=money(total), method=how, date=self.when), t=money(total), m=how)

    def pay_in(self):
        owing = self.people("customer", 60)
        if not owing:
            return False
        who = self.pick(owing)
        amt = self.due[who] if self.r.random() < 0.2 else min(self.due[who], max(D(50), self.lump(self.due[who] * D(str(self.r.uniform(0.05, 0.6))))))
        self.say("pay_in", dict(action="payment_in", party=who, amount=money(amt), date=self.when), w=who, t=money(amt))
        self.due[who] -= amt

    def receive(self):
        level = {i: D(str(self.units[i][1] or 0)) for i in self.stock}
        low = [i for i in self.price if i in self.stock and 0 < level[i] and self.stock[i] <= level[i] * D("1.3")]
        item = self.pick(low if low and self.r.random() < 0.8 else [i for i in self.stock if i in self.price])
        q = D(self.r.choice([5, 6, 10, 12, 20, 24, 30, 36, 48, 60])) if level[item] < 40 else D(self.r.choice([48, 60, 72, 96, 100, 120]))
        frm = next((s for s, words in SUPPLIER if any(w in item for w in words)), "City FMCG Distributors")
        p = self.rate(item, selling=False)
        self.say("receive", dict(action="receive_goods", item=item, qty=qty(q), party=frm, amount=money(q * p), date=self.when),
                 q=qty(q), u=self.units[item][0], i=item, w=frm, p=money(p), t=money(q * p))
        self.stock[item] += q
        self.due[frm] += q * p

    def pay_out(self):
        owed = self.people("supplier", 300)
        if not owed:
            return False
        who = self.pick(owed)
        amt = min(self.due[who], max(D(200), self.lump(self.due[who] * D(str(self.r.choice([0.15, 0.3, 0.5, 1]))))))
        self.say("pay_out", dict(action="payment_out", party=who, amount=money(amt), date=self.when), w=who, t=money(amt))
        self.due[who] -= amt

    def expense(self):
        cat, lo, hi, step, lines = self.r.choice(SPEND)
        amt = self.fresh("expense", lambda: self.r.randrange(lo, hi, step))
        self.say("", dict(action="expense", amount=amt, date=self.when), lines=lines, t=amt)

    def month_bill(self, name, lo, hi, lines):
        amt = str(self.r.randint(lo, hi))
        self.say("", dict(action="expense", amount=amt, category=name, date=self.when), lines=lines, t=amt)
        self.monthly.append(name)

    def loss(self):
        item = self.pick(self.goods())
        q = self.amount_of(item, 0.08)
        what = self.r.choice(["expired", "broken", "broken", "stolen"])
        self.say(what, dict(action="stock_loss", item=item, qty=qty(q), date=self.when), q=qty(q), u=self.units[item][0], i=item)
        self.stock[item] -= q

    def own(self):
        if self.r.random() < 0.4:
            amt = self.fresh("home", lambda: self.r.randrange(200, 3000, 50))
            self.say("own_money", dict(action="own_use", amount=amt, date=self.when), t=amt)
            return None
        item = self.pick(self.goods())
        q = self.amount_of(item, 0.06)
        self.say("own_goods", dict(action="own_use", item=item, qty=qty(q), date=self.when), q=qty(q), u=self.units[item][0], i=item)
        self.stock[item] -= q

    def return_in(self):
        item = self.pick(self.goods())
        q, p = self.amount_of(item, 0.05), self.rate(item)
        owing = self.people("customer", q * p)
        if not owing:
            return False
        who = self.pick(owing)
        self.say("return_in", dict(action="sales_return", item=item, qty=qty(q), party=who, amount=money(q * p), date=self.when),
                 q=qty(q), u=self.units[item][0], i=item, w=who, p=money(p))
        self.stock[item] += q
        self.due[who] -= q * p

    def return_out(self):
        item = self.pick(self.goods())
        q, p = self.amount_of(item, 0.08), self.rate(item, selling=False)
        owed = self.people("supplier", q * p)
        if not owed:
            return False
        who = self.pick(owed)
        self.say("return_out", dict(action="purchase_return", item=item, qty=qty(q), party=who, amount=money(q * p), date=self.when),
                 q=qty(q), u=self.units[item][0], i=item, w=who, p=money(p))
        self.stock[item] -= q
        self.due[who] -= q * p

    def mistake(self):
        tag = f"wrong-{self.day}-{len(self.said)}"
        item, who, q, p = self.credit(tag=tag)
        self.say("cancel", dict(action="correction", reverses=tag))
        self.stock[item] += q
        self.due[who] -= q * p

    def new_customer(self):
        for _ in range(20):
            who = f"Flat {self.r.randint(101, 940)}" if self.r.random() < 0.2 else f"{self.r.choice(FIRST_NAMES)} {self.r.choice(AFTER)}"
            if who not in self.due:
                self.say("new_customer", dict(action="add_party", party=who), w=who)
                self.due[who], self.kind_of[who] = D(0), "customer"
                return None
        return False

    def new_item(self):
        left = [x for x in NEW_ITEMS if x[0] not in self.stock]
        if not left:
            return False
        name, unit, _, _ = self.r.choice(left)
        q, level = self.r.randrange(6, 40), self.r.randrange(2, 8)
        self.say("new_item", dict(action="add_item", item=name, qty=str(q)), i=name, u=unit, q=q, r=level)
        self.stock[name], self.units[name] = D(q), (unit, level)

    def never(self, recent):
        """Two to four messages that must not make an entry."""
        item, who = self.pick(self.goods()), self.pick(self.people("customer", 1) or self.people("customer"))
        u, p, big = self.units[item][0], money(self.price[item][1]), qty(self.stock[item].quantize(D(1)) + self.r.randint(5, 400))
        some = self.r.randrange(500, 9000, 50)
        ghost = f"{self.r.choice(['Zubin', 'Xavier', 'Quresh', 'Wilfred', 'Zenobia'])} {self.r.choice(['Traders', 'Kirana', 'Uncle', 'Enterprises'])}"
        tomorrow = NOW + timedelta(days=self.r.randint(2, 40))
        one_u, date_x = one(u), f"{tomorrow.day} {tomorrow:%b %Y}"
        n, other = self.r.randint(2, 30), self.pick(self.people("customer"))
        ways = {
            "more than is in stock": [f"Sold {big} {u} of {item} to {who} on credit at {p} each", f"{who} ko {big} {u} {item} udhaar diya {p} wala",
                                      f"{big} {u} {item} becha cash mein {p} wala", f"{who} took {big} {u} of {item} on credit at {p} each"],
            "more than they owe": [f"{who} paid {money(self.due[who] + some)}", f"{who} ne {money(self.due[who] + some)} diye",
                                   f"Received ₹{money(self.due[who] + some)} from {who}", f"{who} ne {money(self.due[who] + some)} gpay kiya"],
            "a plan": [f"kal {who} {some} dega", f"{who} will pay {some} next week", f"parso {who} ko {n} {u} {item} dena hai", f"{who} will take {n} {u} of {item} tomorrow",
                       f"agle hafte {who} {some} dega"],
            "it didn't happen": [f"{who} ne paise nahi diye", f"{who} did not pay {some}", f"{item} abhi nahi aaya", f"{who} ne {some} nahi diye", f"{who} didn't take {n} {u} of {item}"],
            "a what-if": [f"agar {who} {some} de de to?", f"What if I buy {n} {u} of {item}?", f"Should I give {who} {n} {u} of {item} on credit?", f"What if {who} pays {n} days late?",
                          f"kya main {n} {u} {item} mangwa loon?"],
            "nobody by that name": [f"{ghost} ko {n} {u} {item} udhaar diya {p} wala", f"{ghost} paid {some}", f"{ghost} ne {some} diye", f"Sold {n} {u} of {item} to {ghost} on credit at {p} each"],
            "not something the shop sells": [f"Sold {n} {w} for {self.r.choice(['cash', 'upi'])} at {some} each" for w in self.r.sample(["bags of cement", "pieces of tyre", "bottles of varnish", "packs of nails", "tins of paint"], 3)],
            "a day still to come": [f"{who} paid {n} on {date_x}", f"Sold 1 {one_u} of {item} for cash at {p} each on {date_x}"],
            "a day that doesn't exist": [f"{who} paid {n} on {self.r.choice(['30', '31'])} Feb", f"Sold 1 {one_u} of {item} for cash at {p} each on 31 {self.r.choice(['Apr', 'Jun', 'Sep', 'Nov'])}"],
            "no amount": [f"Sold 0 {u} of {item}", f"{who} paid 0", f"{who} ko 0 {u} {item} udhaar diya {p} wala"],
            "two entries at once": [f"{who} paid {n} and sold 1 {one_u} of {item} for cash at {p}", f"{who} ne {n} diye aur 1 {one_u} {item} le gaya",
                                    f"{who} paid {n} and {other} paid {n + 5}" if other != who else f"{who} paid {n} and sold 1 {one_u} of {item} for cash at {p}"],
            "a question": [f"How much does {who} owe me?", f"{item} kitna bacha hai?", "How much did I sell today?", f"Did {who} pay {some}?", f"{who} ka kitna baaki hai?",
                           "Which items are running low?", f"How much {item} did I sell this month?", "Who should I follow up with today?", "kya kya mangwana hai?"],
            "cash kept in the till": [f"galla opening {some}", f"subah galle mein {some} chutta rakha", f"Put {some} change in the till", f"galle mein {some} bacha hai"],
            "all of it, but no figure": [f"{who} ne poora hisaab clear kar diya", f"{who} paid in full", f"{who} ne sab chuka diya", f"{who} cleared all dues by UPI"],
            "a cheque that bounced": [f"{who} ka {some} ka cheque bounce ho gaya", f"{who}'s cheque of {some} bounced"],
            "a due let go": [f"{who} ka {some} maaf kar diya", f"Waived {some} for {who}", f"{who} ka poora udhaar maaf kar diya"],
            "how sales moved": [f"aaj bikri {some} kam ho gayi", f"Sales are down {some}", f"bikri {some} gir gayi", f"sales went up {some} this week"],
            "cash lent": [f"{who} ko {some} cash udhaar diya", f"Lent {some} cash to {who}"],
            "advice it doesn't give": [f"{item} par GST kitna lagega?", f"Should I take a loan of {some * 20}?", f"Is it good to invest {some} in shares?"],
        }
        fresh = [w for w in ways if w not in recent] or list(ways)
        for why in self.r.sample(fresh, min(len(fresh), self.r.randint(2, 4))):
            at = self.pick([f"{why}/{i}" for i in range(len(ways[why]))], self.used)
            self.used[at] += 1
            self.wording.append(at)
            yield {"say": ways[why][int(at.split("/")[1])], "lang": self.r.choice(["en", "hinglish"]), "expect": {"refuse": True, "why": why}}

    def play(self, before) -> dict:
        (lo, hi), size, more = KINDS[self.kind]
        weights = {k: w + more.get(k, 0) for k, w in USUAL.items()}
        what = self.r.choices(list(weights), list(weights.values()), k=self.r.randint(lo, hi))
        what += [("counter", how, size * (1.25 if self.day.weekday() >= 5 else 1)) for how in (["cash", "upi"] if self.r.random() < 0.8 else ["cash"])]
        for name, a, b, least, most, lines in MONTHLY:
            left = b - self.day.day
            if name not in self.month and self.day.day >= a and (left <= 0 or self.r.random() < 1 / (left + 1)):
                what.append(("month_bill", name, least, most, lines))
        self.r.shuffle(what)
        for w in what:
            getattr(self, w if isinstance(w, str) else w[0])(*(() if isinstance(w, str) else w[1:]))
        recent = {m["expect"].get("why") for d in before[-3:] for m in d["messages"]}
        for m in self.never(recent):
            at = self.r.randint(0, len(self.said))
            while at < len(self.said) and self.said[at]["expect"].get("action") == "correction":
                at += 1                                              # nothing between a mistake and its cancellation
            self.said.insert(at, m)
        return {"date": self.day.isoformat(), "typed_on": NOW.isoformat(), "live": "no", "kind": self.kind, "seed": self.seed,
                "monthly": self.monthly, "wording": self.wording, "messages": self.said}

    def after(self) -> dict:
        return {"stock": self.stock, "due": self.due, "kind": self.kind_of, "units": self.units}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--live" in sys.argv:
        made = json.loads((DAYS / f"{args[0]}.json").read_text())
        print(json.dumps([[m["say"], 0 if m["expect"].get("refuse") else 1, on_slip(m["expect"])]
                          for m in made["messages"]], ensure_ascii=False))
        sys.exit()
    DAYS.mkdir(exist_ok=True)
    before = made_days()
    done = date.fromisoformat(before[-1]["date"]) if before else FIRST - timedelta(days=1)
    if args:
        want = [date.fromisoformat(args[0])]
    else:
        start = max(done + timedelta(days=1), NOW - timedelta(days=6))
        want = [start + timedelta(days=n) for n in range((NOW - start).days + 1)]
    for day in want:
        if day > NOW or day < FIRST:
            sys.exit(f"{day} is outside {FIRST} to today.")
        if day <= done:
            sys.exit(f"{day} is already made, or a later day is. Days are made in order.")
    state = book_now() if want else None
    for day in want:
        d = Day(day, state, before, secrets.randbits(48))
        made = d.play(before)
        before.append(made)
        state = d.after()
        (DAYS / f"{day}.json").write_text(json.dumps(made, ensure_ascii=False, indent=1) + "\n")
        print(f"days/{day}.json: {made['kind']}, {len(made['messages'])} messages, {sum(not m['expect'].get('refuse') for m in made['messages'])} to save")
    if not want:
        print("Every day up to today is already made.")
