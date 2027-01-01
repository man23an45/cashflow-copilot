"""About 1,000 messages from the test rounds of 1 Jan 2027, read through by hand: which make a slip (and what is on it), which
don't, and which look-up answers a question. The day is fixed, so "yesterday" always means the same.

After a change that should alter some of these, run `python tests/test_chat_cases.py` and read the diff before committing."""
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

HERE = Path(__file__).parent
FILE = HERE / "chat_cases.json"
DAY = date(2027, 1, 1)


def _freeze(setattr_):
    import app.clock
    real = app.clock.today
    for m in list(sys.modules.values()):
        if getattr(m, "__name__", "").startswith("app.") or getattr(m, "__name__", "") == "app":
            for k, v in list(vars(m).items()):
                if v is real:
                    setattr_(m, k, lambda: DAY)


def _asker():
    from fastapi.testclient import TestClient

    from app.api.main import create_app
    c = TestClient(create_app(hybrid=False), raise_server_exceptions=False)
    small, statement = c.get("/api/ledger/sample").json(), c.get("/api/sample").json()["text"]
    shop = json.loads((HERE / "general_store_book.json").read_text())

    def ask(case):
        r = c.post("/api/chat", json={"message": case["message"], "history": case.get("history", []), "book": shop if case.get("shop") else small, "free_only": True,
                                      "statements": [{"name": "s.csv", "text": statement}]})
        assert r.status_code == 200, case["message"]
        out = r.json()
        p = out["pending"]
        if p:
            return {"slip": p["action"], **{k: v for k, v in p["data"].items() if k in ("sku", "qty", "party", "rate", "total", "amount", "method", "paid_from", "category", "date", "name", "customer", "reason", "unit", "reverses") and v not in ("", None)}}
        figures = re.findall(r"₹[\d,]+(?:\.\d+)?", out["reply"].split("\n")[0])
        return {"slip": None, "looked_up": sorted({t["name"] for t in out["tool_calls"] if t["name"] != "prepare_entry"}), "figures": figures[:3]}
    return ask


@pytest.fixture(scope="module")
def answers():
    patch = pytest.MonkeyPatch()
    import app.api.main  # noqa: F401  everything that reads the clock is loaded first
    import app.chat.asks, app.chat.period_rules, app.overview  # noqa: E401, F401
    _freeze(patch.setattr)
    cases = json.loads(FILE.read_text())["cases"]
    ask = _asker()
    got = [(c, ask(c)) for c in cases]
    patch.undo()
    return got


def test_no_message_changed_meaning(answers):
    changed = [f"{c['message']!r}: was {c['want']}, now {got}" for c, got in answers if got != c["want"]]
    assert not changed, "\n".join(changed[:30])


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    import app.api.main, app.chat.asks, app.chat.period_rules, app.overview  # noqa: E401, F401
    _freeze(setattr)
    data = json.loads(FILE.read_text())
    ask = _asker()
    for c in data["cases"]:
        c["want"] = ask(c)
    FILE.write_text(json.dumps(data, ensure_ascii=False, indent=0))
    print(len(data["cases"]), "cases written")
