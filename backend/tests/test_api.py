from fastapi.testclient import TestClient

from app.api.main import create_app
from tests.conftest import FIXTURES
from tests.fakes import FakeClient, text, tool_use


def make_client():
    script = [
        ("tool_use", [tool_use("t1", "get_cashflow_summary", {})]),
        ("end_turn", [text("In November you took in ₹3,25,111.40.")]),
    ]
    return TestClient(create_app(client_factory=lambda: FakeClient(script)))


def test_full_flow():
    c = make_client()
    assert c.get("/health").json() == {"status": "ok"}
    sid = c.post("/sessions").json()["session_id"]
    with open(FIXTURES / "hdfc_style.csv", "rb") as fh:
        up = c.post(f"/sessions/{sid}/statements", files={"file": ("nov.csv", fh, "text/csv")})
    assert up.status_code == 200 and up.json()["imported"] == 17
    r = c.post("/chat", json={"session_id": sid, "message": "How did November go?"})
    assert r.status_code == 200
    body = r.json()
    assert body["reply"].startswith("In November")
    assert body["tool_calls"][0]["output"]["money_in"]["value"] == "325111.40"


def test_rejects_bad_uploads():
    c = make_client()
    sid = c.post("/sessions").json()["session_id"]
    assert c.post(f"/sessions/{sid}/statements",
                  files={"file": ("x.pdf", b"%PDF", "application/pdf")}).status_code == 415
    assert c.post(f"/sessions/{sid}/statements",
                  files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 422
    assert c.post("/chat", json={"session_id": "nope", "message": "hi"}).status_code == 404
