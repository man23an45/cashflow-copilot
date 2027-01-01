"""Reply language: Hinglish replies say the same thing as English ones, with the same figures.

Runs every message from the Hinglish and English test sets (plus everyday extras) and every realistic
import fixture through /api/chat and /api/import/preview twice, once per language, against the sample
shop and the sample bank statement.
"""
from __future__ import annotations

import base64
import collections
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.agent import reply_language, system_prompt
from app.chat.hinglish_out import row_note, to_hinglish
from tests.test_hinglish import CASES, ENGLISH
from tests.test_hinglish_everyday import EVERYDAY

EXTRA = [
    "What's my cash balance?", "Will I run short this month?", "forecast next 30 days",
    "What if I delay rent by 10 days?", "top expenses last month", "what are my recurring payments",
    "who owes me money", "kiska kitna baaki hai", "kitni cheeni bachi hai", "kya kya mangwana hai",
    "aaj ka hisaab", "Sharma ko yaad dila do", "help", "namaste", "write me a poem", "should I take a loan?",
    "cancel the last entry", "naya customer Verma General Store phone 9876543210",
    "Sharma Stores ka purana udhaar 4000 hai", "add item Poha 30 bags at 60", "light bill 2300 bhar diya",
    "aaj galla 8500 ka hua", "Gupta ne 5000 diye UPI se", "bought 10 bags sugar from Shree Sugar Co on credit at 1800",
    "How did November go?", "Who paid me?", "income this month",
]
NUM = re.compile(r"₹[\d,]+(?:\.\d+)?(?: lakh| crore)?|\b\d[\d,]*(?:\.\d+)?\b")
BOLD_NAME = re.compile(r"\*\*([A-Z][\w&.' -]+?)\*\*")
# the informal "tum" register: never in what the app says to the owner
TUM = re.compile(r"\b(karo|dekho|batao|likho|bhejo|dabao|daalo|rakho|tum|tumhara|tumhe|tera|tu)\b", re.I)
FIXTURES = Path(__file__).parent / "fixtures" / "realistic"


def _messages() -> list[str]:
    out: list[str] = []
    for m in [x[0] if isinstance(x, tuple) else x for x in CASES] + [x[0] for x in EVERYDAY] + list(ENGLISH) + EXTRA:
        if isinstance(m, str) and m not in out:
            out.append(m)
    return out


@pytest.fixture(scope="module")
def both(monkeypatch_module=None):
    import os
    os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    st = c.get("/api/sample").json()
    statements = [{"name": st["name"], "text": st["text"]}]
    res: dict[str, dict[str, tuple[str, list[str]]]] = {"en": {}, "hinglish": {}}
    for lang in res:
        for m in _messages():
            r = c.post("/api/chat", json={"message": m, "book": book, "statements": statements,
                                          "free_only": True, "lang": lang})
            assert r.status_code == 200, (m, r.text)
            j = r.json()
            res[lang][m] = (j["reply"], (j.get("pending") or {}).get("lines", []))
        for m in ["Abhi mere paas kitna cash hai?", "forecast next 30 days", "help"]:     # no statement yet
            j = c.post("/api/chat", json={"message": m, "book": book, "free_only": True, "lang": lang}).json()
            res[lang]["NOSTATEMENT " + m] = (j["reply"], [])
        for f in sorted(FIXTURES.rglob("*")):
            if f.suffix not in (".csv", ".xlsx"):
                continue
            r = c.post("/api/import/preview", json={"filename": f.name, "content_b64": base64.b64encode(f.read_bytes()).decode(),
                                                    "book": book, "lang": lang})
            j = r.json()
            if r.status_code == 200:
                rows = [f"{x.get('reason', '')} | {x.get('detail', '')}" for x in j["rows"]]
                res[lang]["IMPORT " + f.name] = (j["reply"], (j.get("pending") or {}).get("lines", []) + rows)
            else:
                res[lang]["IMPORT " + f.name] = (str(j.get("detail")), [])
    return res


def _text(pair: tuple[str, list[str]]) -> str:
    return "\n".join([pair[0], *pair[1]])


def test_the_corpus_is_big_enough(both):
    assert len(both["en"]) >= 180


def test_every_figure_is_unchanged(both):
    for k, en in both["en"].items():
        hi = both["hinglish"][k]
        assert collections.Counter(NUM.findall(_text(en))) == collections.Counter(NUM.findall(_text(hi))), k


def test_names_are_unchanged(both):
    """Every customer, supplier and item named in English is named the same way in Hinglish."""
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    names = [p["name"] for p in book["parties"]] + [i["name"] for i in book["items"]]
    for k, en in both["en"].items():
        e, h = _text(en), _text(both["hinglish"][k])
        for n in names:
            assert e.count(n) == h.count(n), (k, n)


def test_replies_are_translated(both):
    """Every reply line the owner reads changes, apart from names, data and the shop's own text."""
    left = []
    for k, en in both["en"].items():
        for le, lh in zip(_text(en).split("\n"), _text(both["hinglish"][k]).split("\n")):
            plain = re.sub(r"\*\*.*?\*\*", "", le)
            if le == lh and re.search(r"\b(the|you|your|is|are|was|has|have|please|to|of|and|from|with)\b", plain):
                left.append(le)
    assert not left, left[:10]


def test_always_aap_never_tum(both):
    for k, hi in both["hinglish"].items():
        for line in _text(hi).split("\n"):
            said = re.sub(r"\*\*.*?\*\*|“.*?”", "", line)      # leave quoted owner phrases alone
            assert not TUM.search(said), (k, line)


def test_english_is_the_default(both):
    c = TestClient(create_app())
    r = c.post("/api/chat", json={"message": "help", "free_only": True})
    assert r.json()["reply"].startswith("Please upload a bank statement")


def test_slip_still_confirms_after_translation():
    """Only the display lines change: the signed slip saves exactly as in English."""
    import os
    os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    r = c.post("/api/chat", json={"message": "Gupta ne 5000 diye UPI se", "book": book, "free_only": True,
                                  "lang": "hinglish"}).json()
    assert r["pending"]["lines"][0].startswith("Gupta Kirana se payment aaya")
    assert r["pending"]["summary"].startswith("Payment received from Gupta Kirana")   # the log stays English
    saved = c.post("/api/ledger/confirm", json={"book": book, "pending": r["pending"], "lang": "hinglish"})
    assert saved.status_code == 200, saved.text
    out = saved.json()
    assert out["message"] == f"Entry {out['entry']['id']} save ho gayi."
    assert out["entry"]["summary"].startswith("Payment received")
    again = c.post("/api/ledger/confirm", json={"book": out["book"], "pending": r["pending"], "lang": "hinglish"})
    assert again.status_code == 409
    assert "pehle hi save" in again.json()["detail"]


def test_unknown_lines_stay_whole_english():
    assert to_hinglish("Something brand new the rules don't know.") == "Something brand new the rules don't know."
    assert to_hinglish("- Date: 29 Dec 2026\n- Mystery line here") == "- Tareekh: 29 Dec 2026\n- Mystery line here"
    assert row_note("already in your book") == "aapke khaate mein pehle se hai"
    assert row_note("") == ""


def test_ai_is_asked_for_respectful_hinglish():
    assert "aap" not in system_prompt().split("Rules you always follow")[0].split("Hinglish")[-1][:5]
    with reply_language("hinglish"):
        p = system_prompt()
    assert '"aap"' in p and "never \"tum\"" in p
    assert "aap\"" not in system_prompt()                  # back to English afterwards


# What the Hinglish replies and chips suggest the owner type must itself be understood.
SUGGESTED = {
    "Mere paas kitna cash hai?": "get_cash_position", "Abhi mere paas kitna cash hai?": "get_cash_position",
    "November kaisa raha?": "get_cashflow_summary", "pichhle mahine ka hisaab": "get_cashflow_summary",
    "Sabse bade kharche kya the?": "get_largest_transactions", "Kisne paise diye?": "get_money_received",
    "Salary par kitna kharcha hua?": "list_transactions", "Har mahine ke fixed kharche kya hain?": "get_recurring_items",
    "Agle 60 din ka andaaza": "get_forecast", "Kya balance ₹2 lakh se neeche jaayega?": "get_forecast",
    "Agle 60 din mein balance ₹5 lakh se neeche jaayega kya?": "get_forecast",
    "Agar Acme 15 din der se de to?": "run_what_if", "Agar main 10 Dec ko ₹1.5 lakh kharch karoon to?": "run_what_if",
    "agar main Google subscription band kar doon to?": "run_what_if",
    "Basmati rice kitna bacha hai?": "get_stock", "Kya kya mangwana hai?": "get_low_stock",
    "Kiska kitna baaki hai?": "get_balances", "Aaj kisse paise maangne hain?": "get_follow_ups",
    "Sharma Stores ko yaad dila do": "draft_reminder",
    "Patel Traders se 20 cartons Basmati rice aaye": "prepare_entry", "Sharma Stores ne ₹15,000 diye": "prepare_entry",
    "aaj galla ₹8,500 ka hua": "prepare_entry", "light bill ₹2,300 bhar diya": "prepare_entry",
}


@pytest.mark.parametrize("message,tool", SUGGESTED.items())
def test_suggested_hinglish_is_understood(message, tool):
    import os
    os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    st = c.get("/api/sample").json()
    j = c.post("/api/chat", json={"message": message, "book": book, "free_only": True, "lang": "hinglish",
                                  "statements": [{"name": st["name"], "text": st["text"]}]}).json()
    assert [x["name"] for x in j["tool_calls"]][:1] == [tool], (message, j["reply"][:200])


@pytest.mark.parametrize("message,how", [("Sharma ji ne 4000 cash diye", "cash"), ("Gupta ne 5000 UPI se diye", "UPI"),
                                         ("Gupta ne 5000 diye UPI se", "UPI")])
def test_payment_with_method_before_or_after(message, how):
    import os
    os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    j = c.post("/api/chat", json={"message": message, "book": book, "free_only": True}).json()
    assert j["pending"] and j["pending"]["action"] == "payment_in", j["reply"]


@pytest.mark.parametrize("message,action,party", [
    ("Sharma paid 4000 in cash", "payment_in", "Sharma Stores"), ("Sharma paid me 4000", "payment_in", "Sharma Stores"),
    ("I paid 4000 to Patel Traders", "payment_out", "Patel Traders"), ("Patel Traders was paid 8000", "payment_out", "Patel Traders"),
])
def test_plain_english_payments_with_a_name(message, action, party):
    import os
    os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    j = c.post("/api/chat", json={"message": message, "book": book, "free_only": True}).json()
    assert j["pending"] and j["pending"]["action"] == action, j["reply"]
    assert party in j["pending"]["lines"][0]


def test_payment_what_if_stays_a_question():
    import os
    os.environ.setdefault("LEDGER_SECRET", "test-secret-test-secret-test-1234")
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    j = c.post("/api/chat", json={"message": "what if Sharma pays 4000 late?", "book": book, "free_only": True}).json()
    assert j.get("pending") is None
