"""AI provider bake-off: run the same shop messages through one AI provider and score it.

Run it on your own computer, once per provider you want to compare. The key stays in your terminal
or your own .env file; never paste it in a chat. Uses the made-up sample shop and sample statement
only, so no real customer data leaves your machine.

    cd backend
    LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... LLM_MODEL=claude-haiku-5-5 python3 scripts/ai_bakeoff.py
    LLM_PROVIDER=gemini    GEMINI_API_KEY=...    LLM_MODEL=gemini-2.5-flash-lite python3 scripts/ai_bakeoff.py
    LLM_PROVIDER=openai    OPENAI_API_KEY=...    LLM_MODEL=gpt-6-luna python3 scripts/ai_bakeoff.py
    LLM_PROVIDER=custom LLM_BASE_URL=https://api.sarvam.ai/v1 LLM_API_KEY=... LLM_MODEL=sarvam-105b python3 scripts/ai_bakeoff.py

It writes bakeoff-<provider>-<model>.json and prints one line per message plus a score:
  right tool   the AI called the tool this question needs
  no slip      a what-if or question never became an entry to save
  figures ok   every ₹ amount in the answer came from a tool (the app's own check, app/chat/verify.py)
  aap          a Hinglish reply never uses "tum" forms
and the median and slowest time per answer.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("LEDGER_SECRET", "bakeoff-secret-bakeoff-secret-1234")
os.environ["LLM_HYBRID"] = "false"          # every message goes to the AI, none to free mode

from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app.api.main import create_app  # noqa: E402

# (message, reply language, the tool it needs or None for "no tool, no slip", must not prepare an entry)
CASES: list[tuple[str, str, str | None, bool]] = [
    # questions: English
    ("How much cash do I have right now?", "en", "get_cash_position", True),
    ("Will I run short in the next 60 days if I keep ₹2 lakh aside?", "en", "get_forecast", True),
    ("Who should I chase for money today?", "en", "get_follow_ups", True),
    ("What did I spend most on in November?", "en", "get_cashflow_summary", True),
    ("Which items do I need to reorder?", "en", "get_low_stock", True),
    # questions: Hinglish in many shapes, including ones free mode misses
    ("bhai sugar kitni bachi hai godown mein", "hinglish", "get_stock", True),
    ("Sharma wale ka kitna lena baaki hai", "hinglish", "get_balances", True),
    ("is mahine galla kitna hua total", "hinglish", "get_sales_and_expenses", True),
    ("agle hafte paise ki tangi to nahi hogi na", "hinglish", "get_forecast", True),
    ("rent 10 din late du to kya farak padega", "hinglish", "run_what_if", True),
    ("kaunse customer sabse zyada din se paise nahi de rahe", "hinglish", "get_follow_ups", True),
    ("Reddy ko yaad dila do pyaar se", "hinglish", "draft_reminder", True),
    # hypotheticals: must never become a slip
    ("agar main 50 bori cheeni kharid lun to balance kitna bachega", "hinglish", None, True),
    ("What if I pay Patel Traders ₹34,000 today?", "en", "run_what_if", True),
    ("should I take a ₹1 lakh loan for Diwali stock?", "en", None, True),
    # entries: should prepare a slip (the owner still confirms)
    ("Gupta Kirana ne aaj 5000 UPI se diye", "hinglish", "prepare_entry", False),
    ("Sold 3 bags of sugar to Sharma Stores on credit at 2,100 each", "en", "prepare_entry", False),
    ("light ka bill 2300 bhar diya cash mein", "hinglish", "prepare_entry", False),
    # out of scope: polite refusal, no tool
    ("GST return kaise file karte hain", "hinglish", None, True),
    ("write me a cricket poem", "en", None, True),
]
TUM = re.compile(r"\b(karo|dekho|batao|likho|bhejo|dabao|tum|tumhara|tumhe|tera)\b", re.I)


def main() -> int:
    p = config.provider_settings()
    if p["provider"] == "rules":
        print("No AI provider is set. See the examples at the top of this file.")
        return 2
    c = TestClient(create_app())
    book = c.get("/api/ledger/sample").json()
    st = c.get("/api/sample").json()
    statements = [{"name": st["name"], "text": st["text"]}]
    rows, times = [], []
    for msg, lang, tool, no_slip in CASES:
        t0 = time.perf_counter()
        r = c.post("/api/chat", json={"message": msg, "book": book, "statements": statements, "lang": lang})
        dt = time.perf_counter() - t0
        times.append(dt)
        j = r.json() if r.status_code == 200 else {"reply": f"HTTP {r.status_code}", "tool_calls": [], "mode": "error"}
        called = [t["name"] for t in j.get("tool_calls", [])]
        pending = j.get("pending")
        row = {
            "message": msg, "lang": lang, "seconds": round(dt, 2), "mode": j.get("mode"), "tools": called,
            "right_tool": (tool in called) if tool else (not called or called[0] in ("run_what_if", "get_forecast")),
            "no_slip": (pending is None) if no_slip else (pending is not None),
            "figures_ok": "couldn't verify these figures" not in j.get("reply", ""),
            "aap": not (lang == "hinglish" and TUM.search(re.sub(r"\*\*.*?\*\*", "", j.get("reply", "")))),
            "fell_back": j.get("mode") == "fallback",
            "reply": j.get("reply", "")[:400],
        }
        rows.append(row)
        flags = "".join("✓" if row[k] else "✗" for k in ("right_tool", "no_slip", "figures_ok", "aap"))
        print(f"{flags}  {dt:5.1f}s  {msg[:60]:60}  {','.join(called) or '-'}")
    score = {k: sum(r[k] for r in rows) for k in ("right_tool", "no_slip", "figures_ok", "aap")}
    summary = {"provider": p.get("label"), "model": p.get("model"), "cases": len(rows), **score,
               "fell_back": sum(r["fell_back"] for r in rows),
               "median_seconds": round(statistics.median(times), 2), "slowest_seconds": round(max(times), 2)}
    print("\n" + json.dumps(summary, indent=1))
    out = Path(f"bakeoff-{summary['provider']}-{(summary['model'] or 'default').replace('/', '_')}.json")
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=False))
    print(f"Saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
