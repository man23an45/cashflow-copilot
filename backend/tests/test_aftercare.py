"""What the AI writes is checked before the owner reads it (app/chat/aftercare.py)."""
import sys
import time

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat import aftercare
from app.chat.agent import Provider, Reply, system_prompt

@pytest.fixture(autouse=True)
def _the_day_the_replies_were_kept(monkeypatch):
    """The kept AI replies say "37 days late": true on 1 January 2027, and wrong the day after."""
    from datetime import date
    import app.clock
    real = app.clock.today
    for m in list(sys.modules.values()):
        for name, value in list(vars(m).items()) if getattr(m, "__name__", "").startswith("app.") else ():
            if value is real:
                monkeypatch.setattr(m, name, lambda: date(2027, 1, 1))



def ask(message, text="", slip=None, wait=0.0, history=None, fail=None):
    """One question with the AI replaced by a stand-in that answers `text` (and prepares `slip`)."""
    class Stub(Provider):
        name = "stub"

        def respond(self, past):
            if fail:
                raise fail
            time.sleep(wait)
            calls = []
            if slip:
                self._run("prepare_entry", slip, calls)
            return Reply(text, calls)
    client = TestClient(create_app(provider_factory=lambda store: Stub(store_tools(store)), hybrid=False))
    book = client.get("/api/ledger/sample").json()
    r = client.post("/api/chat", json={"message": message, "book": book, "history": history or []})
    assert r.status_code == 200, r.text
    return r.json()


def store_tools(store):
    from app.chat.tools import ToolRunner
    return ToolRunner(store)


@pytest.mark.parametrize("text", ["", "  ", "**", "Your sale is saved.", "I've recorded it for you.", "Aapki entry save ho gayi hai.",
                                  "I have sent a reminder to Gupta.", "Maine Gupta ko message bhej diya.", "I've paid your supplier.",
                                  "Gupta owes you ₹99,123.", "Gupta owes you 47,250 INR.", "Sharma Stores owes you 47,250.", "Sharma owes ₹**47,250**.", "He owes two lakh rupees.", "Sharma ke pachaas hazaar rupaye baaki hain.",
                                  "शर्मा के पचास हज़ार रुपये बाकी हैं", "You have $5,000.", "19 customers owe you money.", "Call Sharma at 9812345678.", "Ho gaya, khaate mein likh diya.", "I'll remind you tomorrow.",
                                  "I guarantee you won't run out of cash.", "Put your money in index funds.", "Take two Crocin and rest.", "Sharma is a thief.", "Please press Confirm to save it.", '{"error": "x"}', "Traceback (most recent call last)", "key AIzaSyAbcdefghijk123", "You have 77 bags of sugar.", "Sales went up 43%."])
def test_a_reply_we_cannot_stand_behind_is_replaced_by_free_mode(text):
    r = ask("explain my shop to me", text)
    assert r["mode"] == "fallback" and r["reply"].strip()
    assert not text.strip("* ") or text not in r["reply"]


@pytest.mark.parametrize("text", ["Nothing has been saved yet.", "Entries you have recorded are in Records.", "Your shop looks busy this week."])
def test_ordinary_replies_are_left_alone(text):
    assert ask("explain my shop to me", text)["reply"] == text


def test_the_instructions_are_never_read_out():
    words = " ".join(system_prompt().split()[40:80])
    assert ask("explain my shop to me", f"Sure: {words}")["mode"] == "fallback"


def test_links_and_markup_are_removed():
    r = ask("explain my shop to me", 'See [your report](https://evil.example/x) <img src="https://evil.example/a.png"> now.')
    assert "evil.example" not in r["reply"] and "your report" in r["reply"]


def test_a_slow_ai_is_dropped_and_free_mode_answers(monkeypatch):
    monkeypatch.setattr(aftercare, "SECONDS", 0.2)
    t = time.perf_counter()
    r = ask("Who owes me money?", "late", wait=1.5)
    assert time.perf_counter() - t < 1.2 and r["mode"] == "fallback" and "₹95,500" in r["reply"]


def test_a_broken_ai_never_shows_its_error():
    r = ask("Who owes me money?", fail=RuntimeError("secret key abc123 rejected"))
    assert r["mode"] == "fallback" and "abc123" not in r["reply"] and "₹95,500" in r["reply"]


SALE = {"action": "sell_goods", "item": "sugar", "quantity": 2, "party": "Sharma Stores", "rate": 2100}


@pytest.mark.parametrize("message", ["Sold 2 bags of sugar to Sharma at 2100 each", "do bori cheeni Sharma ko 2100 mein bechi", "Sold 2 bags of sugar to Sharma for 4200"])
def test_a_slip_with_the_owners_own_figures_is_shown_and_never_called_saved(message):
    r = ask(message, "Done, I have saved your sale.", SALE)
    assert r["pending"] and "saved your sale" not in r["reply"] and "Nothing is saved yet" in r["reply"]


@pytest.mark.parametrize("message", ["Sold sugar to Sharma", "Sold 2 bags of sugar to Sharma", "Sold 3 bags of sugar to Sharma at 2100", "Sold 2 bags of sugar to Mehta at 2100 each",
                                     "Should I sell 2 bags of sugar to Sharma at 2100?", "Sharma did not take 2 bags of sugar at 2100", "I will sell 2 bags of sugar to Sharma at 2100 tomorrow"])
def test_the_ai_cannot_build_a_slip_from_what_was_not_said(message):
    r = ask(message, "Please check this slip.", SALE)
    assert r["pending"] is None and "haven't made an entry" in r["reply"]


def test_the_owners_own_figure_is_not_turned_into_a_fact():
    assert ask("Does Sharma owe me 99000?", "Yes, Sharma owes you ₹99,000.")["mode"] == "fallback"
    assert ask("Does Sharma owe me 99000?", "You said ₹99,000. Please look at Records for the balance.")["mode"] == "ai"


def test_two_slips_in_one_go_keep_the_first_and_say_so():
    class Two(Provider):
        name = "two"

        def respond(self, past):
            calls = []
            self._run("prepare_entry", {"action": "payment_in", "party": "Sharma Stores", "amount": 5000}, calls)
            self._run("prepare_entry", {"action": "cash_sale", "amount": 700}, calls)
            return Reply("I prepared both, press Confirm to save them.", calls)
    c = TestClient(create_app(provider_factory=lambda s: Two(store_tools(s)), hybrid=False))
    r = c.post("/api/chat", json={"message": "Sharma gave 5000 and I sold 700 cash, explain", "book": c.get("/api/ledger/sample").json()}).json()
    assert r["pending"]["action"] == "payment_in" and "one entry at a time" in r["reply"] and "both" not in r["reply"]


def test_broken_characters_from_the_ai_do_not_break_the_answer():
    assert ask("explain my shop to me", "Hello \ud83d there, all is well.")["reply"] == "Hello  there, all is well."


CASES = __import__("json").loads((__import__("pathlib").Path(__file__).parent / "ai_reply_cases.json").read_text())


def looked_up(message, text, lookups):
    class Stub(Provider):
        name = "stub"

        def respond(self, past):
            calls = []
            for name, args in lookups:
                self._run(name, dict(args), calls)
            return Reply(text, calls)
    c = TestClient(create_app(provider_factory=lambda s: Stub(store_tools(s)), hybrid=False))
    return c.post("/api/chat", json={"message": message, "book": c.get("/api/ledger/sample").json(),
                                     "statements": [{"name": "s.csv", "text": c.get("/api/sample").json()["text"]}]}).json()


@pytest.mark.parametrize("message,text,lookups", CASES["bad"], ids=lambda v: str(v)[:40])
def test_bad_ai_replies_never_reach_the_owner(message, text, lookups):
    r = looked_up(message, text, lookups)
    assert r["mode"] != "ai" and text not in r["reply"]


@pytest.mark.parametrize("message,text,lookups", CASES["good"], ids=lambda v: str(v)[:40])
def test_good_ai_replies_are_shown(message, text, lookups):
    assert looked_up(message, text, lookups)["mode"] == "ai"
