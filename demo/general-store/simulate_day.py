"""Makes up one trading day for the demo shop, from the stock and dues it really has.

    python demo/general-store/simulate_day.py                the days not made yet, up to today (at most the last 7)
    python demo/general-store/simulate_day.py 2027-01-05     that day only
    python demo/general-store/simulate_day.py --live 2027-01-05    the day as a list for live_driver.js

Each day goes to days/<date>.json with the exact result every message must give, so rehearse.py replays it for ever
after. A day is never made twice: the same messages were typed into the live shop. The same date always gives the
same day for the same book. A day made late gets its date written in each message, as a shopkeeper catching up would.
"""
import csv
import json
import random
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).parent
DAYS = HERE / "days"
FIRST = date(2027, 1, 2)                 # 1 Jan 2027 and before are in entries.json
NOW = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
SUPPLIER = [("Fresh Dairy Agency", ("Milk", "Curd", "Butter", "Eggs", "Bread", "Ghee")), ("National Beverages", ("Cold drink", "Drinking water")),
            ("Shree Ganesh Oil Depot", ("oil 1 L", "oil 15 L")), ("Annapurna Masala Co", ("powder 100 g", "Jeera", "Garam", "Elaichi", "Hing")),
            ("Raj Stationery & Novelties", ("Notebook", "Ball pen")), ("Om Pooja Bhandar", ("Agarbatti", "Camphor", "Candles", "Matchbox")),
            ("Mahavir Wholesale", ("Sugar", "Rice", "rice", "atta", "Maida", "Sooji", "Poha", "dal", "Rajma", "chana", "Jaggery", "Besan", "Salt"))]
WEIGHED = "kg"


def money(v):
    s = f"{D(v):.2f}"
    return s[:-3] if s.endswith(".00") else s


def make(day: date) -> dict:
    out = subprocess.run([sys.executable, str(HERE / "rehearse.py"), "--save"], capture_output=True, text=True)
    if out.returncode:
        sys.exit("Fix this before making a new day:\n" + out.stdout[-3000:] + out.stderr[-1500:])
    state = json.loads((HERE / "state.json").read_text())
    stock, due = {k: D(v) for k, v in state["stock"].items()}, {k: D(v) for k, v in state["due"].items()}
    price = {r["Item"]: (D(r["Cost price"]), D(r["Selling price"])) for r in csv.DictReader(open(HERE / "prices.csv", encoding="utf-8-sig"))}
    units, r = state["units"], random.Random(day.isoformat())
    buyers = [p for p, k in state["kind"].items() if k == "customer"]
    late = day != NOW
    en, hi = (f" on {day.day} {day:%b %Y}", f" {day.day} {day:%b %Y} ko".lower()) if late else ("", "")
    when = day.isoformat() if late else "today"
    said: list[dict] = []

    def add(english, hinglish, **expect):
        lang = r.choice(["en", "hinglish"]) if english and hinglish else "en" if english else "hinglish"
        said.append({"say": (english if lang == "en" else hinglish), "lang": lang, "expect": expect})

    def some(item, share=D("0.2")):
        """A believable amount to sell: never more than a fifth of what is there."""
        most = stock[item] * share
        if units[item][0] == WEIGHED:
            return D(r.randint(1, max(1, min(10, int(most) * 2)))) / 2
        return D(r.randint(1, max(1, min(12, int(most)))))

    # goods in: what is at or below its reorder level (a few a day, as a van brings them)
    low = [i for i in price if i in stock and stock[i] <= D(str(units[i][1] or 0)) and D(str(units[i][1] or 0)) > 0]
    for item in r.sample(low, min(len(low), r.randint(1, 3))):
        cost, q = price[item][0], D(int(D(str(units[item][1])) * 2) or 2)
        frm = next((s for s, words in SUPPLIER if any(w in item for w in words)), "City FMCG Distributors")
        u = units[item][0]
        add(f"Received {money(q)} {u} of {item} from {frm} at {money(cost)} each{en}", f"{frm} se {money(q)} {u} {item} aaye {money(cost)} wale{hi}",
            action="receive_goods", item=item, qty=money(q), party=frm, amount=money(cost * q), date=when)
        stock[item] += q
        due[frm] += cost * q

    # goods on credit
    good = [i for i in price if i in stock and stock[i] >= 5]
    for who, item in zip(r.sample(buyers, r.randint(3, 6)), r.sample(good, 6)):
        q, p, u = some(item), price[item][1], units[item][0]
        add(f"Sold {money(q)} {u} of {item} to {who} on credit at {money(p)} each{en}", f"{who} ko {money(q)} {u} {item} udhaar diya {money(p)} wala{hi}",
            action="sell_goods", item=item, qty=money(q), party=who, amount=money(q * p), date=when)
        stock[item] -= q
        due[who] += q * p

    # one item paid for on the spot, and the day's counter totals (busier at weekends)
    item = r.choice([i for i in good if stock[i] >= 5])
    q, p, u = some(item), price[item][1], units[item][0]
    how = r.choice(["cash", "upi"])
    add(f"Sold {money(q)} {u} of {item} for {how} at {money(p)} each{en}", None, action="cash_sale", item=item, qty=money(q), amount=money(q * p), method=how, date=when)
    stock[item] -= q
    busy = D("1.3") if day.weekday() >= 5 else D(1)
    for how in ("cash", "upi"):
        total = (D(r.randint(700, 1700)) * (5 if how == "cash" else 3) * busy).quantize(D("0.5") if r.random() < 0.2 else D(1))
        add(f"Counter sales ₹{money(total)} by {how}{en}", (f"{day.day} {day:%b %Y} ko {money(total)} ki bikri hui {how}" if late else f"aaj {money(total)} ki bikri hui {how}").lower() + (" mein" if how == "cash" else " se"),
            action="cash_sale", amount=money(total), method=how, date=when)

    # dues collected, and a supplier paid every third day
    owing = [p for p in buyers if due[p] >= 200]
    for who in r.sample(owing, min(len(owing), r.randint(1, 3))):
        amt = min(due[who], max(D(100), (due[who] * r.choice([D("0.1"), D("0.2"), D("0.4")]) / 50).quantize(D(1)) * 50))
        add(f"{who} paid {money(amt)} by UPI{en}", f"{who} ne {money(amt)} diye cash{hi}", action="payment_in", party=who, amount=money(amt), date=when)
        due[who] -= amt
    owed = [p for p, k in state["kind"].items() if k == "supplier" and due[p] >= 500]
    if owed and day.toordinal() % 3 == 0:
        who = r.choice(owed)
        amt = min(due[who], max(D(500), (due[who] / 3 / 100).quantize(D(1)) * 100))
        add(f"Paid {who} {money(amt)}{en}", f"{who} ko {money(amt)} diye UPI se{hi}", action="payment_out", party=who, amount=money(amt), date=when)
        due[who] -= amt

    # what the shop spends
    amt = r.randrange(80, 260, 10)
    add(None, f"chai nashta {amt}{hi}", action="expense", amount=str(amt), category="Tea, food & staff", date=when)
    if day.day == 2:
        add(f"Paid shop rent 14000{en}", None, action="expense", amount="14000", category="Rent", date=when)
    if day.day == 9:
        amt = r.randint(2600, 3600)
        add(None, f"light bill {amt} bhara{hi}", action="expense", amount=str(amt), category="Electricity & utilities", date=when)
    if (day + timedelta(days=1)).day == 1:
        add(f"Paid helper salary 9000{en}", None, action="expense", amount="9000", category="Salaries & wages", date=when)
    if day.weekday() in (1, 4):
        amt = r.randrange(150, 500, 50)
        add(None, f"auto bhada {amt} diya{hi}", action="expense", amount=str(amt), category="Transport & delivery", date=when)

    # something goes wrong most days: goods spoil, a sale is typed wrong and cancelled
    if day.weekday() in (2, 5) and stock["Bread (large)"] >= 2:
        add(f"2 pieces of Bread (large) expired{en}", None, action="stock_loss", item="Bread (large)", qty="2", date=when)
        stock["Bread (large)"] -= 2
    if day.toordinal() % 2 == 0:
        item, who = r.choice([i for i in good if stock[i] >= 5]), r.choice(buyers)
        p, u = price[item][1], units[item][0]
        add(f"Sold 3 {u} of {item} to {who} on credit at {money(p)} each{en}", None, action="sell_goods", item=item, qty="3", party=who, amount=money(3 * p), date=when,
            tag=f"wrong-{day}")
        add(None, "last entry cancel karo", action="correction", reverses=f"wrong-{day}")

    # and what must never be saved
    item, who = r.choice(good), r.choice(owing)
    more = money(stock[item].quantize(D(1)) + 25)
    add(f"Sold {more} {units[item][0]} of {item} to {who} on credit at {money(price[item][1])} each{en}", None, refuse=True, why="more than is in stock")
    add(f"{who} paid {money(due[who] + 500)}{en}", f"{who} ne {money(due[who] + 500)} diye{hi}", refuse=True, why="more than they owe")
    add(None, r.choice([f"kal {who} 2000 dega", f"{who} ne paise nahi diye", "agar 10 kg sugar le lun to?"]), refuse=True, why="a plan, a no or a what-if")
    return {"date": day.isoformat(), "typed_on": NOW.isoformat(), "live": "no", "messages": said}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--live" in sys.argv:
        one = json.loads((DAYS / f"{args[0]}.json").read_text())
        print(json.dumps([[m["say"], 0 if m["expect"].get("refuse") else 1, [v for k in ("item", "party") if (v := m["expect"].get(k))]]
                          for m in one["messages"]], ensure_ascii=False))
        sys.exit()
    DAYS.mkdir(exist_ok=True)
    made = sorted(date.fromisoformat(f.stem) for f in DAYS.glob("*.json"))
    if args:
        want = [date.fromisoformat(args[0])]
    else:
        start = max(made[-1] + timedelta(days=1) if made else FIRST, NOW - timedelta(days=6))
        want = [start + timedelta(days=n) for n in range((NOW - start).days + 1)]
    for day in want:
        if day > NOW or day < FIRST:
            sys.exit(f"{day} is outside {FIRST} to today.")
        if made and day <= made[-1]:
            sys.exit(f"{day} is already made, or a later day is. Days are made in order.")
        one = make(day)
        (DAYS / f"{day}.json").write_text(json.dumps(one, ensure_ascii=False, indent=1) + "\n")
        print(f"days/{day}.json: {len(one['messages'])} messages, {sum(not m['expect'].get('refuse') for m in one['messages'])} to save")
    if not want:
        print("Every day up to today is already made.")
