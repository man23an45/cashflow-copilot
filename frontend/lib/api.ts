// Client for the FastAPI backend (backend/app/api/main.py).
// Same-origin "/api" by default: Vercel routes it to the Python service, and
// `next dev` proxies it to localhost:8000 (see next.config.ts).

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export type Money = { value: string; display: string };

export type ToolCall = {
  name: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
};

export type Statement = {
  register?: boolean;                // the shop's own sales file, not a bank statement
  name: string;
  text: string;
  imported: number;
  from: string | null;
  to: string | null;
  warnings: string[];
};

export type Turn = { role: "user" | "assistant"; content: string };

// Business records (stock, customers/suppliers, invoices, payments, log): kept in the browser.
export type Software = "none" | "khatabook" | "vyapar" | "mybillbook" | "tally" | "zoho" | "other";
export type BooksMode = "copilot" | "mirror";
export type BookSetup = { software: Software; mode: BooksMode; upi_id?: string | null };

export type Book = {
  business: string;
  setup?: BookSetup;
  reversals?: { id: string; reverses: string }[];
  items: { sku: string; name: string; unit: string; unit_note?: string; reorder_level: number | string }[];
  parties: { name: string; kind: "customer" | "supplier"; phone?: string }[];
  movements: { id: string; date: string; type: string; sku: string; qty: number | string; party?: string }[];
  invoices: { id: string; kind: "sale" | "purchase"; party: string; date: string; due: string; amount: number | string }[];
  payments: { id: string; date: string; direction: "in" | "out"; party: string; amount: number | string;
              allocations: { invoice: string; amount: number | string }[] }[];
  cash_sales?: { id: string; date: string; amount: number | string; method: string; sku?: string;
                 qty?: number | string | null; customer?: string }[];
  expenses?: { id: string; date: string; amount: number | string; category: string; paid_from: string; note?: string }[];
  adjustments?: { id: string; date: string; kind: "sales_return" | "purchase_return" | "stock_loss" | "own_use" | "owner_in"; sku?: string;
                  qty?: number | string | null; restock?: boolean; party?: string; amount?: number | string | null }[];
  log: { id: string; at: string; action: string; summary: string; pending_id?: string }[];
};

export type Pending = {
  id: string; action: string; summary: string; lines: string[];
  data: Record<string, unknown>; fingerprint: string; signature: string;
};

export class ApiError extends Error {
  constructor(message: string, public status: number, /** the matching entry saved minutes ago, if that is why */ public duplicateOf?: string) { super(message); }
}

// Signed-in mode: the session token goes with every call and the server loads
// this shop's book itself (the browser's copy is only for display). Guest mode
// (no session) is unchanged: the browser sends its book with each request.
let signed: { token: string; businessId: string } | null = null;
export function setSigned(s: { token: string; businessId: string } | null) { signed = s; }
export function isSigned() { return signed !== null; }
/** The shop a tap was made in, to finish that tap later whatever is open by then. */
export type Where = { token: string; businessId: string };
export function signedHere(): Where | null { return signed; }
let renew: (() => Promise<string | null>) | null = null;
/** How to renew a sign-in that ran out (returns the new token, or null when the person must sign in again). */
export function onSessionExpired(fn: () => Promise<string | null>) { renew = fn; }
// The owner's reply language (Settings → Reply language): goes with chat, confirm and import.
let replyLang: "en" | "hinglish" = "en";
export function setReplyLang(l: "en" | "hinglish") { replyLang = l; }
const withShop = (o: Record<string, unknown>) =>
  signed ? { ...o, book: null, statements: [], business_id: signed.businessId } : o;

/** The request never reached the server (no signal, a dropped connection). Nothing was saved. */
export class NetworkError extends Error {
  constructor() { super("Can't reach the server. Check your connection and try again."); this.name = "NetworkError"; }
}

/** The server answered, but what came back was cut off or isn't from us (a hotel Wi-Fi page). For a save, it may or may not have gone through. */
export class BrokenReply extends NetworkError {}
/** It took longer than we wait. Not sent again by itself: the first one may still be working. */
export class TooSlow extends NetworkError {}

/** Which book a request goes to: the signed-in shop, or this device's guest book. */
export function currentShop(): string { return signed?.businessId ?? "guest"; }

// requests that write to the book: never sent twice automatically
const SAVES = ["/api/ledger/confirm", "/api/import/commit", "/api/books/", "/api/account", "/api/shops", "/api/invites",
  "/api/people/", "/api/statements/save", "/api/statements/remove", "/api/chat/clear", "/api/chat/slip", "/api/feedback"];

/** The reply and its body, read in full before the time is up (a body can stall after a quick start). */
async function fetchWithin(url: string, init: RequestInit, ms: number): Promise<{ res: Response; body: unknown }> {
  const ctl = new AbortController();
  let late = false;
  const timer = setTimeout(() => { late = true; ctl.abort(); }, ms);
  try {
    const res = await fetch(url, { ...init, signal: ctl.signal });
    const raw = await res.text();
    let body: unknown;
    try { body = JSON.parse(raw); } catch { body = undefined; }
    return { res, body };
  } catch (e) {
    throw late ? new TooSlow() : e;
  } finally { clearTimeout(timer); }
}

async function request<T>(path: string, init?: RequestInit, renewed = false): Promise<T> {
  let got: { res: Response; body: unknown };
  const headers = new Headers(init?.headers);
  if (signed && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${signed.token}`);
  // A phone network can drop a connection that was kept open between taps; a fresh one usually works.
  // So a request that cannot save anything twice is tried once more before we give up.
  const once = SAVES.some((p) => path.startsWith(p));
  const ms = path === "/api/chat" ? 35000 : 45000;             // the server gives the AI 22 s at most, then answers itself
  try {
    got = await fetchWithin(`${API_URL}${path}`, { ...init, headers }, ms);
  } catch (e) {
    if (once || e instanceof TooSlow) throw e instanceof TooSlow ? e : new NetworkError();
    try {
      await new Promise((r) => setTimeout(r, 600));
      got = await fetchWithin(`${API_URL}${path}`, { ...init, headers }, ms);
    } catch (again) {
      throw again instanceof TooSlow ? again : new NetworkError();
    }
  }
  const { res } = got;
  if (res.ok && (got.body === null || typeof got.body !== "object")) throw new BrokenReply();   // never treat it as an answer
  const body = (got.body ?? {}) as { detail?: unknown; duplicate_of?: unknown };
  if (!res.ok) {
    // refused before anything was done, so the same request is safe to send again with a renewed sign-in
    if (res.status === 401 && signed && renew && !renewed) {
      const shop = signed.businessId, token = await renew();
      if (token) {
        if (signed?.businessId === shop) signed = { token, businessId: shop };
        const again = new Headers(init?.headers);
        again.set("Authorization", `Bearer ${token}`);
        return request<T>(path, { ...init, headers: again }, true);
      }
    }
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new ApiError(res.status === 401 ? "Your sign-in has ended. Please sign in again."
      : res.status >= 500 ? "Something went wrong on our side. Please try again."
      : detail ?? "That didn't work. Please check it and try again.", res.status,
      typeof body?.duplicate_of === "string" ? body.duplicate_of : undefined);
  }
  return body as T;
}

export function health(): Promise<{ status: string; provider: string; hybrid?: boolean; ai_for_accounts?: boolean }> {
  return request("/api/health");
}

export async function parseStatement(file: File): Promise<Statement> {
  const form = new FormData();
  form.append("file", file);
  const r = await request<Statement & { name: string }>("/api/statements/parse", { method: "POST", body: form });
  return { name: r.name, text: r.text, imported: r.imported, from: r.from, to: r.to, warnings: r.warnings, register: r.register };
}

export async function sampleStatement(): Promise<{ name: string; text: string }> {
  return request("/api/sample");
}

/** A likely next message, as a button: pressing it says `say` in the chat. */
export type Tap = { label: string; say: string };
type ChatAnswer = { reply: string; tool_calls: ToolCall[]; provider: string; mode?: "free" | "ai" | "fallback"; outcome?: string; lost?: boolean; said?: string | null; replaces?: boolean; taps?: Tap[]; then?: Tap[]; asked?: string | null;
  pending?: Pending | null };

export async function sendMessage(
  message: string,
  statements: Statement[],
  history: Turn[],
  book: Book | null,
  via: "typed" | "voice" | "suggestion" = "typed",
): Promise<ChatAnswer> {
  const r = await request<ChatAnswer>("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(withShop({
      message,
      lang: replyLang,
      statements: statements.map((s) => ({ name: s.name, text: s.text })),
      history,
      book,
      via,
    })),
  });
  if (typeof r.reply !== "string" || (r.pending && !isSlip(r.pending))) throw new BrokenReply();
  return { ...r, tool_calls: Array.isArray(r.tool_calls) ? r.tool_calls.filter((c) => c && typeof c.name === "string" && !!c.output && typeof c.output === "object") : [] };
}

export function sendFeedback(body: string): Promise<{ ok: boolean }> {
  return request("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" },
                                    body: JSON.stringify({ body, business_id: signed?.businessId ?? null }) });
}

/** A book this app can open: checked before one is kept, and when one is read back. */
export function isBook(v: unknown): v is Book {
  const b = v as (Book & Record<string, unknown>) | null;
  return !!b && typeof b === "object" && typeof b.business === "string"
    && ["items", "parties", "movements", "invoices", "payments", "log"].every((k) => Array.isArray(b[k]));
}
export function isSlip(v: unknown): v is Pending {
  const p = v as Pending | null;
  return !!p && typeof p === "object" && typeof p.id === "string" && typeof p.action === "string" && Array.isArray(p.lines)
    && p.lines.every((l) => typeof l === "string");
}

export async function sampleBook(): Promise<Book> {
  const b = await request<Book>("/api/ledger/sample");
  if (!isBook(b)) throw new BrokenReply();
  return b;
}

/** `again`: the owner's second yes, naming the matching entry they were just shown. */
export async function confirmEntry(book: Book, pending: Pending, again?: string): Promise<{ book: Book; message: string; entry?: { id: string } }> {
  const r = await request<{ book: Book; message: string; entry?: { id: string } }>("/api/ledger/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(withShop({ book, pending, lang: replyLang, ...(again ? { again } : {}) })),
  });
  // "Saved" is only ever said for a book that came back whole and holds this entry
  if (!isBook(r.book) || !r.book.log.some((e) => e.pending_id === pending.id)) throw new BrokenReply();
  return r;
}

// ---- people in a shop (signed in) ---------------------------------------------------
export type People = {
  members: { user_id: string; email: string; role: "owner" | "staff" | "accountant"; you: boolean }[];
  invites: { id: string; email: string; role: "staff" | "accountant"; created_at: string }[];
  your_role: string;
};
export function people(): Promise<People> {
  return request(`/api/people?business_id=${encodeURIComponent(signed?.businessId ?? "")}`);
}
function postPeople<T>(path: string, body: Record<string, unknown>): Promise<T> {
  return request(path, { method: "POST", headers: { "Content-Type": "application/json" },
                         body: JSON.stringify({ business_id: signed?.businessId, ...body }) });
}
export const invitePerson = (email: string, role: "staff" | "accountant") =>
  postPeople<{ invite: { id: string; email: string; role: string } }>("/api/people/invite", { email, role });
export const revokeInvite = (id: string) => postPeople<{ ok: boolean }>("/api/people/revoke", { id });
export const removePerson = (id: string) => postPeople<{ ok: boolean }>("/api/people/remove", { id });

// ---- delete my account (signed in; cannot be undone) -----------------------------------
export function deleteAccount(): Promise<{ ok: boolean; shops_deleted: number; login_removed: boolean }> {
  return request("/api/account/delete", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify({ confirm: "DELETE" }) });
}

export type ImportPreview = {
  kind: "items" | "parties";
  rows: { row: number; name: string; status: "new" | "update" | "skip" | "error"; reason: string; detail?: string }[];
  counts: { new: number; update?: number; skip: number; error: number };
  pending: Pending | null;
  reply: string;
};

/** Check a spreadsheet against the book. Saves nothing; returns per-row status and one slip. */
export function importPreview(book: Book | null, filename: string, contentB64: string, move = false): Promise<ImportPreview> {
  return request("/api/import/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(signed ? { filename, content_b64: contentB64, business_id: signed.businessId, move, lang: replyLang }
                                : { filename, content_b64: contentB64, book, move, lang: replyLang }),
  });
}

/** Where the shop keeps its books (owner, or guest). A setting: no figure changes. */
export function booksSetup(book: Book | null, setup: BookSetup): Promise<{ book: Book }> {
  return request("/api/books/setup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(signed ? { ...setup, business_id: signed.businessId } : { ...setup, book }),
  });
}

/** A zip for TallyPrime or Zoho Books from the confirmed entries. Read only. */
export function exportBooks(book: Book | null, app: "tally" | "zoho", start: string, end: string):
    Promise<{ filename: string; content_b64: string }> {
  const range = { app, start: start || null, end: end || null };
  return request("/api/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(signed ? { ...range, business_id: signed.businessId } : { ...range, book }),
  });
}

// ---- Today and Records (read only; every figure computed by the backend) -----------

export type Overview = {
  as_of: string; business: string | null; has_book: boolean; has_statements: boolean;
  counts?: { items: number; parties: number; invoices: number; entries: number };
  attention: null | {
    low_stock: { item: string; quantity: string; unit: string; reorder_level: string; short_by: string;
                 usual_supplier: string; days_since_stock_in: number | null }[];
    low_stock_count: number;
    dues: { to_collect: Money; to_collect_overdue: Money; to_collect_overdue_count: number;
            to_pay: Money; to_pay_overdue: Money; to_pay_overdue_count: number;
            to_collect_oldest_days?: number; to_pay_oldest_days?: number;
            largest_customer_dues: { party: string; owes_you: Money }[] };
    follow_ups: { party: string; invoices: string[]; days_overdue: number; outstanding: Money }[];
    follow_up_count: number;
  };
  today?: { sales_total: Money; sales_paid_now: Money; sales_on_credit: Money; expenses_total: Money;
           counts: { counter_sales: number; credit_invoices: number; expenses: number; returns?: number; taken_home?: number };
           returned_total?: Money; sales_after_returns?: Money; taken_home?: Money };
  yesterday?: { sales_total: Money };
  recent_entries: { id: string; at: string; action: string; summary: string; reversed_by?: string | null }[];
  cash: null | {
    balance: Money; balance_on: string; forecast_days: number; end_balance: Money; lowest_balance: Money;
    lowest_on: string; goes_negative: boolean; min_balance_alert: Money | null; first_breach_on: string | null;
    chart: { date: string; balance: string }[]; assumptions: string[];
  };
};

type ReadBody = { book: Book | null; statements: Statement[]; min_balance?: number | null };
const readBody = ({ book, statements, min_balance }: ReadBody) => JSON.stringify(withShop({
  book, statements: statements.map((s) => ({ name: s.name, text: s.text })),
  min_balance: min_balance ?? null,
}));

export type Brief = {
  as_of: string; heading: string; text: string;
  parts: { key: string; title: string; lines: string[]; stale?: boolean }[];
};

/** Morning summary (read only): what needs the owner today, worded in their reply language. */
export function brief(body: ReadBody): Promise<Brief> {
  const b = JSON.parse(readBody(body));
  return request("/api/brief", { method: "POST", headers: { "Content-Type": "application/json" },
                                 body: JSON.stringify({ ...b, lang: replyLang }) });
}

export function overview(body: ReadBody): Promise<Overview> {
  return request("/api/overview", { method: "POST", headers: { "Content-Type": "application/json" }, body: readBody(body) });
}

export type Records = {
  as_of: string;
  stock: { item: string; sku: string; quantity: string; unit: string; unit_note?: string; reorder_level: string;
           below_reorder_level: boolean;
           last_movement: null | { date: string; type: string; quantity: string; party?: string } }[];
  parties: { party: string; kind: "customer" | "supplier"; phone?: string; balance: Money; advance?: Money; days_overdue: number;
             open_invoices: { invoice: string; date: string; due: string; amount: Money; paid: Money;
                              outstanding: Money; days_overdue: number }[] }[];
  dues: Overview["attention"] extends infer A ? (A extends { dues: infer D } ? D : never) | null : never;
  entries: { id: string; at: string; action: string; summary: string; reversed_by?: string | null }[];
  cash: null | Record<string, Record<string, unknown>>;
};

type ItemPace = { item: string; unit: string; sold_30d: string; in_stock: string; days_left: number | null };
export type Insights = {
  as_of: string; has_book: boolean;
  week: null | { sales: Money; expenses: Money; previous_sales: Money; change_pct: string | null; paid_now: Money; on_credit: Money; returned?: Money | null };
  days: { date: string; sales: Money; expenses: Money }[];
  top_items: ItemPace[]; runs_out_soon: ItemPace[];
  slow_payers: { party: string; amount: Money; oldest_days: number; invoices: number }[];
  expenses_month: { category: string; amount: Money }[]; expenses_month_total?: Money;
};
export function insights(body: ReadBody): Promise<Insights> {
  return request("/api/insights", { method: "POST", headers: { "Content-Type": "application/json" }, body: readBody(body) });
}

export function records(body: ReadBody): Promise<Records> {
  return request("/api/records", { method: "POST", headers: { "Content-Type": "application/json" }, body: readBody(body) });
}

// ---- signed-in only ------------------------------------------------------------

export type Shop = { id: string; name: string; role: "owner" | "staff" | "accountant"; shop_type: string | null; tracking: string[] };
export type Me = { user: { id: string; email: string; name: string | null }; businesses: Shop[]; onboarding_step: string | null };

export function me(token: string): Promise<Me> {
  return request("/api/me", { headers: { Authorization: `Bearer ${token}` } });
}

export function shopBook(businessId: string): Promise<{ book: Book; role: Shop["role"]; statements: { name: string; text: string }[] }> {
  return request(`/api/book?business_id=${encodeURIComponent(businessId)}`);
}

export function saveStatement(name: string, text: string): Promise<{ id: string }> {
  return request("/api/statements/save", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ business_id: signed?.businessId, name, text }),
  });
}

/** `ago`: seconds since it was pressed, when it is finished later. Whatever was added after that stays. */
const inShop = (at: Where, ago = 0, name?: string): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${at.token}` },
  body: JSON.stringify({ business_id: at.businessId, ago, ...(name ? { name } : {}) }),
});
export function removeShopStatements(at: Where, ago = 0, name?: string): Promise<{ removed: number }> {
  return request("/api/statements/remove", inShop(at, ago, name));
}
/** The app is being closed: send the removal in a way the browser finishes after the page is gone. */
export function removeOnLeaving(what: "chat" | "statements", at: Where, ago: number, name?: string): void {
  try {
    void fetch(`${API_URL}${what === "chat" ? "/api/chat/clear" : "/api/statements/remove"}`,
               { ...inShop(at, ago, name), keepalive: true }).catch(() => undefined);
  } catch { /* an old browser: it is finished the next time the app opens */ }
}
/** Keep an import's slip in the synced chat (nothing is saved in the book). */
export function keepSlip(text: string, pending: Pending): Promise<{ kept: boolean }> {
  return request("/api/chat/slip", { method: "POST", headers: { "Content-Type": "application/json" },
                                     body: JSON.stringify({ business_id: signed?.businessId, text, pending }) });
}

/** Keep a cancel with the shop, so the slip is closed on the owner's other devices too. */
export function cancelSlip(slip: string, changed = false): Promise<{ cancelled: boolean; saved: string | null }> {
  return request("/api/chat/slip/cancel", { method: "POST", headers: { "Content-Type": "application/json" },
                                            body: JSON.stringify({ business_id: signed?.businessId, slip, changed }) });
}

export function chatHistory(): Promise<{ messages: Record<string, unknown>[] }> {
  return request(`/api/chat/history?business_id=${encodeURIComponent(signed?.businessId ?? "")}`);
}

export function clearChat(at: Where, ago = 0): Promise<{ cleared: number }> {
  return request("/api/chat/clear", inShop(at, ago));
}
