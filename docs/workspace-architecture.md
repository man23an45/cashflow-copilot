# Phase 2: workspace architecture

Date: 2026-12-08 · Follows `docs/phase1-assessment.md` and the owner's decisions (DESIGN.md decisions log, 2026-12-08). Review mockup: Today (phone) and Chat with evidence (desktop), drawn from real sample output.

## Routes (Next 16 App Router)

| Route | Screen | Notes |
|---|---|---|
| `/` | Today | Home. Greeting, composer, Check / Record rows, Needs attention, Cash position, Recent entries. |
| `/chat` | Chat workspace | Today's composer hands its draft over with a view transition. One conversation per device. |
| `/records` → `/records/stock`, `/records/parties`, `/records/entries`, `/records/cash` | Records | The evidence: stock list, parties and dues, entries log, statements and forecast. `?entry=E0001`, `?item=…`, `?party=…` deep links. |
| `/insights` | Insights | Phase 4. Deterministic first; AI "Suggestions" only on request. |
| `/settings` | Settings | Business name, theme, alert level, AI mode (read only), data on this device. |
| `/signin` (+ OTP step), `/account` | Account | Behind `NEXT_PUBLIC_AUTH_ENABLED`, off until Supabase is connected. |

All routes share `app/(workspace)/layout.tsx`: a client `WorkspaceProvider` (book, statements, messages, open slips, draft, settings; localStorage as today) and the shell. View transitions use React's `<ViewTransition>` (no config in Next 16.3+), removed under reduced motion.

## Shell and navigation

- **Desktop (≥ 64rem):** left sidebar (Today, Chat, Records · N low, Insights, Settings) with Lucide icons beside every label; active item = weight + teal dot + teal wash (not colour alone; `aria-current="page"`). Mode badge and the "stays on this device" line at the foot.
- **Tablet (48–64rem):** sidebar collapses into the drawer; evidence panel opens as an overlay dialog.
- **Phone (< 48rem):** top bar (menu, screen title, Records · N low) + drawer holding the same nav; no bottom tab bar.
- Asking is one tap away everywhere: Today has the composer; Records and Insights rows carry "Ask about this", which opens Chat with the question pre-filled (never sent automatically, never saved).

## Components

Reuse: `Composer` (gains an attach-statement button), `EntrySlip`, `ToolCalls` (becomes the trigger for the evidence panel), `ForecastChart`, `RichText`, `CopyButton`, `ShareButton`, `UndoToast`, `ShopPanel` (split into Records sections).

New: `WorkspaceProvider`, `AppShell` / `NavList`, `EvidencePanel` (complementary region on desktop, `<dialog>` below 64rem; read-only, never renders Confirm), `TodayScreen` sections (`AttentionStock`, `AttentionDues`, `AttentionFollowUps`, `CashPosition`, `RecentEntries`), `LedgerRow` (the ruled row with right-aligned tabular figure), `EmptyState`, `Icon` (thin wrapper over `lucide-react`, `aria-hidden` always; icons never replace labels).

Strings: `frontend/lib/strings/en.ts`, a flat keyed object; components read `t.key`. Hindi later adds `hi.ts`.

## Tokens to add (globals.css token layer)

`--nav-width: 16rem` · `--evidence-width: 22.5rem` · `--icon-size: 1.25rem` · `--duration-panel: 180ms` · `--z-panel` · `--breakpoint-desktop: 64rem` (documented; media queries use the literal) · `--text-heading-sm` exists. No new colours.

## API contracts

`POST /api/overview` (built and tested in this phase): `{book?, statements?, as_of?, min_balance?}` →
`{as_of, business, has_book, has_statements, counts, attention: {low_stock[], low_stock_count, dues: {to_collect, to_collect_overdue, to_collect_overdue_count, to_pay, to_pay_overdue, to_pay_overdue_count, largest_customer_dues[]}, follow_ups[], follow_up_count}, recent_entries[], cash: null | {balance, balance_on, forecast_days, end_balance, lowest_balance, lowest_on, goes_negative, min_balance_alert, first_breach_on, chart[], assumptions[]}}`. Money is `{value, display}` as elsewhere. Read only; fingerprints never leave the server.

`POST /api/insights` (Phase 4): `{book?, statements?, as_of?}` → `{insights: [{id, kind, source: "records", title, figures[], evidence: [{type: "entry"|"invoice"|"item"|"transaction", id}], uncertainty?, action: {type: "ask"|"draft_reminder"|"record", prefill}}], missing: [{kind, message}]}`. `POST /api/insights/suggest` (AI, on request only) returns the same shape with `source: "suggestion"`, falls back to an empty list in free mode.

Auth (after the owner creates the Supabase project): every API route accepts an optional `Authorization: Bearer <Supabase JWT>`; FastAPI verifies it and loads/saves that user's book and statements; without it, guest mode works exactly as today.

## Confirm-before-save guard

A test will assert that `confirmEntry(` is called from exactly one component (`EntrySlip`'s owner) and that `EvidencePanel`, Today and Insights never import it.
