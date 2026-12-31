"""Plays the demo shop through the app's own API, in memory, and checks every step against what entries.json expects.

    python demo/general-store/rehearse.py [-v] [--save]

Plays entries.json (typed on 1 Jan 2027), then every day in days/ in order, each with the clock set to the day it was
typed on. After each day it also asks the app that day's sales and expenses and checks the answer.
--save writes book.json (the book) and state.json (stock and dues counted by hand) for the other scripts.

Totals are worked out here from entries.json and the CSV files, not with the app's code. Nothing is stored anywhere.
"""
import base64
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
os.environ.setdefault("LEDGER_SECRET", "rehearsal-only-rehearsal-only-rehearsal")
from fastapi.testclient import TestClient  # noqa: E402

from app import clock  # noqa: E402
from app.api.main import create_app  # noqa: E402

TODAY = "2027-01-01"          # the day entries.json was typed into the live shop


class Clock(datetime):
    """The app reads today's date through app.clock: here it is the day being played."""
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(TODAY + "T12:00:00").replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))


clock.datetime = Clock
api = TestClient(create_app())
bad: list[str] = []


def post(path, body):
    r = api.post(path, json=body)
    if r.status_code != 200:
        return {"error": r.json().get("detail", r.text), "status": r.status_code}
    return r.json()


def rows(name):
    return list(csv.DictReader(open(HERE / name, encoding="utf-8-sig")))


book = {"business": "Apna General Store (demo)", "items": [], "parties": [], "movements": [], "invoices": [], "payments": [], "log": []}
for f in ("items.csv", "people.csv"):
    p = post("/api/import/preview", {"filename": f, "content_b64": base64.b64encode((HERE / f).read_bytes()).decode(), "book": book})
    book = post("/api/ledger/confirm", {"book": book, "pending": p["pending"]})["book"]

# ---- the independent count
stock = {r["Item"]: D(r["Stock"]) for r in rows("items.csv")}
due = {r["Name"]: D(r["Old dues"]) for r in rows("people.csv")}
kind = {r["Name"]: r["Type"] for r in rows("people.csv")}
spent, sold = defaultdict(D), defaultdict(D)       # by day
done: dict[str, tuple] = {}


def apply(x, sign=1):
    a, q, amt = x["action"], D(x.get("qty") or 0) * sign, D(x.get("amount") or 0) * sign
    if x.get("item") and a != "add_item":
        up = a in ("receive_goods", "sales_return")
        stock[x["item"]] += q if up else -q
    if a in ("sell_goods", "receive_goods"):
        due[x["party"]] += amt
    if a in ("payment_in", "payment_out", "sales_return", "purchase_return"):
        due[x["party"]] -= amt
    day = TODAY if x.get("date") == "today" else x.get("date")
    if a in ("sell_goods", "cash_sale"):
        sold[day] += amt
    if a == "expense":
        spent[day] += amt


def rupees(v):
    """12345.5 -> ₹12,345.50, with Indian commas."""
    whole, paise = f"{v:.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    while len(head) > 2:
        head, tail = head[:-2], head[-2:] + "," + tail
    return f"₹{head + ',' if head else ''}{tail}.{paise}"


def check_day(day):
    """The app's own answer for the day must be the figures added up here."""
    d = datetime.fromisoformat(day)
    for word, ask, total in (("Sales", "sell", sold[day]), ("Expenses", "spend", spent[day])):
        say = f"How much did I {ask} on {d.day} {d:%b %Y}?"
        text = post("/api/chat", {"message": say, "book": book, "statements": [], "free_only": True}).get("reply", "")
        line = next((x for x in text.splitlines() if x.startswith(word + " ") and "after returns" not in x), "")
        if total and rupees(total) not in line:
            bad.append(f"{day} {word}: by hand {rupees(total)}, app said: {text[:160]!r}")
    print(f"{day}: sales {rupees(sold[day])}, expenses {rupees(spent[day])}")


typed = [("2027-01-01", None, e) for e in json.loads((HERE / "entries.json").read_text())]
for f in sorted((HERE / "days").glob("*.json")):
    one = json.loads(f.read_text())
    typed += [(one["typed_on"], one["date"], e) for e in one["messages"]]

last = None
for n, (TODAY, day, e) in enumerate(typed, 1):
    if last and day != last:
        check_day(last)
    last = day
    x = e["expect"]
    r = post("/api/chat", {"message": e["say"], "book": book, "statements": [], "lang": e["lang"], "free_only": True})
    p = r.get("pending")
    got = (p["action"], p["data"]) if p else None
    say = f"{n:3} {e['say']}"
    if x.get("refuse"):
        if p:
            bad.append(f"{say}\n     made an entry it shouldn't: {p['lines']}")
        elif "-v" in sys.argv:
            print(say, "\n     ->", r.get("reply", r)[:150].replace("\n", " "))
        continue
    why = None
    if not p:
        why = "no entry: " + str(r.get("reply", r))[:200].replace("\n", " ")
    elif p["action"] != x["action"]:
        why = f"made {p['action']}: {p['lines']}"
    else:
        d = p["data"]
        name = next((i["name"] for i in book["items"] if i["sku"] == d.get("sku")), d.get("name"))
        amount = d.get("amount") or d.get("total") or (str(D(d["rate"]) * D(d["qty"])) if d.get("rate") else None)
        want = {"item": (x.get("item"), name), "party": (x.get("party"), d.get("party") or d.get("name")), "qty": (x.get("qty"), d.get("qty")),
                "amount": (x.get("amount"), amount), "date": (TODAY if x.get("date") == "today" else x.get("date"), d.get("date")),
                "method": (x.get("method"), d.get("method")), "category": (x.get("category"), d.get("category"))}
        diff = [f"{k}: wanted {a}, got {b}" for k, (a, b) in want.items()
                if a is not None and not (a == b or (k in ("qty", "amount") and b is not None and D(a) == D(b)))]
        why = "; ".join(diff) or None
    if why:
        bad.append(f"{say}\n     {why}")
        continue
    if x["action"] == "correction" and x["reverses"] not in done:
        bad.append(f"{say}\n     the entry it should cancel was never made")
        continue
    c = post("/api/ledger/confirm", {"book": book, "pending": p})
    if "error" in c:
        bad.append(f"{say}\n     not saved: {c['error']}")
        continue
    book = c["book"]
    if x["action"] == "correction":
        apply(done[x["reverses"]], -1)
    elif x["action"] == "add_item":
        stock[x["item"]] = D(x["qty"])
    elif x["action"] == "add_party":
        due[x["party"]], kind[x["party"]] = D(0), "customer"
    else:
        apply(x)
        done[x.get("tag", "")] = x

if last:
    check_day(last)
rec = post("/api/records", {"book": book, "statements": [], "min_balance": None})
for s in rec["stock"]:
    if D(s["quantity"].replace(",", "")) != stock[s["item"]]:
        bad.append(f"STOCK {s['item']}: app {s['quantity']}, by hand {stock[s['item']]}")
for p in rec["parties"]:
    if D(p["balance"]["value"]) != due[p["party"]]:
        bad.append(f"DUES {p['party']}: app {p['balance']['value']}, by hand {due[p['party']]}")
want_in = sum(v for k, v in due.items() if kind[k] == "customer")
want_out = sum(v for k, v in due.items() if kind[k] == "supplier")
print(f"{len(book['log'])} entries saved. By hand: to collect {want_in}, to pay {want_out}. "
      f"App: {rec['dues']['to_collect']['value']}, {rec['dues']['to_pay']['value']}")
if (D(rec["dues"]["to_collect"]["value"]), D(rec["dues"]["to_pay"]["value"])) != (want_in, want_out):
    bad.append("TOTAL dues differ")
print("\n".join(["", f"{len(bad)} differences:", *bad]) if bad else "Everything matches.")
if "--save" in sys.argv:
    (HERE / "book.json").write_text(json.dumps(book, ensure_ascii=False))
    units = {i["name"]: (i["unit"], i["reorder_level"]) for i in book["items"]}
    (HERE / "state.json").write_text(json.dumps({"stock": stock, "due": due, "kind": kind, "units": units}, default=str, ensure_ascii=False))
sys.exit(bool(bad))
