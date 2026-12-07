# Cashflow Copilot

A chat assistant that answers questions about a small business's cash position,
regular payments and short-term forecast, grounded in its real bank statements.

Plan: https://claude.ai/artifact/JfTdmWzowws9oofoYvpfKT

## Principle
The chat layer explains; the engine computes. Every number shown to a user comes
from tested Python code, never from a language model's own arithmetic.

## Structure
- `backend/` — Python (FastAPI).
  - `app/importers` parse bank-statement CSVs and categorise transactions.
  - `app/engine` computes summaries, recurring payments, forecasts and what-if scenarios.
  - `app/chat` turns questions into tool calls: free rules mode, Claude, or any
    OpenAI-compatible model (Gemini, Groq, OpenRouter, Ollama).
  - `app/api` is a stateless HTTP API under `/api`.
- `frontend/` — Next.js chat UI.
- `vercel.json` — deploys both as one Vercel project (Vercel Services).

## Choosing the AI (or none)
Set `LLM_PROVIDER` in `.env` locally, or in Vercel → Project → Settings → Environment Variables.

| `LLM_PROVIDER` | Cost | Needs |
|---|---|---|
| *(unset)* / `rules` | Free, no AI | nothing; understands common questions only |
| `gemini` | Free tier, then paid | `GEMINI_API_KEY` (new `AQ.` keys work); `LLM_MODEL` optional |
| `groq` | Free tier, then paid | `GROQ_API_KEY` |
| `openrouter` | Free models available | `OPENROUTER_API_KEY` |
| `ollama` | Free, runs on your computer (local only) | Ollama running, `LLM_MODEL` |
| `anthropic` | Paid | `ANTHROPIC_API_KEY` |

**Hybrid mode (on by default when an AI is set):** questions free mode handles well
(balance, summaries, categories, forecasts, simple what-ifs) are answered instantly
for free; nuanced or follow-up questions go to the AI. Set `LLM_HYBRID=false` to
send everything to the AI.

If the AI service fails or hits its usage limit, the app answers in free mode instead of erroring.
See `backend/app/config.py` for all options.

## Run locally
```bash
# backend (Python 3.10+)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q
uvicorn app.api.main:app --reload --port 8000

# frontend (Node 20+), second terminal
cd frontend
npm install
npm run dev            # http://localhost:3000 (proxies /api to :8000)
```
Terminal chat without the UI: `python -m app.chat` (uses built-in sample data).

## API
- `GET /api/health` → status and active provider
- `GET /api/sample` → demo statement (synthetic)
- `POST /api/statements/parse` (multipart `file`) → import report and text
- `POST /api/chat` `{message, statements: [{name, text}], history}` → `{reply, tool_calls}`

The API stores nothing: the browser keeps statements and chat history (in
localStorage) and sends them with each question.

## Status
- Phase 1 data foundation: CSV import (HDFC / ICICI / amount+Dr/Cr layouts), categoriser.
- Phase 2 engine: recurring detection, 30–180 day forecast with alerts, what-if scenarios.
- Phase 3 chatbot: pluggable providers incl. free mode; web UI with forecast chart.
- Next: PDF statements, login and per-user storage (Phase 4).
