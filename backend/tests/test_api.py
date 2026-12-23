from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.agent import AnthropicProvider
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from tests.conftest import FIXTURES
from tests.fakes import FakeClient, text, tool_use

HDFC = (FIXTURES / "hdfc_style.csv").read_text()


def rules_client():
    return TestClient(create_app(provider_factory=lambda store: RulesProvider(ToolRunner(store))))


def test_health_and_sample():
    c = rules_client()
    assert c.get("/api/health").json()["status"] == "ok"
    s = c.get("/api/sample").json()
    assert s["name"].endswith(".csv") and "Narration" in s["text"]


def test_parse_returns_text_and_report():
    c = rules_client()
    r = c.post("/api/statements/parse", files={"file": ("nov.csv", HDFC.encode(), "text/csv")})
    assert r.status_code == 200
    body = r.json()
    assert body["imported"] == 17 and body["from"] == "2026-11-01" and body["text"] == HDFC


def test_rejects_bad_uploads():
    c = rules_client()
    assert c.post("/api/statements/parse",
                  files={"file": ("x.docx", b"PK", "application/octet-stream")}).status_code == 415
    broken = c.post("/api/statements/parse", files={"file": ("x.pdf", b"%PDF", "application/pdf")})
    assert broken.status_code == 422 and "couldn't read that PDF" in broken.json()["detail"]
    assert c.post("/api/statements/parse",
                  files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 422
    bad = {"message": "hi", "statements": [{"name": "x.csv", "text": "a,b\n1,2\n"}]}
    assert c.post("/api/chat", json=bad).status_code == 422


def test_chat_is_stateless_and_uses_statements_sent():
    c = rules_client()
    body = {"message": "How much cash do I have?",
            "statements": [{"name": "nov.csv", "text": HDFC}], "history": []}
    r = c.post("/api/chat", json=body).json()
    assert "₹3,67,052.90" in r["reply"] and r["provider"] == "rules"
    assert r["tool_calls"][0]["name"] == "get_cash_position"
    # no statements -> asks for upload
    r2 = c.post("/api/chat", json={"message": "How much cash do I have?"}).json()
    assert "upload" in r2["reply"].lower()


def test_chat_with_claude_stand_in_gets_history():
    seen = {}

    def factory(store):
        client = FakeClient([
            ("tool_use", [tool_use("t1", "get_cashflow_summary", {})]),
            ("end_turn", [text("In November you took in ₹3,25,111.40.")]),
        ])
        seen["client"] = client
        return AnthropicProvider(ToolRunner(store), client=client)

    c = TestClient(create_app(provider_factory=factory))
    r = c.post("/api/chat", json={
        "message": "And November?",
        "statements": [{"name": "nov.csv", "text": HDFC}],
        "history": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello!"}],
    }).json()
    assert r["reply"].startswith("In November")
    assert r["tool_calls"][0]["output"]["money_in"]["value"] == "325111.40"
    sent = seen["client"].calls[0]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]


def test_setup_problems_are_named_without_secrets():
    from psycopg import OperationalError, errors as pe
    from app.api.main import _setup_problem
    assert "SUPABASE_DB_URL is not set" in _setup_problem(RuntimeError("SUPABASE_DB_URL is not set"))
    assert "password" in _setup_problem(OperationalError('password authentication failed for user "postgres.x"'))
    assert "couldn't connect" in _setup_problem(OperationalError("connection refused"))
    assert "migrations" in _setup_problem(pe.UndefinedFunction("function sync_membership() does not exist"))
    assert _setup_problem(ValueError("secret-ish detail")) == "Server error (ValueError)."


def test_connection_string_errors_never_echo_the_password():
    import psycopg
    from app.api.main import _setup_problem
    out = _setup_problem(psycopg.ProgrammingError('invalid percent-encoded token: "R%5"'))
    assert "R%5" not in out and "special character" in out
    out = _setup_problem(psycopg.ProgrammingError('relation "secret_thing" does not exist'))
    assert "secret_thing" not in out
