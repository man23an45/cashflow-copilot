"""Business records: functional requirements F1-F7 from the pitch document."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.agent import Provider, Reply
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as L
from app.ledger.sample import SAMPLE_BOOK, sample_book
from app.store import TransactionStore


@pytest.fixture
def book():
    return sample_book()


def ask(book, q):
    runner = ToolRunner(TransactionStore(book=book))
    reply = RulesProvider(runner).respond([{"role": "user", "content": q}])
    return reply, runner.pending


# F1: answer stock and balance questions from stored records
def test_f1_stock_and_balances(book):
    r, _ = ask(book, "How much stock of Basmati rice is left?")
    assert "32 cartons" in r.text and "16 cartons sold to Gupta Kirana on 28 Nov 2026" in r.text
    r, _ = ask(book, "How much does Gupta Kirana owe?")
    assert "₹32,500.00" in r.text
    r, _ = ask(book, "Who has unpaid invoices?")
    assert "₹95,500.00" in r.text and "Reddy Supermart" in r.text


# F2: flag items below reorder level
def test_f2_low_stock(book):
    r, _ = ask(book, "Which items are running low?")
    for name in ("Sunflower oil", "Wheat atta", "Toor dal"):
        assert name in r.text
    assert "Basmati" not in r.text and "Sugar" not in r.text


# F3: record goods received, goods sold and payments (prepared, not saved)
@pytest.mark.parametrize("q,action", [
    ("Record 20 cartons received from Patel Traders.", "receive_goods"),
    ("Sold 5 bags of sugar to Reddy Supermart", "sell_goods"),
    ("Record ₹15,000 received from Sharma Stores.", "payment_in"),
    ("Paid ₹10,000 to Patel Traders", "payment_out"),
])
def test_f3_record_entries(book, q, action):
    r, pending = ask(book, q)
    assert pending is not None and pending.action == action
    assert "Nothing is saved until you press Confirm" in r.text
    assert book.log == [] and len(book.movements) == len(SAMPLE_BOOK["movements"])   # unchanged


def test_f3_supplier_item_inferred(book):
    _, pending = ask(book, "Record 20 cartons received from Patel Traders.")
    assert pending.data["sku"] == "RICE-BAS" and pending.data["qty"] == "20"


# F4: validate every entry
@pytest.mark.parametrize("q,msg", [
    ("Record 20 kg rice received from Patel Traders", "counted in cartons"),
    ("Sold 50 bags of toor dal to Sharma Stores", "Only 11 bags"),
    ("Record ₹99,999 received from Sharma Stores", "more than the ₹36,000.00 outstanding"),
    ("Record 5 cartons of caviar received from Patel Traders", None),
    ("Record ₹500 received from Patel Traders", "supplier, not a customer"),
    ("Record 0 bags of sugar received from Shree Sugar Co", None),
])
def test_f4_validation(book, q, msg):
    r, pending = ask(book, q)
    assert pending is None
    if msg:
        assert msg in r.text


def test_f4_invoice_checks(book):
    with pytest.raises(L.LedgerError, match="already fully paid"):
        L.prepare_payment(book, "Sharma Stores", 100, "in", invoice="INV-101")
    with pytest.raises(L.LedgerError, match="belongs to Gupta Kirana"):
        L.prepare_payment(book, "Sharma Stores", 100, "in", invoice="INV-105")
    with pytest.raises(L.LedgerError, match="couldn't find invoice"):
        L.prepare_payment(book, "Sharma Stores", 100, "in", invoice="INV-999")
    with pytest.raises(L.LedgerError, match="future"):
        L.prepare_receive(book, "rice", 5, "Patel Traders", on=date.today() + timedelta(days=5))


# F5: summary first, save only on explicit confirmation
def test_f5_only_confirm_saves(book):
    p = L.prepare_payment(book, "Sharma Stores", 15000, "in")
    assert L.balances_summary(book)["customers_owe_you"]["value"] == "95500.00"
    new, entry = L.commit(book, p)
    assert L.balances_summary(new)["customers_owe_you"]["value"] == "80500.00"
    assert L.party_balance(new, L.find_party(new, "Sharma"))["owes_you"]["value"] == "21000.00"
    assert entry.id == "E0001" and new.log[0].action == "payment_in"


def test_f5_tampered_entry_rejected(book):
    p = L.prepare_payment(book, "Sharma Stores", 15000, "in")
    p.data["amount"] = "1"
    with pytest.raises(L.LedgerError, match="changed after it was checked"):
        L.commit(book, p)


# F6: reject duplicates, log every saved entry
def test_f6_duplicates_and_log(book):
    p = L.prepare_receive(book, "", 20, "Patel Traders", "cartons")
    b1, e1 = L.commit(book, p)
    with pytest.raises(L.LedgerError, match="Already saved"):
        L.commit(b1, p)                                   # same confirmation pressed twice
    p2 = L.prepare_receive(b1, "", 20, "Patel Traders", "cartons")
    with pytest.raises(L.LedgerError, match="duplicate of entry E0001"):
        L.commit(b1, p2)                                  # same entry re-submitted
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    b2, e2 = L.commit(b1, p2, now=later)                  # a genuine repeat later is allowed
    assert [e.id for e in b2.log] == ["E0001", "E0002"] and L.stock_of(b2, "RICE-BAS") == 72


# F7: politely redirect out-of-scope questions
@pytest.mark.parametrize("q", ["Can you help me file my GST return?", "Is this contract legal?",
                               "Which mutual fund should I buy?", "tell me a joke"])
def test_f7_out_of_scope(book, q):
    r, pending = ask(book, q)
    assert "outside what I can help with" in r.text and pending is None and not r.tool_calls


# collections help (the pitch's next step): follow-ups and reminder drafts, never sent
def test_follow_ups_and_reminder(book):
    rows = L.follow_ups(book, as_of=date(2026, 12, 7))
    assert [r["party"] for r in rows] == ["Reddy Supermart", "Sharma Stores"]
    d = L.reminder_draft(book, L.find_party(book, "Reddy"), as_of=date(2026, 12, 7))
    assert "₹27,000.00" in d["draft"] and "never sends" in d["note"]


# ---- API: the only save path is /api/ledger/confirm --------------------------------
def api():
    return TestClient(create_app(provider_factory=lambda s: RulesProvider(ToolRunner(s)), hybrid=False))


def test_api_chat_then_confirm():
    c = api()
    book = c.get("/api/ledger/sample").json()
    r = c.post("/api/chat", json={"message": "Record ₹15,000 received from Sharma Stores", "book": book}).json()
    assert r["pending"]["action"] == "payment_in"
    saved = c.post("/api/ledger/confirm", json={"book": book, "pending": r["pending"]})
    assert saved.status_code == 200
    new_book = saved.json()["book"]
    assert len(new_book["log"]) == 1 and "Saved as entry E0001" in saved.json()["message"]
    again = c.post("/api/ledger/confirm", json={"book": new_book, "pending": r["pending"]})
    assert again.status_code == 409 and "Already saved" in again.json()["detail"]
    after = c.post("/api/chat", json={"message": "How much does Sharma Stores owe?", "book": new_book}).json()
    assert "₹21,000.00" in after["reply"]


class AIThatTriesToSave(Provider):
    """An AI provider can only prepare entries; there is no save tool."""
    name = "fake-ai"

    def respond(self, history):
        calls = []
        out = self._run("prepare_entry", {"action": "payment_in", "party": "Sharma Stores", "amount": 5000}, calls)
        self._run("commit_entry", {}, calls)          # no such tool
        return Reply("Please press Confirm.", calls)


def test_ai_cannot_save_without_confirmation():
    c = TestClient(create_app(provider_factory=lambda s: AIThatTriesToSave(ToolRunner(s)), hybrid=False))
    book = c.get("/api/ledger/sample").json()
    r = c.post("/api/chat", json={"message": "save 5000 from sharma", "book": book}).json()
    assert r["pending"] is not None
    assert r["tool_calls"][1]["output"] == {"error": "Unknown tool commit_entry"}
    assert "save" not in " ".join(t["name"] for t in ToolRunner(TransactionStore(book=sample_book())).schemas
                                  if t["name"] != "prepare_entry")
