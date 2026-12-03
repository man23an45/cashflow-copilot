// Thin client for the FastAPI backend (see backend/app/api/main.py).

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Money = { value: string; display: string };

export type ToolCall = {
  name: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
};

export type UploadReport = {
  imported: number;
  skipped_rows: number;
  warnings: string[];
  columns: Record<string, string>;
  total_loaded: number;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error(`Can't reach the backend at ${API_URL}. Is uvicorn running?`);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${res.status})`);
  }
  return body as T;
}

export function createSession(): Promise<{ session_id: string }> {
  return request("/sessions", { method: "POST" });
}

export function uploadStatement(sessionId: string, file: File): Promise<UploadReport> {
  const form = new FormData();
  form.append("file", file);
  return request(`/sessions/${sessionId}/statements`, { method: "POST", body: form });
}

export function sendMessage(
  sessionId: string,
  message: string,
): Promise<{ reply: string; tool_calls: ToolCall[] }> {
  return request("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, message }),
  });
}
