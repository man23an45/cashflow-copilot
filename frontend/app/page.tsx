"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { ForecastChart } from "@/components/ForecastChart";
import { ShopPanel } from "@/components/ShopPanel";
import { RichText } from "@/components/RichText";
import { ToolCalls } from "@/components/ToolCalls";
import {
  confirmEntry, health, parseStatement, sampleBook, sampleStatement, sendMessage,
  type Book, type Pending, type Statement, type ToolCall, type Turn,
} from "@/lib/api";

type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[]; mode?: "free" | "ai" | "fallback";
      pending?: Pending | null; pendingState?: "open" | "saving" | "saved" | "cancelled" | "failed" }
  | { role: "error"; text: string };

const SUGGESTIONS = [
  "How much stock of Basmati rice is left?",
  "Which items are running low?",
  "Record 20 cartons received from Patel Traders.",
  "Who has unpaid invoices?",
  "Record ₹15,000 received from Sharma Stores.",
  "Who should I follow up with today?",
];

const STATEMENT_SUGGESTIONS = [
  "How much cash do I have right now?",
  "Will I run short below ₹5 lakh in the next 60 days?",
  "What if Acme pays 20 days late?",
];

const STORE_KEY = "cashflow-copilot:v1";
const BOOK_KEY = "cashflow-copilot:book:v1";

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

function loadBook(): Book | null {
  try {
    const raw = localStorage.getItem(BOOK_KEY);
    if (raw) return JSON.parse(raw);
  } catch { /* ignore */ }
  return null;
}

function saveBook(book: Book | null) {
  try {
    if (book) localStorage.setItem(BOOK_KEY, JSON.stringify(book));
    else localStorage.removeItem(BOOK_KEY);
  } catch { /* ignore */ }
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
  const [book, setBook] = useState<Book | null>(null);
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
    const b = loadBook();
    if (b) {
      setBook(b);
      setReady(true);
    } else {
      sampleBook().then((sb) => { setBook(sb); saveBook(sb); })
        .catch(() => setNotice("Couldn't load the sample shop records."))
        .finally(() => setReady(true));
    }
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

  async function resetBook() {
    try {
      const sb = await sampleBook();
      setBook(sb);
      saveBook(sb);
      setMessages((m) => [...m, { role: "assistant", text: "Sample shop records reset to the starting point.", toolCalls: [] }]);
    } catch (e) {
      setNotice((e as Error).message);
    }
  }

  function setPendingState(index: number, state: "open" | "saving" | "saved" | "cancelled" | "failed") {
    setMessages((ms) => ms.map((m, i) => (i === index && m.role === "assistant" ? { ...m, pendingState: state } : m)));
  }

  async function confirm(index: number, pending: Pending) {
    if (!book) return;
    setPendingState(index, "saving");
    try {
      const res = await confirmEntry(book, pending);
      setBook(res.book);
      saveBook(res.book);
      setPendingState(index, "saved");
      setMessages((m) => [...m, { role: "assistant", text: "✅ " + res.message, toolCalls: [] }]);
    } catch (e) {
      setPendingState(index, "failed");
      setMessages((m) => [...m, { role: "error", text: (e as Error).message }]);
    }
  }

  function cancel(index: number) {
    setPendingState(index, "cancelled");
    setMessages((m) => [...m, { role: "assistant", text: "Cancelled. Nothing was saved.", toolCalls: [] }]);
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
      const res = await sendMessage(q, statements, history, book);
      setMessages((m) => [...m, {
        role: "assistant", text: res.reply, toolCalls: res.tool_calls, mode: res.mode,
        pending: res.pending ?? null, pendingState: res.pending ? "open" : undefined,
      }]);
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
          <p className="muted">Manage stock and payments by simply asking. Answers come from your own records.</p>
          {provider && (
            <span className={`badge ${provider === "rules" ? "" : "ai"}`}>
              {provider === "rules" ? "Free mode · no AI" : hybrid ? `Hybrid · free + ${provider}` : `AI: ${provider}`}
            </span>
          )}
        </div>

        {book && <ShopPanel book={book} onAsk={(q) => void ask(q)} onReset={() => void resetBook()} />}

        <section>
          <h2>Bank statements (optional)</h2>
          <label className={`drop ${uploading ? "busy" : ""}`}>
            <input ref={fileRef} type="file" accept=".csv,text/csv" multiple disabled={uploading || !ready}
                   onChange={(e) => void onFiles(e.target.files)} />
            {uploading ? "Importing…" : "Upload bank statement (CSV)"}
          </label>
          {!statements.length && (
            <button className="link" onClick={() => void useSample()} disabled={uploading || !ready}>
              Add a sample bank statement for cash-flow forecasts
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
          Your records stay in this browser and are sent only to answer your questions. Sample data
          is made up. Cashflow Copilot doesn&apos;t give tax, legal or investment advice.
        </p>
      </aside>

      <main className="chat">
        <div className="thread">
          {messages.length === 0 && (
            <div className="empty">
              <h2>Ask about your stock and payments</h2>
              <p className="muted">Try one of these, or type your own. Entries are saved only after you press Confirm.</p>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} disabled={!ready || !book || busy} onClick={() => void ask(s)}>{s}</button>
                ))}
                {statements.length > 0 && STATEMENT_SUGGESTIONS.map((s) => (
                  <button key={s} disabled={!ready || busy} onClick={() => void ask(s)}>{s}</button>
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
                {m.pending && (
                  <div className={`confirm ${m.pendingState}`}>
                    {m.pendingState === "open" && (
                      <>
                        <button className="primary small" onClick={() => void confirm(i, m.pending!)}>Confirm and save</button>
                        <button className="ghost small" onClick={() => cancel(i)}>Cancel</button>
                      </>
                    )}
                    {m.pendingState === "saving" && <span className="muted small">Saving…</span>}
                    {m.pendingState === "saved" && <span className="ok small">✓ Saved</span>}
                    {m.pendingState === "cancelled" && <span className="muted small">Cancelled, not saved</span>}
                    {m.pendingState === "failed" && <span className="warn">Not saved</span>}
                  </div>
                )}
                {m.toolCalls.some((c) => c.name === "draft_reminder" && typeof c.output.draft === "string") && (
                  <button className="ghost small" onClick={() => {
                    const d = m.toolCalls.find((c) => c.name === "draft_reminder")!.output.draft as string;
                    void navigator.clipboard?.writeText(d);
                  }}>Copy reminder</button>
                )}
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
                 placeholder="Ask about stock, payments or cash flow…"
                 disabled={busy} aria-label="Your question" />
          <button type="submit" disabled={!input.trim() || busy}>Send</button>
        </form>
      </main>
    </div>
  );
}
