import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.agent import Provider, Reply
from app.chat.rules import is_simple
from app.chat.tools import ToolRunner

SAMPLE = open("app/sample_data/sample_statement.csv").read()


class CountingAI(Provider):
    name = "fake-ai"
    calls = 0

    def respond(self, history):
        CountingAI.calls += 1
        return Reply("AI answer with no figures.", [])


def client(hybrid=True):
    CountingAI.calls = 0
    return TestClient(create_app(provider_factory=lambda s: CountingAI(ToolRunner(s)), hybrid=hybrid))


def chat(c, message, history=()):
    return c.post("/api/chat", json={"message": message, "history": list(history),
                                     "statements": [{"name": "s.csv", "text": SAMPLE}]}).json()


@pytest.mark.parametrize("q", [
    "How much cash do I have right now?", "How did November go?", "What were my biggest expenses?",
    "How much did I spend on rent?", "What are my recurring payments?",
    "Will I run short below 5 lakh in the next 60 days?", "What if Acme pays 20 days late?",
    "What if I stop the google subscription?", "will it be okay if i lend a buyer 50,000",
])
def test_simple_questions_stay_free(q):
    c = client()
    r = chat(c, q)
    assert r["mode"] == "free" and r["provider"] == "rules" and CountingAI.calls == 0


BOOK = __import__("app.ledger.sample", fromlist=["SAMPLE_BOOK"]).SAMPLE_BOOK


@pytest.mark.parametrize("q", [
    "How much stock of Basmati rice is left?", "Which items are running low?",
    "Record 20 cartons received from Patel Traders.", "Who has unpaid invoices?",
    "Record ₹15,000 received from Sharma Stores.", "Who should I follow up with today?",
    "Draft a reminder for Reddy Supermart", "What should I reorder?",
])
def test_demo_script_stays_free_and_instant(q):
    c = client()
    r = c.post("/api/chat", json={"message": q, "book": BOOK}).json()
    assert r["mode"] == "free" and CountingAI.calls == 0


@pytest.mark.parametrize("q", ["which customer is the slowest to pay and why?",
                               "Should I give Gupta Kirana more credit?"])
def test_judgement_on_records_goes_to_ai(q):
    c = client()
    r = c.post("/api/chat", json={"message": q, "book": BOOK}).json()
    assert r["mode"] == "ai"




@pytest.mark.parametrize("q", [
    "Which client pays me the most, and how reliable are they?",
    "Should I invest my surplus in mutual funds?",
    "Can I afford to hire someone at 30k per month?",
    "Why did my cash drop in October?",
    "If Bluewave stops paying, will I drop below 3 lakh in the next 60 days?",
    "whats my name",                                   # free mode has no answer -> AI
])
def test_nuanced_questions_go_to_ai(q):
    c = client()
    r = chat(c, q)
    assert r["mode"] == "ai" and CountingAI.calls == 1


def test_follow_ups_go_to_ai():
    c = client()
    hist = [{"role": "user", "content": "How did November go?"}, {"role": "assistant", "content": "…"}]
    assert chat(c, "and why was that?", hist)["mode"] == "ai"
    assert chat(c, "and October?", hist)["mode"] == "free"        # this one can be completed: "How did October go?"
    assert not is_simple("what about that one?", has_history=True)


def test_hybrid_off_sends_everything_to_ai():
    c = client(hybrid=False)
    assert chat(c, "How much cash do I have right now?")["mode"] == "ai"
    assert c.get("/api/health").json()["hybrid"] is False
