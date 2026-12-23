# Stage A: delta audit for Master Prompt 2 (shop platform)

Date: 2026-12-09 · No code changed · Baseline `main` at 0c3a0ee (Phase 3), 168 backend tests, CI green, live on Vercel.

## 1. What the prompt needs that the code lacks

| Area | Today | Needed |
|---|---|---|
| Accounts | Sign-in screens behind `NEXT_PUBLIC_AUTH_ENABLED=false`; no backend | Supabase Auth (Google + email magic link first, phone OTP later), session handling, API JWT verification, membership check |
| Storage | Book, statements and chat in localStorage, sent with every call | Postgres (Mumbai) with RLS; storage adapter that loads a business into the existing `Book`; one-transaction commits; guest mode unchanged |
| Secrets | `LEDGER_SECRET` falls back to a public default | Refuse to sign/confirm with the default once storage is on |
| Landing | `/` is Today with a sample book | Signed-out first visit → landing; guests with records or "Try with a sample shop" → Today |
| Onboarding | None (sample book auto-loaded) | Shop name, owner name, shop type, tracking modes; opening position as slips; setup checklist on Today; Settings → Shop profile |
| Ledger | Goods in, sales (with items), payments in/out | `cash_sale`, `expense` (+ categories), `opening_due`, opening cash/bank, `correction`, payment method on entries, import batches and batch undo |
| Intent | Rules route by keyword; no explicit intent step | `classify()` → new entry · correction · question · what-if · unclear, tested on ≥ 60 phrasings |
| Questions | Stock, balances, follow-ups, statements, forecast, what-if | `sales_summary`, `expense_summary`, `top_items`, `period_compare`, each with period + coverage |
| Imports | Bank CSV only | Items, parties, opening dues, past bills, expenses from CSV/XLSX: mapping, preview, validation, duplicates, batch slip, undo, skipped-rows report |
| Today | Attention, cash (statements only), recent entries | This month vs last, cash in hand + bank with sources, ageing buckets, near-reorder, profit estimate (coverage), top insights |
| Insights | Not built | `/api/insights` (deterministic, five labels), Insights screen, `/api/insights/suggest` on request |
| Settings | Name, theme, alert, export, reset sample | Shop profile, Account, Members, Data and privacy (export, delete business, delete account) |

### Baseline problems found while probing free mode (fix in Stage D)

- "Can I afford to receive 20 bags of sugar?" produces a **slip** (hypothetical treated as an entry; nothing is saved without Confirm, but it breaks rule 11).
- "Received 5,000 from Sharma Stores" (no ₹, no "Record") is read as goods and asks "Which item?" instead of preparing a payment.
- "Ramesh owes me 8,000" answers the balances question; it should ask whether this is an opening due.
- Corrections ("that sale was 8 bags, not 10") are not understood.
- A failed save shows "Not saved" with the message but **no Retry on the slip** (prompt §5D asks for Retry).

## 2. Schema (Supabase Postgres, Mumbai) and how it maps to `Book`

All money `numeric(14,2)` (Python `Decimal`); business dates `date` in Asia/Kolkata; timestamps `timestamptz` (UTC). Every table has `business_id uuid not null references businesses(id) on delete cascade` and RLS.

| Table | Key columns | `Book` model |
|---|---|---|
| `businesses` | id, name, owner_name, shop_type (check list), tracking (text[]: stock, udhaar, sales_expenses, bank), gstin (stored only), address, phone, settings jsonb, created_at | `Book.business` + new `Book.profile` |
| `business_members` | business_id, user_id → auth.users, role check in ('owner') v1, created_at; PK (business_id, user_id) | — (authorisation) |
| `business_counters` | business_id PK, next_entry int, next_movement, next_invoice, next_payment… | id generation inside commit (row lock) |
| `items` | business_id, sku, name, unit, unit_note, reorder_level ≥ 0, purchase_rate, sale_rate (nullable), aliases text[]; unique (business_id, sku), unique (business_id, lower(name)) | `Item` (+ rates) |
| `parties` | business_id, name, kind check in ('customer','supplier','lender'?), phone; unique (business_id, lower(name), kind) | `Party` |
| `movements` | business_id, id, date, type check in ('opening','received','sold','adjustment'), direction check in ('in','out') for adjustments, sku → items, qty > 0, rate, party, note, entry_id → entries | `Movement` (+ direction, rate) |
| `invoices` | business_id, id, kind check in ('sale','purchase'), party, date, due ≥ date, amount > 0, opening bool, credit_for (nullable, for corrections), entry_id | `Invoice` (+ opening, credit_for) |
| `payments` | business_id, id, date, direction in/out, party, amount > 0, method check in ('cash','upi','card','bank'), note, entry_id | `Payment` (+ method) |
| `allocations` | business_id, payment_id, invoice_id, amount > 0 | `Allocation` |
| `cash_sales` | business_id, id, date, amount > 0, method, customer (nullable), note, entry_id | new `CashSale` |
| `expense_categories` | business_id, name, is_default; unique (business_id, lower(name)) | new `Book.expense_categories` |
| `expenses` | business_id, id, date, category, amount > 0, paid_from check in ('cash','bank','upi','card'), note, entry_id | new `Expense` |
| `opening_balances` | business_id, account check in ('cash','bank'), amount ≥ 0, as_of, entry_id | new `OpeningBalance` |
| `entries` | business_id, id (E0001 per business), action, summary, fingerprint, pending_id, created_by → auth.users, created_at, reverses_entry_id (nullable), import_batch_id (nullable); unique (business_id, id), unique (business_id, pending_id) | `LogEntry` (+ who, links) |
| `import_batches` | business_id, id, source, file_name, mapping jsonb, counts jsonb, status check in ('saved','undone'), entry_id, undone_by_entry_id | new `ImportBatch` |
| `statements`, `statement_transactions` | business_id, name, uploaded_by, from/to; txn date, description, amount, balance, category | existing `Statement` / `Transaction` |
| `conversations`, `messages` | only if sync is chosen (decision 2) | — |

**Append-only:** `revoke update, delete` on all ledger tables from `authenticated` and `anon`; corrections and batch undo insert reversing rows. A whole-business delete (privacy) runs as a server function with the service role and cascades.

**RLS policy (every table):** `using (business_id in (select business_id from business_members where user_id = auth.uid()))`, the same `with check` for insert. Tests: user B gets zero rows and insert errors on business A, both through the API and directly in SQL with B's JWT claims.

**Duplicates:** a plain unique constraint cannot express "within 10 minutes". Proposal: `unique (business_id, pending_id)` (the same slip can only be saved once, which makes concurrent confirms give exactly one entry and one 409) **plus** a `pg_advisory_xact_lock(business, fingerprint)` and the existing 10-minute fingerprint check inside the commit transaction.

**Engine stays pure:** `app/storage/` loads a business into `Book` + statements, runs the unchanged functions, and writes the `commit()` result in one transaction. Threshold for moving reads to SQL aggregates: p95 load above **300 ms** or a book above **20,000 rows**; the Python engine stays the test oracle.

**API connects as the user:** each request runs `set local role authenticated; set local request.jwt.claims = …` inside its transaction, so RLS applies to API queries too, alongside the explicit membership check (rule 10).

## 3. Intent classification plan

New `app/chat/intent.py`: `classify(message, history) → {intent, confidence, reason}`, used before any entry is prepared, in both free and AI modes (the AI keeps `prepare_entry` but the server rejects a slip when the classifier says what-if or question).

- **What-if / question first:** "what if", "if … then", "should I", "can I (afford)", "could/would", "suppose", "agar", "kya hoga", "kitna bachega", any question mark with a future or conditional verb → never a slip.
- **Correction:** "was … not …", "wrong", "galat", "actually", "change/fix entry E00xx", "that sale/bill/payment" + a different number.
- **New entry:** past or present-perfect record verbs (sold, bought, received, got, paid, gave, spent; becha, kharida, aaya, diya, mila) or "record/add/note" + an amount or quantity.
- **Unclear:** record verb without amount, or both hypothetical and record signals → one short question with quick replies.
- Test set: ≥ 60 phrasings (≥ 12 per intent), including pairs like "I bought 50 cartons" / "What if I buy 50 cartons", "Paid ₹2,000 electricity" / "Should I pay ₹2,000 electricity now?", Hinglish variants.

## 4. Import formats

- **Files:** CSV (UTF-8 / UTF-8-SIG) and XLSX via `openpyxl` (pinned; read-only, values only). Limit **5 MB and 5,000 rows per file**, stated in the UI.
- **Templates (downloadable):** items + opening stock (name, unit, quantity, reorder level, purchase rate, sale rate); parties (name, customer/supplier, phone); opening dues (party, amount, date, due date, owes-me/I-owe); past bills (kind, party, date, item, qty, rate, amount); expenses (date, category, amount, paid from, note).
- **Mapping:** header synonyms in English and Hinglish (naam, maal, matra/qty, rate/bhav, udhaar/baki, tareekh/date), remembered per source name; the owner adjusts.
- **Validation:** the same `LedgerError` rules row by row; status words *Ready* / *Needs fixing* (with the reason) / *Duplicate* (fingerprint against the book and within the file).
- **Batch slip → Confirm → one `import_batch` entry**; undo = one reversing entry while nothing depends on it, otherwise the blocking entries are named. Skipped rows downloadable as CSV.
- **Fixtures:** merged/two-row headers, Hindi and Hinglish names, ₹ and commas, DD/MM/YYYY and DD-MM-YY dates, blank rows, trailing totals row.

## 5. Conflicts and gaps (not resolved; for the owner)

| # | Prompt says | Current decision / code | Proposal |
|---|---|---|---|
| K1 | Ship Google + email magic link first, phone OTP later | Decision 2026-12-08: phone OTP + Google | Sequence only: Google + email now, phone once DLT is ready |
| K2 | Signed-out `/` shows landing | Rule 12 and today's behaviour: guests land on Today with the sample shop | Device with guest records or a chosen sample → Today; brand-new visitor → landing |
| K3 | New signed-in shops | App auto-loads the sample book | Signed-in shops start empty (with onboarding); sample only in guest "Try" mode |
| K4 | "Failures keep the slip open with Retry" | Slip shows "Not saved" without Retry | Add Retry to failed slips (Stage D) |
| K5 | Cash position = bank + cash in hand | Bank comes only from statements; there is no opening bank balance | When statements exist, bank comes from them; otherwise from the opening balance + bank-paid entries, labelled with its source |
| K6 | Unique fingerprint "inside the window" as a constraint | Not expressible directly | `unique(pending_id)` + advisory-lock window check (§2) |
| K7 | AI column-mapping and AI suggestions | AI provider still not chosen; Gemini free tier exhausted and trains on data | Ship deterministic first; AI features wait for the provider choice |
| K8 | API near the database | Vercel functions run in Washington (iad1) by default; the database will be in Mumbai | Set the Python function region to `bom1` (Mumbai) in `vercel.json`; confirm the plan allows it |
| K9 | Delete my account (privacy) | — | Deleting an account also deletes businesses where the user is the only owner, after a typed confirmation |

## 6. Risks

1. **Confirm-before-save across new paths** (forms, imports, onboarding, migration): every one goes through `prepare_* → Pending → /api/ledger/confirm`; `check:confirm` widened to cover new screens; acceptance "zero saves without confirmation" extended to imports and onboarding.
2. **RLS mistakes** leak one shop to another: two-user tests in CI against a real Postgres (Supabase CLI), plus the API membership check.
3. **Latency** Vercel ↔ Mumbai and Python cold starts: region `bom1`, connection pooler (transaction mode), load measured per request.
4. **Hypotheticals becoming slips** (baseline bug above): the classifier gates slip creation server-side.
5. **Corrections** touch stock and dues: compensating rows only, with hand-checked acceptance figures before and after.
6. **Privacy:** customer names and phone numbers are personal data; DPDP's notice, consent and rights obligations apply from 13 May 2027. Privacy notice text needs legal review.
7. **Email magic-link delivery:** Supabase's built-in email has tight rate limits; a custom SMTP sender is needed before real users.

## 7. Things only the owner can do (exact steps)

1. **Supabase project:** supabase.com → New project → Region **South Asia (Mumbai)** → set a strong database password (keep it to yourself). Then in Project Settings copy: Project URL, publishable (anon) key, secret (service-role) key, and the connection string for the **transaction pooler**.
2. **Put them in Vercel yourself** (Project → Settings → Environment Variables, Production + Preview): `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL`. Same names in your local `.env`. Never paste keys in chat.
3. **`LEDGER_SECRET`** in Vercel: any long random text (e.g. run `openssl rand -hex 32` on your Mac).
4. **Google sign-in:** Google Cloud Console → APIs & Services → OAuth consent screen (External, app name Cashflow Copilot) → Credentials → Create OAuth client ID (Web) → Authorised redirect URI `https://<your-project-ref>.supabase.co/auth/v1/callback` → copy client ID and secret into Supabase → Authentication → Sign In / Providers → Google. In Supabase → Authentication → URL Configuration set Site URL `https://cashflow-copilot-tawny.vercel.app` and add `http://localhost:3000/**` to redirect URLs.
5. **Phone OTP (later):** MSG91 account → DLT registration on an operator portal (entity, sender ID/header, OTP content template) → share the DLT template ID and MSG91 template ID; the auth key goes into Vercel yourself.
6. **Email sender (before real users):** a transactional email provider account (any SMTP) → add its SMTP settings in Supabase → Authentication → Emails.
7. **Privacy notice:** review the draft text (ideally with a lawyer) before launch.

## 8. Open decisions (prompt §12)

Answered by the owner on 2026-12-09 (also in DESIGN.md's decisions log):

1. Members: owner, staff and accountant roles at launch. Owner and staff can Confirm; the accountant reads and exports.
2. Conversation: syncs across the owner's devices when signed in; guest stays per device.
3. Purchases without items: always ask which items.
4. Loans: left out of v1.
5. Shop types and default expense categories: the proposed list.
6. Landing language: English only at launch.
7. First import source: plain spreadsheets (templates + column mapping).

Still open: K10 below.

## 9. New conflict found after the audit

**K10. Two landing pages.** The project now also holds `claude/website-phase1-audit.md` from a separate session: a marketing website being built as its own app in `website/` (own Vercel service, honest closed `/register` page, not yet committed). Master Prompt 2 puts the landing page inside the app at `/` for signed-out visitors. Building both would duplicate the landing, sign-up and onboarding. Needs one answer before Stage B.

## 10. K10 resolved (2026-12-12) and Stage B status

Owner: both sites. The marketing website signs people up; the web app is the product they use afterwards. One Supabase project and one account.

Stage B built on `main` (switched off until the Supabase project exists):
- `supabase/migrations/0001_onboarding.sql` (identical to the website branch) and `0002_shop_book.sql`.
- API: Supabase token verification (JWKS or legacy secret), membership check, storage adapter, signed-in variants of chat / overview / records / confirm, `/api/me`, `/api/book`, statements, synced chat; `LEDGER_SECRET` enforced with storage on; region `bom1`.
- Web app: `/signin` (email code, Google when enabled), signed-in workspace on the server book, accountant read-only slips, "name your shop" when an account has none, sign out back to guest.
- Tests: 13 database tests (isolation, read-only browsers, append-only, roles, exactly-once confirms, secret, engine parity), all green with the 168 existing tests; browser run on a stand-in session at 360 px and desktop.

Still to do in Stage B: bring a device's guest records into an account (import batch with a Confirm slip); phone OTP (SMS provider + DLT); deploying the website as its own Vercel project (owner step).

2026-12-12: `website-phase2` merged into `main` (owner choice). Both sites now build from one codebase; `supabase/migrations/0001` was identical on both sides; DESIGN.md decision rows from both kept. CI builds the website too. One chat builds both from here.

## 11. Direction and roadmap (2026-12-18)

Agreed with the owner: Cashflow Copilot is the money assistant on top of how a shop already works, not another khata app. It answers what khata/billing apps don't (afford, chase, run short), understands Hinglish and voice, reads UPI and PDF statements, drafts WhatsApp reminders the owner sends, and can sit alongside Khatabook or Vyapar.

This changes one earlier decision: Hindi is no longer "kept ready, not built". Hinglish input is built for the pilot; voice follows. The landing page stays English.

**Phase 5 (pilot):** owner switches on accounts (Supabase, Vercel settings, website project, email sender), picks a paid AI tier, reviews the privacy notice and recruits 5–10 shops. Build before the pilot: cash sales and expenses, Hinglish understanding, new parties and old dues from chat, WhatsApp reminder share, shop setup and guest-record import.

**Phase 6 (v1, ordered by the pilot review):** voice input, UPI/PDF statements and Khatabook/Vyapar exports, spreadsheet import, staff invites and phone sign-in, Insights and the full-journey check (Stages F–G). The Notion board (tasks #32–#47) tracks each item.

## 12. Development phase complete (2026-12-23)

Built, tested and pushed (CI green): cash sales and expenses (#36), Hinglish with 65 tested phrasings and
Hindi voice (#37, #41), new parties, old dues and corrections (#38), WhatsApp reminder share (#39), shop
setup (#40), spreadsheet import with preview and undo (#43), Insights (#45), staff and accountant invites
(#47). Migrations 0003–0005 added. A full journey on a fresh Postgres passed 43/43 checks and found one bug
(old dues counted as sales), now fixed with a test.

Decision recorded: guest records are not copied into real accounts, because guest mode runs on the made-up
sample shop; real bank statements uploaded as a guest are offered to the shop instead.

Waiting on the owner: Supabase project with migrations 0001–0005 (#32), website Vercel project (#33), paid AI
tier (#26), masked statements and exports (#13), SMS provider for phone sign-in, privacy review (#35),
pilot shops (#34). Then live sign-up testing and the pilot.
