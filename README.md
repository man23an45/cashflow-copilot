# Cashflow Copilot

A chatbot that lets small-business owners, storekeepers and accountants manage
**stock and payments** by simply asking, and understand **cash flow** from bank
statements. It answers from the business's own records and saves new entries only
after the user confirms them.

## What it does (from the pitch document)
| # | Requirement | Where |
|---|---|---|
| F1 | Answer stock and balance questions from stored records | `app/ledger/book.py`, `get_stock`, `get_balances` |
| F2 | Flag items below their reorder level | `low_stock()`, "Which items are running low?" |
| F3 | Record goods received, goods sold, customer/supplier payments | `prepare_receive/sale/payment` |
| F4 | Validate every entry (item/invoice exists, quantity/amount valid, type correct) | `LedgerError` checks |
| F5 | Show a summary; save only after explicit confirmation | `Pending` + `POST /api/ledger/confirm` (only save path) |
| F6 | Reject duplicate submissions; log every saved entry | fingerprint + 10-min window; `book.log` |
| F7 | Politely redirect out-of-scope questions | `OUT_OF_SCOPE` in `app/chat/ledger_rules.py`, AI prompt rule 11 |
| Next step | Collections help: who to follow up with, reminder drafts the owner approves | `follow_ups()`, `reminder_draft()` (never sends) |

Non-functional targets are tested in `backend/tests/test_acceptance.py`: 20/20
hand-checked figures (`tests/acceptance/ledger_expected.csv`), 0 saves without
confirmation, free-mode replies under 0.5 s.

Records live in the browser (localStorage) in this prototype and are sent with each
request; the server stores nothing. Sample data is synthetic.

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
- `GET /api/ledger/sample` → synthetic shop records
- `POST /api/overview` `{book, statements, as_of?, min_balance?}` → Today figures (read only): needs attention, recent entries, cash position
- `POST /api/records` `{book, statements, as_of?, min_balance?}` → Records screens (read only): stock, parties and dues, entries log, statements and cash
- `POST /api/ledger/confirm` `{book, pending}` → saves a checked entry (409 if duplicate/changed)
- `GET /api/health` → status and active provider
- `GET /api/sample` → demo statement (synthetic)
- `POST /api/statements/parse` (multipart `file`) → import report and text
- `POST /api/chat` `{message, statements: [{name, text}], history}` → `{reply, tool_calls}`

**Two modes.** *Guest* (no account): the API stores nothing; the browser keeps
the book, statements and chat (localStorage) and sends them with each request.
*Signed in* (Supabase, once configured): send `Authorization: Bearer <Supabase
session token>` and `business_id`; the server loads that shop's book from
Postgres, checks membership, and saves confirmed entries in one transaction.

Signed-in only:
- `GET /api/me` → the user and their shops with role (owner / staff / accountant)
- `GET /api/book?business_id=` → the shop's book and statements (read only)
- `POST /api/statements/save` `{business_id, name, text}` · `POST /api/statements/remove` `{business_id}`
- `GET /api/chat/history?business_id=` · `POST /api/chat/clear` `{business_id}` → the one conversation, synced across your devices

## Accounts and storage (Stage B)

The marketing website (`website/`, separate Vercel project) signs people up;
this web app is where they then keep their shop's book. Both use the **same
Supabase project**, so one account works on both.

- Schema: `supabase/migrations/` (0001 from the website: owners, businesses,
  onboarding; 0002: members and roles, the shop book, statements, synced chat).
  Every table has row-level security keyed on membership. Browsers can only
  read the book; the API appends as role `cashflow_api`, with the user's claims,
  so RLS applies to its writes too. Nothing can be updated or deleted in the
  book (append-only).
- Tests: `backend/tests/test_storage.py` runs the migrations against a real
  Postgres (`TEST_DATABASE_URL`; CI starts one) and proves isolation between
  shops, read-only browsers, append-only tables, roles, exactly-once confirms
  under concurrency, `LEDGER_SECRET` enforcement, and that database figures
  match the engine.
- Settings: see `.env.example`. With `SUPABASE_DB_URL` set, the API refuses to
  sign or save entries until `LEDGER_SECRET` (≥ 32 characters) is set.
- Without any of these variables the app runs exactly as before (guest only).

Not done yet: bringing a device's guest records into an account (planned as an
import batch with a Confirm slip), phone OTP (needs an Indian SMS provider with
a DLT template), invites for staff and accountants (the roles exist).

## Status
Development phase complete (23 Dec 2026). Everything below is built, tested and pushed;
pieces marked *waiting* need something only the owner can provide.

- Data and engine: bank CSV import (HDFC / ICICI / amount+Dr/Cr), categoriser, recurring detection,
  30–180 day forecast with alerts, what-if scenarios.
- Chat: free mode + pluggable AI (Gemini, Claude, OpenAI-compatible), hybrid routing, figure check on AI replies.
- The book: stock in/out, credit sales, payments, counter sales (cash/UPI/card), expenses, new items,
  customers and suppliers, money owed from before, corrections (append-only reversals), spreadsheet import
  with preview and undo. Every save goes through a Confirm slip.
- Language: English, Hinglish (65+ tested phrasings) and Hindi voice (Devanagari is converted before the rules).
- Screens: Today (setup checklist, today so far, attention, cash), Chat, Records, Insights, Settings
  (people and invites, voice language), WhatsApp reminder share.
- Accounts: Supabase email sign-in, per-shop Postgres with RLS, owner/staff/accountant roles and invites.
  *Waiting:* the Supabase project (run migrations 0001–0005), then live sign-in testing.
- Website: live demo of the real app (free mode), pilot sign-up that hands the session to the app.
  *Waiting:* its own Vercel project.
- Tests: 374 backend tests (Postgres included), 32/32 hand-checked figures, a 43-check end-to-end journey
  on a fresh database, WCAG 2.2 AA checks at 360 px and desktop.
- *Waiting on samples:* PDF and UPI-app statements, Khatabook/Vyapar exports, categoriser tuning on real data.
- *Waiting on an SMS provider:* phone-number sign-in (MSG91 + DLT).
