import json
from types import SimpleNamespace

import pytest

from app import config
from app.chat.agent import OpenAICompatProvider, make_provider
from app.chat.rules import RulesProvider, _amount
from app.chat.tools import ToolRunner
from app.store import TransactionStore


@pytest.fixture(scope="module")
def tools():
    s = TransactionStore()
    s.add_csv("app/sample_data/sample_statement.csv")
    return ToolRunner(s)


def ask(tools, q):
    return RulesProvider(tools).respond([{"role": "user", "content": q}])


@pytest.mark.parametrize("q,tool,snippet", [
    ("How much cash do I have right now?", "get_cash_position", "₹5,18,359.25"),
    ("How did November go?", "get_cashflow_summary", "November 2026"),
    ("What were my biggest expenses?", "get_largest_transactions", "Biggest payments"),
    ("Who paid me in October?", "list_transactions", "October 2026"),
    ("How much did I spend on rent?", "list_transactions", "₹1,35,000.00"),
    ("What are my recurring payments?", "get_recurring_items", "Rent Koramangala"),
    ("Will I run short below 5 lakh in the next 60 days?", "get_forecast", "drops below ₹5,00,000.00"),
    ("What if Acme pays 20 days late?", "run_what_if", "Delayed Acme Traders by 20 days"),
    ("What if I spend ₹1.5 lakh on 10 Dec?", "run_what_if", "₹1,50,000.00 on 10 Dec 2026"),
    ("will it be okay if i lend a buyer 50,000", "run_what_if", "balance stays positive"),
    ("can I afford to buy a laptop for 1.2L?", "run_what_if", "₹1,20,000.00"),
    ("Will I run short in the next 30 days?", "get_forecast", "next 30 days"),
])
def test_rules_routes_questions(tools, q, tool, snippet):
    r = ask(tools, q)
    assert r.tool_calls and r.tool_calls[0]["name"] == tool
    assert snippet in r.text


def test_rules_help_for_unknown(tools):
    r = ask(tools, "blorp the wibble")
    assert "free mode" in r.text and not r.tool_calls and not r.confident


def test_out_of_scope_redirected(tools):
    for q in ("tell me a joke", "Can you help me file my GST return?", "should I buy shares?"):
        r = ask(tools, q)
        assert "outside what I can help with" in r.text and not r.tool_calls


@pytest.mark.parametrize("text,value", [("₹1.5 lakh", 150000), ("2L", 200000), ("50k", 50000),
                                        ("1,20,000", 120000), ("rs 999", 999)])
def test_amount_parsing(text, value):
    assert _amount(text) == value


class FakeHTTP:
    def __init__(self, replies):
        self.replies = list(replies)
        self.posts = []

    def post(self, url, headers, json, timeout=None):
        self.posts.append({"url": url, "headers": headers, "json": __import__("copy").deepcopy(json)})
        body = self.replies.pop(0)
        return SimpleNamespace(status_code=200, json=lambda: body, text="")


def test_openai_compatible_tool_loop(tools):
    http = FakeHTTP([
        {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function",
             "function": {"name": "get_forecast", "arguments": json.dumps({"days": 30})}}]}}]},
        {"choices": [{"message": {"role": "assistant", "content": "You'll be fine."}}]},
    ])
    p = OpenAICompatProvider(tools, "https://example.test/v1", "k", "m", http=http)
    r = p.respond([{"role": "user", "content": "next month?"}])
    assert r.text == "You'll be fine." and r.tool_calls[0]["name"] == "get_forecast"
    second = http.posts[1]["json"]["messages"]
    assert second[0]["role"] == "system"
    assert second[-1]["role"] == "tool" and second[-1]["tool_call_id"] == "c1"
    assert "chart" not in json.loads(second[-1]["content"])      # UI-only data not sent to the model
    assert http.posts[0]["url"] == "https://example.test/v1/chat/completions"
    assert http.posts[0]["json"]["tools"][0]["type"] == "function"


def test_provider_selection(monkeypatch, tools):
    for var in ("LLM_PROVIDER", "ANTHROPIC_API_KEY", "LLM_MODEL", "GROQ_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    assert config.provider_settings()["provider"] == "rules"
    assert make_provider(tools.store).name == "rules"
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    s = config.provider_settings()
    assert s["base_url"] == "https://api.groq.com/openai/v1" and s["model"] == "llama-3.3-70b-versatile"
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.test")
    s = config.provider_settings()
    assert s["provider"] == "gemini" and s["api_key"] == "AQ.test" and s["model"] == ""
    monkeypatch.delenv("LLM_PROVIDER")
    assert config.provider_settings()["provider"] == "gemini"     # picked up from the key alone
