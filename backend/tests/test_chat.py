import json

import pytest

from app.chat.agent import CashflowCopilot
from app.chat.tools import LEDGER_TOOLS, TOOL_SCHEMAS, ToolRunner
from app.store import TransactionStore
from tests.conftest import FIXTURES
from tests.fakes import FakeClient, text, tool_use


@pytest.fixture
def store():
    s = TransactionStore()
    s.add_csv(FIXTURES / "hdfc_style.csv")
    return s


# ---- tools: deterministic numbers ----

def test_cash_position(store):
    out = ToolRunner(store).run("get_cash_position", {})
    assert out == {"balance": {"value": "367052.90", "display": "₹3,67,052.90"}, "as_of": "2026-11-30"}


def test_summary_for_a_period(store):
    out = ToolRunner(store).run("get_cashflow_summary",
                                {"start_date": "2026-11-01", "end_date": "2026-11-10"})
    assert out["money_in"]["value"] == "227500.00"
    assert out["money_out"]["value"] == "155012.50"
    assert out["transaction_count"] == 8


def test_list_transactions_filters(store):
    out = ToolRunner(store).run("list_transactions", {"direction": "inflow", "search": "neft"})
    assert out["matched"] == 2
    assert out["total_of_matched"]["display"] == "₹2,81,000.00"
    assert out["transactions"][0]["date"] == "2026-11-15"   # newest first


def test_largest_outflows(store):
    out = ToolRunner(store).run("get_largest_transactions", {"direction": "outflow", "n": 2})
    assert [t["category"] for t in out["transactions"]] == ["Salaries & wages", "Rent"]


def test_errors_come_back_as_data(store):
    r = ToolRunner(store)
    assert "error" in r.run("get_cashflow_summary", {"start_date": "not-a-date"})
    assert "error" in r.run("no_such_tool", {})
    assert "error" in ToolRunner(TransactionStore()).run("get_cash_position", {})


def test_every_schema_has_a_handler(store):
    r = ToolRunner(store)
    assert {t["name"] for t in TOOL_SCHEMAS + LEDGER_TOOLS} == set(r._handlers)


def test_reimporting_same_statement_does_not_double_count(store):
    store.add_csv(FIXTURES / "icici_style.csv")   # same month, different bank layout
    assert len(store.transactions) == 17


# ---- agent loop ----

def test_agent_calls_tool_then_answers(store):
    client = FakeClient([
        ("tool_use", [text("Let me check."), tool_use("t1", "get_cash_position", {})]),
        ("end_turn", [text("You have ₹3,67,052.90 as of 30 Nov 2026.")]),
    ])
    bot = CashflowCopilot(store, client=client, model="test-model")
    reply = bot.ask("How much cash do I have?")
    assert reply == "You have ₹3,67,052.90 as of 30 Nov 2026."
    assert bot.tool_calls[0]["name"] == "get_cash_position"
    # the tool result went back to Claude with the matching id
    second = client.calls[1]["messages"]
    result = second[-1]["content"][0]
    assert result["tool_use_id"] == "t1"
    assert json.loads(result["content"])["balance"]["value"] == "367052.90"
    # system prompt carries the no-invented-numbers rule; tools are offered
    assert "Never estimate" in client.calls[0]["system"]
    assert client.calls[0]["tools"] == TOOL_SCHEMAS


def test_conversation_history_is_kept(store):
    client = FakeClient([("end_turn", [text("Hi!")]), ("end_turn", [text("Sure.")])])
    bot = CashflowCopilot(store, client=client)
    bot.ask("hello")
    bot.ask("and again")
    assert [m["role"] for m in client.calls[1]["messages"]] == ["user", "assistant", "user"]


def test_runaway_tool_loop_is_capped(store):
    client = FakeClient([("tool_use", [tool_use(f"t{i}", "get_data_coverage", {})])
                         for i in range(20)])
    reply = CashflowCopilot(store, client=client).ask("loop")
    assert "couldn't finish" in reply
    assert len(client.calls) == 8
