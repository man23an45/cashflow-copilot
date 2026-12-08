# Phase 1 assessment: from chatbot to shop workspace

Date: 2026-12-08 · Scope: audit only, no code changed · Baseline: `main` at 781d9fd, 156 backend tests passing (including acceptance), CI green.

## 1. Architecture as found

Matches the master prompt §2.1, with these details:

- **Backend:** FastAPI app factory `create_app()` in `backend/app/api/main.py`. Routes: `GET /api/health`, `GET /api/ai-check`, `GET /api/sample`, `GET /api/ledger/sample`, `POST /api/ledger/confirm`, `POST /api/statements/parse`, `POST /api/chat`. Stateless: the browser sends the book, statements and the last 40 messages with every call.
- **Ledger** (`app/ledger/book.py`): `stock_of`, `last_movement`, `stock_report`, `low_stock`, `usual_supplier`, `open_invoices` (with `days_overdue`), `party_balance`, `balances_summary`, `follow_ups`, `reminder_draft`, `prepare_receive / prepare_sale / prepare_payment` → signed `Pending` → `commit()` (the only write).
- **Cash engine** (`app/engine/`): `summarise` (totals, `by_category`), `find_recurring`, `forecast` (1–180 days, alerts), `Change` for what-if. "Largest transactions" and the what-if runner live in the chat tool layer (`app/chat/tools.py`), not the engine.
- **Frontend:** one route (`app/page.tsx`, ~500 lines) holding all state: book, statements, messages and drafts in localStorage/sessionStorage. Components as listed in the prompt. Tokens at the top of `globals.css`. PWA manifest and icons.
- **Deploy:** Vercel Services; each push to `main` deploys.

## 2. Conflicts and gaps (not resolved; listed for the owner)

| # | Prompt says | Code / DESIGN.md says | Suggested resolution |
|---|---|---|---|
| C1 | AI failure falls back to free mode "and does not show an error" | The app falls back, but shows a calm notice ("The AI's usage limit has been reached for now…"). DESIGN.md §2.4 requires honest system status. | Keep the notice (no error styling). |
| C2 | Forecast "30–180 days" | Engine accepts 1–180 | No change; the prompt is describing typical use. |
| C3 | Statement upload "reachable from the composer" | Upload is in the records panel / drawer only | Add an attach control to the composer (frontend only). |
| C4 | Strings in one place for Hindi | Every component hard-codes English (~200 strings) | Move to `frontend/lib/strings/en.ts` during the shell work. |
| C5 | Settings: theme system / light / dark | Theme follows the system only | Add a `data-theme` override on `<html>`; tokens already split. |
| C6 | Settings: edit business name | The name lives inside the book; reminder drafts use it | Treat as a setting saved with the book, not a ledger entry (no slip). Owner to confirm. |
| C7 | Today composer moves into Chat "using a view transition" | One route today; state lives in `page.tsx` | Lift state into a client provider in the root layout so Today, Chat and Records share it; React `<ViewTransition>` / CSS view transitions per Next 16 docs. |
| C8 | Overview "close to reorder level" | No such rule exists; only `low_stock` (below reorder level) | Needs a defined margin (proposed: within 20% above reorder level) and a tested function. |
| C9 | "Today" uses dates | The ledger uses `date.today()`; the sample book has fixed dates, so overdue days grow every day | Accept (real behaviour), but acceptance tests already pin `as_of`; the overview endpoint must take `as_of` too. |
| C10 | AI "Suggestion" insights | Needs a new prompt path and tool use, which touches the chat layer (rule 3) | Phase 4 only, behind its own endpoint with tests; free mode shows none. |

## 3. Authentication and per-user storage options (§4)

What any option needs: a database (the book, statements and conversation move out of localStorage), the API verifying a session on every call, a one-time "bring this device's records into your account" import, and the stateless design kept by loading and saving the book per request inside the API (the engine functions stay pure).

| Option | Sign-in methods | Storage | Fit with Vercel + FastAPI | Trade-offs |
|---|---|---|---|---|
| **Supabase** (recommended) | Phone OTP, Google, email | Postgres with row-level security, Mumbai region | FastAPI verifies the Supabase JWT; Next uses `@supabase/ssr` | One vendor for auth and data. Built-in SMS providers are global (Twilio, Vonage, MessageBird, TextLocal); Indian providers such as MSG91 need its SMS hook. Free projects pause after a week of inactivity. |
| Firebase Auth + separate Postgres (e.g. Neon/Supabase DB) | Phone OTP, Google | Separate DB | FastAPI verifies Firebase ID tokens | Mature phone sign-in; SMS billed per message on the pay-as-you-go plan; two vendors to run. |
| Auth.js on Next + Postgres | Google easily; phone OTP is custom work with an SMS gateway | Separate DB | FastAPI must trust a shared JWT secret | Most code to own; no hosted OTP. |
| Clerk + Postgres | Phone, Google, email (hosted UI) | Separate DB | FastAPI verifies Clerk JWT | Fast to ship; India SMS pricing to confirm with Clerk before choosing. |

SMS OTP in India costs roughly ₹0.10–0.45 per delivered message and senders must register DLT templates (TRAI). WhatsApp authentication messages are cheaper where supported. Google sign-in has no per-message cost.

Until the owner chooses: guest / this-device mode stays exactly as now; auth screens may be designed behind an off flag (`NEXT_PUBLIC_AUTH_ENABLED`).

## 4. Figures for Today and Insights

| Figure | Existing function | New tested code needed |
|---|---|---|
| Low stock + usual supplier | `low_stock`, `usual_supplier` | — |
| Days since last stock in | `last_movement` | small helper to compute days |
| Close to reorder level | — | yes (margin rule, C8) |
| Dues to collect / to pay, overdue | `balances_summary`, `open_invoices` | overdue totals by age bucket (0–7 / 8–30 / 30+) |
| Follow-ups + reminder drafts | `follow_ups`, `reminder_draft` | — |
| Recent entries | `book.log` | — (read only) |
| Cash position and forecast alert | `forecast` (only when statements exist) | — |
| Recurring payments | `find_recurring` | — |
| Spending by category | `summarise().by_category` | — |
| Largest transactions | chat tool `get_largest_transactions` | move/reuse as an engine helper |
| What-if | `Change` + `ToolRunner.run_what_if` | — (form pre-fills the chat) |
| "Data too thin" messages | — | yes (months of statements, number of entries) |

Plan: one stateless `POST /api/overview {book, statements, as_of?}` and later `POST /api/insights`, both composed only from the functions above, each with tests against the sample book and statement.

## 5. Risks to confirm-before-save

1. **`LEDGER_SECRET` falls back to a public dev default** if it isn't set in Vercel, so a crafted request could sign its own pending entry. Low impact today (the browser owns the book anyway), important once books are stored server-side. **Action for the owner: add `LEDGER_SECRET` (a long random value) in Vercel → Settings → Environment Variables.**
2. **More screens, more entry points.** "Record goods in", "Draft reminder" and "Ask about this" on Today/Insights must only pre-fill the chat, never call `/api/ledger/confirm`. Will be enforced by a test that the confirm call exists in exactly one component.
3. **Slips across routes and tabs.** An open slip must survive moving between Today, Chat and Records (state in the shared provider) and two open tabs must not double-save; the server's fingerprint check (409 within 10 minutes) already covers the second case, and the UI must show it as "Already saved".
4. **Evidence panel** shows figures only; it must never render Confirm.

## 6. Open decisions (prompt §14)

Asked in chat; answers to be recorded in DESIGN.md's decisions log.

1. Authentication and storage provider and sign-in methods.
2. Home screen: Today with composer, or straight into Chat.
3. Conversation history: one per device, or multiple saved.
4. Navigation icons: none, or one named family.
5. AI insights: on request only, or precomputed.
6. Hindi: now, or kept ready.
