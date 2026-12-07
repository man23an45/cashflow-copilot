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
): Promise<{ reply: string; tool_calls: ToolCall[]; provider: string; mode?: "free" | "ai" | "fallback" }> {
  return request("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      statements: statements.map((s) => ({ name: s.name, text: s.text })),
      history,
    }),
  });
}
