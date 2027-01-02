"""A fabric shop: what went wrong when one's stock report and sales file were tried (2 Jan 2027), one test for each.
The names and figures here are made up."""
import base64
import re
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L

STOCK = """sku,fabric_name,material,unit,opening_stock_m,purchased_in_month_m,sold_in_month_m,closing_stock_m,cost_price_per_m_inr,selling_price_per_m_inr,stock_value_at_cost_inr,reorder_level_m,supplier,rack_location
CL001,Mango Lawn,Cotton,metre,240,50,90,200,60,90,12000,80,Kaveri Mills,A-1
CL002,Chiffon,Synthetic,metre,100,0,50,50,110,175,5500,40,Kaveri Mills,A-2
CL003,Georgette,Synthetic,metre,80,0,40,40,120,190,4800,30,Noor Traders,A-3
CL004,Velvet,Synthetic,metre,60,0,50,10,220,350,2200,30,Noor Traders,B-1
CL005,Art Silk,Silk,metre,60,0,10,50,180,280,9000,20,Kaveri Mills,B-2
CL006,Raw Silk,Silk,metre,30,0,5,25,400,600,10000,10,Kaveri Mills,B-3
"""
SALES = """transaction_id,date,transaction_type,category,description,sku,quantity_m,party_customer_or_supplier,money_in_inr,money_out_inr,payment_mode,reference_invoice_or_voucher
T1,2026-12-01,Sale,Fabric sales,Sale of Chiffon,CL002,4,Anita Boutique,700,0,UPI,S-1
T2,2026-12-02,Sale,Fabric sales,Sale of Raw Silk,CL006,5,Anita Boutique,3000,0,Cash,S-2
T3,2026-12-03,Sale,Fabric sales,Sale of Chiffon,CL002,6,Walk-in Customer,1050,0,UPI,S-3
T4,2026-12-04,Purchase,Stock purchase,Purchase of Raw Silk,CL006,10,Raw Silk House,0,4000,Bank Transfer,P-1
T5,2026-12-05,Expense,Shop rent,Shop rent,,,Landlord,0,9000,Bank Transfer,V-1
T6,2026-12-06,Customer advance,Advance,Advance from Anita Boutique,,,Anita Boutique,2000,0,UPI,A-1
T7,2026-12-07,Refund,Sales return,Return of Chiffon,CL002,2,Walk-in Customer,0,350,Cash,R-1
T8,2026-12-08,Owner contribution,Capital,Owner added money,,,Owner,5000,0,Bank Transfer,C-1
T8,2026-12-08,Owner contribution,Capital,Owner added money,,,Owner,5000,0,Bank Transfer,C-1
T9,2026-12-09,Sale,Fabric sales,Sale of Velvet,CL004,1,Walk-in Customer,three fifty,0,Cash,S-4
"""
BANK = """Date,Description,Debit,Credit,Balance
01/12/2026,UPI QR SETTLEMENT,,1000.00,11000.00
05/12/2026,CASH DEPOSIT,,5000.00,16000.00
08/12/2026,NEFT KAVERI MILLS,2000.00,,14000.00
"""


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("LEDGER_SECRET", "x" * 48)
    mp.delenv("SUPABASE_DB_URL", raising=False)
    yield TestClient(create_app(provider_factory=lambda store: RulesProvider(ToolRunner(store)), hybrid=True))
    mp.undo()


def confirm(client, book, pending):
    r = client.post("/api/ledger/confirm", json={"book": book, "pending": pending})
    assert r.status_code == 200, r.text
    return r.json()["book"]


@pytest.fixture(scope="module")
def shop(client):
    empty = L.Book(business="Test Cloth").model_dump(mode="json")
    r = client.post("/api/import/preview", json={"filename": "stock.csv", "content_b64": base64.b64encode(STOCK.encode()).decode(), "book": empty})
    assert r.status_code == 200, r.text
    book = confirm(client, empty, r.json()["pending"])
    for who in ("Add customer Anita Boutique", "Add supplier Kaveri Mills"):
        book = confirm(client, book, ask(client, book, who)["pending"])
    return book


def ask(client, book, q, files=(), **k):
    r = client.post("/api/chat", json={"message": q, "book": book, "free_only": True, "statements": [{"name": n, "text": t} for n, t in files], "history": [], **k})
    assert r.status_code == 200, r.text
    return r.json()


def slip(client, book, q):
    out = ask(client, book, q)
    assert out["pending"], f"{q}: {out['reply']}"
    return out["pending"]


def item(book, name):
    return next(i for i in book["items"] if i["name"] == name)


def test_the_stock_file_goes_in_as_it_is(client, shop):
    v, b = item(shop, "Velvet"), L.Book.model_validate(shop)
    assert (D(str(v["cost"])), D(str(v["price"])), v["supplier"], v["place"]) == (220, 350, "Noor Traders", "B-1")
    assert L.stock_of(b, v["sku"]) == 10                        # the closing stock, not the opening 60


@pytest.mark.parametrize("say, qty, name, amount", [
    ("Sold 200 cm chiffon for 350 cash", 2, "Chiffon", 350),
    ("sold 4m chiffon 700 upi", 4, "Chiffon", 700),
    ("Sold half metre velvet for 175 cash", D("0.5"), "Velvet", 175),
    ("aadha metre velvet becha 175 cash", D("0.5"), "Velvet", 175),
    ("dhai metre chiffon becha 438 cash", D("2.5"), "Chiffon", 438),
    ("jorjet 2 metre becha 380 mein cash", 2, "Georgette", 380),
    ("shifon 2 metre becha 350 cash", 2, "Chiffon", 350),
    ("Sold 3 metres of CL005 for 840 cash", 3, "Art Silk", 840),
    ("7 metre mango lawn becha 630 mein upi", 7, "Mango Lawn", 630),
    ("chiffon 0.8 metre becha 140 cash", D("0.8"), "Chiffon", 140),
])
def test_lengths_codes_and_spellings(client, shop, say, qty, name, amount):
    was, now = L.Book.model_validate(shop), None
    now = L.Book.model_validate(confirm(client, shop, slip(client, shop, say)))
    sku = item(shop, name)["sku"]
    assert L.stock_of(was, sku) - L.stock_of(now, sku) == D(str(qty))
    assert sum(c.amount for c in now.cash_sales) == amount


@pytest.mark.parametrize("say, hint", [("5 gaj mango lawn becha 450 cash", "4.57 metre"), ("Sold 2 yards chiffon for 350 cash", "metre"), ("Sold 1 thaan velvet for 2700 cash", "How many metre is 1 thaan"),
                                       ("Sold 3 metre silk for 900 cash", "Art Silk or Raw Silk")])
def test_it_asks_and_never_counts_something_else_as_metres(client, shop, say, hint):
    out = ask(client, shop, say)
    assert out["pending"] is None and hint in out["reply"]


@pytest.mark.parametrize("say", ["Bought 20 metres Raw Silk from Kaveri Mills for 8000 paid by bank transfer on 6 Dec", "6 Dec ko Kaveri Mills se 20 metre Raw Silk aaya total 8000, bank transfer se diya"])
def test_a_purchase_already_paid(client, shop, say):
    out = ask(client, shop, say)
    assert out["pending"]["action"] == "receive_goods" and "unpaid" not in out["reply"] and len(out["then"]) == 1
    book = confirm(client, shop, out["pending"])
    pay = slip(client, book, out["then"][0]["say"])
    assert pay["action"] == "payment_out"
    b = L.Book.model_validate(confirm(client, book, pay))
    who = next(p for p in b.parties if p.name == "Kaveri Mills")
    assert L._owed(b, who) == 0 and L.stock_of(b, item(shop, "Raw Silk")["sku"]) == 45


@pytest.mark.parametrize("say", ["Anita Boutique gave 7500 advance by UPI", "Anita Boutique ne 7500 advance diya UPI se", "3 Dec ko Anita Boutique ne 7500 advance diya UPI se"])
def test_a_customer_pays_ahead(client, shop, say):
    book = confirm(client, shop, slip(client, shop, say))
    b = L.Book.model_validate(book)
    who = next(p for p in b.parties if p.name == "Anita Boutique")
    assert L.advance_held(b, who) == 7500
    b = L.Book.model_validate(confirm(client, book, slip(client, book, "Sold 10 metres Mango Lawn to Anita Boutique at 90 each on credit")))
    assert L.advance_held(b, who) == 6600 and L._owed(b, who) == 0


@pytest.mark.parametrize("say", ["I put 15000 of my own money into the shop by bank transfer", "maine apne 15000 dukaan mein daale"])
def test_the_owners_own_money_is_never_a_sale(client, shop, say):
    p = slip(client, shop, say)
    b = L.Book.model_validate(confirm(client, shop, p))
    assert p["action"] == "owner_in" and not b.cash_sales and b.adjustments[-1].kind == "owner_in" and b.adjustments[-1].amount == 15000


def test_staff_salary_with_a_day(client, shop):
    p = slip(client, shop, "8 Dec ko 24000 staff salary bank transfer se diya")
    assert p["action"] == "expense" and "₹24,000.00" in str(p["lines"]) and "08 Dec 2026" in str(p["lines"]) and "Salaries" in str(p["lines"])


@pytest.mark.parametrize("q, want", [
    ("What is my total stock value?", ["₹43,500.00"]), ("maal kitne ka hai", ["₹43,500.00"]),        # 12000+5500+4800+2200+9000+10000
    ("What is the cost price of Velvet?", ["₹220.00"]), ("velvet ka rate kya hai", ["₹350.00"]),
    ("Who supplies Chiffon?", ["Kaveri Mills"]), ("Where is Georgette kept?", ["A-3"]),
    ("Is Velvet below reorder level?", ["below its reorder level of 30"]), ("Is Chiffon below reorder level?", ["above its reorder level of 40"]),
    ("Which fabrics are running low?", ["1 fabric is", "Velvet"]), ("Which fabric has the best margin?", ["Raw Silk", "₹200.00"]),
    ("How much silk do I have in total?", ["75 metre"]),
])
def test_questions_about_the_stock(client, shop, q, want):
    got = ask(client, shop, q)["reply"]
    assert all(w in got for w in want), got


def test_stock_value_says_what_it_leaves_out(client, shop):
    more = confirm(client, shop, slip(client, shop, "Add item Net Fabric, unit metre, stock 20, reorder at 5"))
    got = ask(client, more, "What is my total stock value?")["reply"]
    assert "₹43,500.00" in got and "1 item has no cost price" in got


def test_gst_owed_is_not_answered_with_supplier_dues(client, shop):
    assert "CA" in ask(client, shop, "How much GST do I owe?")["reply"]


def test_a_sales_file_is_never_bank_money(client, shop):
    r = client.post("/api/statements/parse", files={"file": ("sales.csv", SALES.encode(), "text/csv")}).json()
    assert r["register"] is True and r["imported"] == 8         # T8 twice is counted once, T9 can't be read
    said = " ".join(r["warnings"])
    assert "three fifty" in said and re.search(r"repeat|twice|once", said)
    out = ask(client, shop, "How much cash do I have right now?", [("bank.csv", BANK), ("sales.csv", SALES)])["reply"]
    assert "₹14,000.00" in out
    alone = ask(client, shop, "How much cash do I have right now?", [("sales.csv", SALES)])["reply"]
    assert "doesn't show a bank balance" in alone


@pytest.mark.parametrize("q, want, never", [
    ("UPI se kitna aaya december mein", ["₹3,750.00"], "₹11,750"), ("How much refund did I give?", ["₹350.00"], ""),
    ("How many metres of Raw Silk did I sell?", ["5 metre", "₹3,000.00"], "Raw Silk House"), ("How much did Anita Boutique buy?", ["₹3,700.00"], ""),
    ("Which fabric sold the most?", ["Chiffon", "10 metre"], ""), ("What was my biggest expense?", ["₹9,000.00", "₹4,000.00"], "Nothing recorded"),
    ("What did I spend on rent in December?", ["₹9,000.00"], ""), ("How much did I sell in December?", ["₹4,750.00"], ""),
])
def test_questions_from_the_sales_file(client, shop, q, want, never):
    out = ask(client, shop, q, [("sales.csv", SALES)])
    assert all(w in out["reply"] for w in want), out["reply"]
    assert not never or never not in out["reply"]
    assert any(c["name"] == "read_sales_file" for c in out["tool_calls"])


def test_upi_means_only_upi_in_the_book_and_the_bank(client, shop):
    book = confirm(client, shop, slip(client, shop, "sold 4m chiffon 700 upi on 30 Dec"))
    book = confirm(client, book, slip(client, book, "sold 2 metre velvet 700 cash on 30 Dec"))
    got = ask(client, book, "UPI se kitna aaya december mein", [("bank.csv", BANK)])["reply"]
    assert "**₹700.00**" in got and "**₹1,000.00**" in got and "6,000" not in got and "1,400" not in got


@pytest.mark.parametrize("q", ["What was my biggest expense this month?", "biggest expense last month"])
def test_biggest_expense_in_a_named_month(client, shop, q):
    assert "expense" in ask(client, shop, q)["reply"].lower()


def test_biggest_expense_from_the_book(client, shop):
    book = confirm(client, shop, slip(client, shop, "Paid 9000 rent cash on 30 Dec"))
    book = confirm(client, book, slip(client, book, "Paid 400 tea cash on 30 Dec"))
    got = ask(client, book, "What was my biggest expense?")["reply"]
    assert got.index("₹9,000.00") < got.index("₹400.00")


@pytest.mark.parametrize("q", ["What is my total stock value?", "What is the cost price of Velvet?", "Which fabric has the best margin?", "UPI se kitna aaya december mein", "What was my biggest expense?",
                               "How much did I sell in December?", "I put 15000 of my own money into the shop", "5 gaj mango lawn becha 450 cash", "Who supplies Chiffon?"])
def test_the_new_answers_come_in_hinglish_too(client, shop, q):
    files = [("bank.csv", BANK), ("sales.csv", SALES)]
    en, hi = ask(client, shop, q, files)["reply"], ask(client, shop, q, files, lang="hinglish")["reply"]
    left = [x for x in hi.split("\n") if x in en.split("\n") and re.search(r"\b(?:the|is|are|from|your|of|by|sold|money|to)\b", x, re.I)]
    assert not left, left
    figures = lambda s: sorted(re.findall(r"₹[\d,.]*\d", s))  # noqa: E731
    assert figures(en) == figures(hi)


def test_an_advance_can_be_asked_about(client, shop):
    book = confirm(client, shop, slip(client, shop, "Anita Boutique gave 7500 advance by UPI"))
    book = confirm(client, book, slip(client, book, "I put 15000 of my own money into the shop"))
    assert "An advance of **₹7,500.00** is still with you" in ask(client, book, "How much does Anita Boutique owe me?")["reply"]
    assert "₹7,500.00" in ask(client, book, "Anita Boutique ka kitna advance hai")["reply"]
    assert "No advance is held for Kaveri Mills" in ask(client, book, "How much advance does Kaveri Mills have?")["reply"]
    assert "₹15,000.00" in ask(client, book, "How much of my own money did I put in?")["reply"]
    row = next(p for p in client.post("/api/records", json={"book": book}).json()["parties"] if p["party"] == "Anita Boutique")
    assert row["advance"]["display"] == "₹7,500.00"


def test_codes_survive_undoing_an_import_and_doing_it_again(client, shop):
    book = confirm(client, shop, slip(client, shop, "Cancel E0001"))
    r = client.post("/api/import/preview", json={"filename": "stock.csv", "content_b64": base64.b64encode(STOCK.encode()).decode(), "book": book}).json()
    book = confirm(client, book, r["pending"])
    assert "Mango Lawn" in ask(client, book, "CL001 kitna hai")["reply"]
