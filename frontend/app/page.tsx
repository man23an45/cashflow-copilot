"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { ForecastChart } from "@/components/ForecastChart";
import { RichText } from "@/components/RichText";
import { ToolCalls } from "@/components/ToolCalls";
import {
  health, parseStatement, sampleStatement, sendMessage,
  type Statement, type ToolCall, type Turn,
} from "@/lib/api";

type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[]; mode?: "free" | "ai" | "fallback" }
  | { role: "error"; text: string };

const SUGGESTIONS = [
  "How much cash do I have right now?",
  "How did last month go overall?",
  "What are my recurring payments?",
  "Will I run short below ₹5 lakh in the next 60 days?",
  "What if Acme pays 20 days late?",
  "What were my biggest expenses?",
];

const STORE_KEY = "cashflow-copilot:v1";

function load(): { statements: Statement[]; messages: Message[] } {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) return JSON.parse(raw);
  } catch { /* storage unavailable or corrupt */ }
  return { statements: [], messages: [] };
}

function save(statements: Statement[], messages: Message[]) {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify({ statements, messages: messages.slice(-40) }));
  } catch { /* quota or private mode: keep working in memory */ }
}

function chartFrom(calls: ToolCall[]) {
  const f = [...calls].reverse().find((c) => c.name === "get_forecast" && Array.isArray(c.output.chart));
  if (!f) return null;
  const alert = f.output.min_balance_alert as { value: string } | null;
  return { points: f.output.chart as { date: string; balance: string }[], alert: alert ? Number(alert.value) : null };
}

function fmtRange(s: Statement) {
  if (!s.from || !s.to) return "";
  const f = (d: string) => new Date(d + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "2-digit" });
  return `${f(s.from)} – ${f(s.to)}`;
}

export default function Home() {
  const [ready, setReady] = useState(false);
  const [statements, setStatements] = useState<Statement[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [provider, setProvider] = useState<string | null>(null);
  const [hybrid, setHybrid] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const saved = load();
    setStatements(saved.statements);
    setMessages(saved.messages);
    setReady(true);
    health()
      .then((h) => { setProvider(h.provider); setHybrid(!!h.hybrid); })
      .catch(() => setNotice("Can't reach the server right now."));
  }, []);

  useEffect(() => { if (ready) save(statements, messages); }, [ready, statements, messages]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  async function onFiles(files: FileList | null) {
    if (!files) return;
    setUploading(true);
    setNotice(null);
    for (const file of Array.from(files)) {
      try {
        const st = await parseStatement(file);
        setStatements((l) => [...l.filter((x) => x.name !== st.name), st]);
      } catch (e) {
        setNotice(`${file.name}: ${(e as Error).message}`);
      }
    }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
  }

  async function useSample() {
    setUploading(true);
    setNotice(null);
    try {
      const s = await sampleStatement();
      const st = await parseStatement(new File([s.text], s.name, { type: "text/csv" }));
      setStatements([st]);
      setMessages([]);
    } catch (e) {
      setNotice((e as Error).message);
    }
    setUploading(false);
  }

  function clearAll() {
    setStatements([]);
    setMessages([]);
    setNotice(null);
  }

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    const history: Turn[] = messages
      .filter((m): m is Exclude<Message, { role: "error" }> => m.role !== "error")
      .map((m) => ({ role: m.role, content: m.text }))
      .slice(-12);
    setInput("");
    setMessages((m) => [...m, { role: "user", text: q }]);
    setBusy(true);
    try {
      const res = await sendMessage(q, statements, history);
      setMessages((m) => [...m, { role: "assistant", text: res.reply, toolCalls: res.tool_calls, mode: res.mode }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "error", text: (e as Error).message }]);
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(input);
  }

  const total = statements.reduce((n, s) => n + s.imported, 0);
  const isSample = statements.length === 1 && statements[0].name.startsWith("sample-statement");

  return (
    <div className="shell">
      <aside className="sidebar">
        <div>
          <h1>Cashflow Copilot</h1>
          <p className="muted">Ask about your money in plain language. Answers use only your statements.</p>
          {provider && (
            <span className={`badge ${provider === "rules" ? "" : "ai"}`}>
              {provider === "rules" ? "Free mode · no AI" : hybrid ? `Hybrid · free + ${provider}` : `AI: ${provider}`}
            </span>
          )}
        </div>

        <section>
          <h2>Statements</h2>
          <label className={`drop ${uploading ? "busy" : ""}`}>
            <input ref={fileRef} type="file" accept=".csv,text/csv" multiple disabled={uploading || !ready}
                   onChange={(e) => void onFiles(e.target.files)} />
            {uploading ? "Importing…" : "Upload bank statement (CSV)"}
          </label>
          {!statements.length && (
            <button className="link" onClick={() => void useSample()} disabled={uploading || !ready}>
              No statement handy? Try sample data
            </button>
          )}
          {statements.length > 0 && (
            <ul className="files">
              {statements.map((f) => (
                <li key={f.name}>
                  <span className="file-name">{f.name}</span>
                  <span className="muted small">{f.imported} transactions · {fmtRange(f)}</span>
                  {f.warnings.map((w, j) => <span key={j} className="warn">{w}</span>)}
                </li>
              ))}
            </ul>
          )}
          {statements.length > 0 && (
            <p className="muted small">
              {total} transactions loaded · <button className="link inline" onClick={clearAll}>clear</button>
            </p>
          )}
          {isSample && <p className="muted small">Sample data is made up: a small Bengaluru agency, Sep–Nov 2026.</p>}
        </section>

        {notice && <p className="warn">{notice}</p>}

        <p className="muted small disclaimer">
          Your statements stay in this browser and are sent only to answer your questions. Cashflow
          Copilot explains your cash flow; it doesn&apos;t give tax, legal or investment advice.
        </p>
      </aside>

      <main className="chat">
        <div className="thread">
          {messages.length === 0 && (
            <div className="empty">
              <h2>{statements.length ? "What would you like to know?" : "Upload a statement or try the sample data"}</h2>
              {!statements.length && (
                <button className="primary" onClick={() => void useSample()} disabled={uploading || !ready}>
                  Try with sample data
                </button>
              )}
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} disabled={!ready || !statements.length || busy} onClick={() => void ask(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => {
            if (m.role === "user") return <div key={i} className="msg user">{m.text}</div>;
            if (m.role === "error") return <div key={i} className="msg error">{m.text}</div>;
            const chart = chartFrom(m.toolCalls);
            return (
              <div key={i} className="msg assistant">
                <RichText text={m.text} />
                {chart && <ForecastChart points={chart.points} alert={chart.alert} />}
                <ToolCalls calls={m.toolCalls} />
                {m.mode === "free" && provider !== "rules" && <div className="answered-by">⚡ Instant answer · free mode</div>}
                {m.mode === "ai" && <div className="answered-by">✦ Answered by AI ({provider})</div>}
              </div>
            );
          })}
          {busy && <div className="msg assistant typing">Checking your numbers…</div>}
          <div ref={endRef} />
        </div>

        <form className="composer" onSubmit={onSubmit}>
          <input value={input} onChange={(e) => setInput(e.target.value)}
                 placeholder={statements.length ? "Ask about your cash flow…" : "Upload a statement first"}
                 disabled={busy} aria-label="Your question" />
          <button type="submit" disabled={!input.trim() || busy}>Send</button>
        </form>
      </main>
    </div>
  );
}
