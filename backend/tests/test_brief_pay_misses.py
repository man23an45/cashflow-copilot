"""Morning summary, UPI pay links in reminders, and the shape of missed messages (29 Dec)."""
from __future__ import annotations

import os
import re
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.miss import shape
from app.ledger import book as ledger

os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
NUM = re.compile(r"₹[\d,]+(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\b")


@pytest.fixture(scope="module")
def c():
    return TestClient(create_app())


@pytest.fixture(scope="module")
def sample(c):
    st = c.get("/api/sample").json()
    return c.get("/api/ledger/sample").json(), [{"name": st["name"], "text": st["text"]}]


def brief(c, book, statements, lang="en", as_of="2026-12-29"):
    r = c.post("/api/brief", json={"book": book, "statements": statements, "lang": lang, "as_of": as_of})
    assert r.status_code == 200, r.text
    return r.json()


# ---- morning summary ---------------------------------------------------------------------
def test_brief_matches_today(c, sample):
    book, st = sample
    b = brief(c, book, st)
    o = c.post("/api/overview", json={"book": book, "statements": st, "as_of": "2026-12-29"}).json()
    parts = {p["key"]: p for p in b["parts"]}
    assert parts["collect"]["title"] == f"Collect today: ₹95,500.00"
    assert o["attention"]["dues"]["to_collect_overdue"]["display"] == "₹95,500.00"
    assert parts["stock"]["title"] == f"Running low: {o['attention']['low_stock_count']} items"
    assert parts["cash"]["lines"][0] == f"Bank balance {o['cash']['balance']['display']} on 30 Nov"
    assert parts["cash"]["stale"] is True                         # statement ends 30 Nov, 29 days old
    assert "Patel Traders: ₹34,000.00" in parts["pay"]["lines"][0]


def test_brief_hinglish_same_figures(c, sample):
    book, st = sample
    en, hi = brief(c, book, st), brief(c, book, st, "hinglish")
    assert sorted(NUM.findall(en["text"])) == sorted(NUM.findall(hi["text"]))
    assert hi["text"].startswith("Namaste!") and "Aaj lene hain" in hi["text"]
    assert not re.search(r"\b(karo|dekho|jodo|tum)\b", hi["text"])


def test_brief_fresh_statement_not_flagged_and_calm_day(c, sample):
    book, st = sample
    b = brief(c, book, st, as_of="2026-12-03")
    assert {p["key"]: p for p in b["parts"]}["cash"]["stale"] is False
    empty = {"business": "Naya Dukaan", "items": [], "parties": [], "movements": [], "invoices": [], "payments": [], "log": []}
    calm = brief(c, empty, [])
    assert [p["key"] for p in calm["parts"]] == ["calm"]
    assert "Nothing needs you this morning." in calm["text"]


# ---- UPI ID and pay links ------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["shop", "shop@", "@okaxis", "sh op@okaxis", "shop@ok axis", "a@b", "x" * 70 + "@okaxis"])
def test_upi_id_is_checked(bad):
    with pytest.raises(ValueError):
        ledger.BookSetup(upi_id=bad)


def test_upi_link_in_reminder_both_languages(c, sample):
    book, _ = sample
    r = c.post("/api/books/setup", json={"software": "none", "mode": "copilot", "upi_id": "Sri.Lakshmi@okaxis", "book": book})
    assert r.status_code == 200
    b2 = r.json()["book"]
    assert b2["setup"]["upi_id"] == "sri.lakshmi@okaxis"
    # changing other settings keeps the UPI ID
    kept = c.post("/api/books/setup", json={"software": "vyapar", "mode": "copilot", "book": b2}).json()["book"]
    assert kept["setup"]["upi_id"] == "sri.lakshmi@okaxis"
    for lang, label in [("en", "To pay by UPI: "), ("hinglish", "UPI se bhugtaan ke liye: ")]:
        j = c.post("/api/chat", json={"message": "draft a reminder for Sharma Stores", "book": b2, "free_only": True,
                                      "lang": lang}).json()
        draft = next(t for t in j["tool_calls"] if t["name"] == "draft_reminder")["output"]["draft"]
        line = next(ln for ln in draft.split("\n") if ln.startswith(label))
        q = parse_qs(urlparse(line[len(label):]).query)
        assert q["pa"] == ["sri.lakshmi@okaxis"] and q["am"] == ["36000.00"] and q["tn"] == ["INV-104"]
        assert line in j["reply"]                                 # the chat shows the same link
    # removing it removes the link
    gone = c.post("/api/books/setup", json={"software": "none", "mode": "copilot", "upi_id": None, "book": b2}).json()["book"]
    j = c.post("/api/chat", json={"message": "draft a reminder for Sharma Stores", "book": gone, "free_only": True}).json()
    assert "/pay?" not in j["reply"]


def test_bad_upi_id_refused_politely(c, sample):
    book, _ = sample
    r = c.post("/api/books/setup", json={"software": "none", "mode": "copilot", "upi_id": "not an id", "book": book})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("That UPI ID doesn't look right")


def test_no_upi_no_link(c, sample):
    book, _ = sample
    j = c.post("/api/chat", json={"message": "draft a reminder for Sharma Stores", "book": book, "free_only": True}).json()
    assert "/pay?" not in j["reply"]


# ---- missed messages: shape only, never the words ----------------------------------------------
@pytest.mark.parametrize("msg,topic", [
    ("namaste bhai", "greeting"), ("kitna maal bacha", "stock"), ("Sharma ka udhaar kitna", "dues"),
    ("gpay se 500 mila", "payment"), ("aaj 20 packet becha", "sale"), ("bijli ka bill", "expense"),
    ("kya main afford kar sakta hoon", "cash_flow"), ("is mahine ka munafa", "report"),
    ("pichli entry galat thi", "correction"), ("asdf qwerty", "other"),
])
def test_miss_topics(msg, topic):
    assert shape(msg)["topic"] == topic


def test_miss_keeps_no_text():
    s = shape("Sharma Stores ne 4500 diye kal")
    assert s == {"topic": "payment", "words": 6, "has_amount": True}
    assert all(not isinstance(v, str) or v in {"payment"} for v in s.values())
