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
  name: string;
  text: string;
  imported: number;
  from: string | null;
  to: string | null;
  warnings: string[];
};

export type Turn = { role: "user" | "assistant"; content: string };

// Business records (stock, customers/suppliers, invoices, payments, log): kept in the browser.
export type Book = {
  business: string;
  items: { sku: string; name: string; unit: string; unit_note?: string; reorder_level: number | string }[];
  parties: { name: string; kind: "customer" | "supplier"; phone?: string }[];
  movements: { id: string; date: string; type: string; sku: string; qty: number | string; party?: string }[];
  invoices: { id: string; kind: "sale" | "purchase"; party: string; date: string; due: string; amount: number | string }[];
  payments: { id: string; date: string; direction: "in" | "out"; party: string; amount: number | string;
              allocations: { invoice: string; amount: number | string }[] }[];
  log: { id: string; at: string; action: string; summary: string }[];
};

export type Pending = {
  id: string; action: string; summary: string; lines: string[];
  data: Record<string, unknown>; fingerprint: string; signature: string;
};

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = body?.detail;
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${res.status})`, res.status);
  }
  return body as T;
}

export function health(): Promise<{ status: string; provider: string; hybrid?: boolean }> {
  return request("/api/health");
}

export async function parseStatement(file: File): Promise<Statement> {
  const form = new FormData();
  form.append("file", file);
  const r = await request<Statement & { name: string }>("/api/statements/parse", { method: "POST", body: form });
  return { name: r.name, text: r.text, imported: r.imported, from: r.from, to: r.to, warnings: r.warnings };
}

export async function sampleStatement(): Promise<{ name: string; text: string }> {
  return request("/api/sample");
}

export function sendMessage(
  message: string,
  statements: Statement[],
  history: Turn[],
  book: Book | null,
): Promise<{ reply: string; tool_calls: ToolCall[]; provider: string; mode?: "free" | "ai" | "fallback";
             pending?: Pending | null }> {
  return request("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      statements: statements.map((s) => ({ name: s.name, text: s.text })),
      history,
      book,
    }),
  });
}

export function sampleBook(): Promise<Book> {
  return request("/api/ledger/sample");
}

export function confirmEntry(book: Book, pending: Pending): Promise<{ book: Book; message: string; entry?: { id: string } }> {
  return request("/api/ledger/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ book, pending }),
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
            largest_customer_dues: { party: string; owes_you: Money }[] };
    follow_ups: { party: string; invoices: string[]; days_overdue: number; outstanding: Money }[];
    follow_up_count: number;
  };
  recent_entries: { id: string; at: string; action: string; summary: string }[];
  cash: null | {
    balance: Money; balance_on: string; forecast_days: number; end_balance: Money; lowest_balance: Money;
    lowest_on: string; goes_negative: boolean; min_balance_alert: Money | null; first_breach_on: string | null;
    chart: { date: string; balance: string }[]; assumptions: string[];
  };
};

type ReadBody = { book: Book | null; statements: Statement[]; min_balance?: number | null };
const readBody = ({ book, statements, min_balance }: ReadBody) => JSON.stringify({
  book, statements: statements.map((s) => ({ name: s.name, text: s.text })),
  min_balance: min_balance ?? null,
});

export function overview(body: ReadBody): Promise<Overview> {
  return request("/api/overview", { method: "POST", headers: { "Content-Type": "application/json" }, body: readBody(body) });
}

export type Records = {
  as_of: string;
  stock: { item: string; sku: string; quantity: string; unit: string; unit_note?: string; reorder_level: string;
           below_reorder_level: boolean;
           last_movement: null | { date: string; type: string; quantity: string; party?: string } }[];
  parties: { party: string; kind: "customer" | "supplier"; phone?: string; balance: Money; days_overdue: number;
             open_invoices: { invoice: string; date: string; due: string; amount: Money; paid: Money;
                              outstanding: Money; days_overdue: number }[] }[];
  dues: Overview["attention"] extends infer A ? (A extends { dues: infer D } ? D : never) | null : never;
  entries: { id: string; at: string; action: string; summary: string }[];
  cash: null | Record<string, Record<string, unknown>>;
};

export function records(body: ReadBody): Promise<Records> {
  return request("/api/records", { method: "POST", headers: { "Content-Type": "application/json" }, body: readBody(body) });
}
