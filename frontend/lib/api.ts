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
    throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status})`);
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
