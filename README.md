# Cashflow Copilot

A chat assistant that answers questions about a small business's cash position,
upcoming inflows/outflows and short-term forecast, grounded in real transaction data.

Plan: https://claude.ai/artifact/JfTdmWzowws9oofoYvpfKT

## Structure
- `backend/` — Python (FastAPI). `app/importers` parse statements, `app/engine` computes cashflow, `app/api` serves the chat.
- `frontend/` — Next.js chat UI (Phase 3).
- `data/samples/` — masked sample statements (git-ignored).
- `docs/` — spec and decisions.

## Principle
The LLM explains; the engine computes. Every number shown to a user comes from tested code.

## Setup
1. Copy `.env.example` to `.env` and add your own keys (never commit `.env`).
2. Backend (Python 3.10+):
   ```bash
   cd backend
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   pytest -q                                   # run the tests
   python -m app.cli tests/fixtures/hdfc_style.csv   # try the importer
   python -m app.chat tests/fixtures/hdfc_style.csv  # chat in the terminal (needs API key)
   uvicorn app.api.main:app --reload                 # run the HTTP API on :8000
   ```

3. Frontend (Node 20+), in a second terminal:
   ```bash
   cd frontend
   cp .env.example .env.local
   npm install
   npm run dev                                   # http://localhost:3000
   ```

## Chat API
- `POST /sessions` → `{session_id}`
- `POST /sessions/{id}/statements` (multipart `file`, CSV) → import report
- `POST /chat` `{session_id, message}` → `{reply, tool_calls}`

## Status
- Phase 1 (data foundation): CSV importer for HDFC / ICICI / amount+Dr/Cr layouts,
  rule-based categoriser, first summary functions. PDF statements next, once real
  samples arrive. Test fixtures are synthetic.
- Phase 3 (chatbot) started early: Claude tool-use agent with 5 cashflow tools,
  guardrail system prompt, terminal chat, FastAPI endpoints and a Next.js chat UI
  (upload statements, suggested questions, "figures from your data" panel).
