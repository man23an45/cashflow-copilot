"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Composer } from "@/components/Composer";
import { CopyButton, plainText } from "@/components/CopyButton";
import { EntrySlip, type SlipState } from "@/components/EntrySlip";
import { ForecastChart } from "@/components/ForecastChart";
import { ShopPanel } from "@/components/ShopPanel";
import { RichText } from "@/components/RichText";
import { ToolCalls } from "@/components/ToolCalls";
import { UndoToast, type Undo } from "@/components/UndoToast";
import {
  confirmEntry, health, parseStatement, sampleBook, sampleStatement, sendMessage,
  type Book, type Pending, type Statement, type ToolCall, type Turn,
} from "@/lib/api";

type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[]; mode?: "free" | "ai" | "fallback";
      pending?: Pending | null; pendingState?: SlipState; savedId?: string }
  | { role: "error"; text: string; retry?: string };

// Drawn from the shop's real daily jobs (pitch doc F1–F7), split the way an
// owner thinks: things to look up, and things to write in the book.
const CHECK_SUGGESTIONS = [
  "How much stock of Basmati rice is left?",
  "Which items are running low?",
  "Who has unpaid invoices?",
  "Who should I follow up with today?",
];
const RECORD_SUGGESTIONS = [
  "Record 20 cartons received from Patel Traders.",
  "Record ₹15,000 received from Sharma Stores.",
];

/** When an entry slip is shown, drop the lines it already lists from the reply text. */
const CONFIRM_LINE = "Please check this entry. **Nothing is saved until you press Confirm.**";
function withoutSlipLines(text: string, p?: Pending | null): string {
  if (!p) return text;
  const listed = new Set(p.lines.map((l) => `- ${l}`.trim()));
  return text.split("\n").filter((l) => !listed.has(l.trim()) && l.trim() !== CONFIRM_LINE)
    .join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

const STATEMENT_SUGGESTIONS = [
  "How much cash do I have right now?",
  "Will I run short below ₹5 lakh in the next 60 days?",
  "What if Acme pays 20 days late?",
];

const STORE_KEY = "cashflow-copilot:v1";
const DRAFT_KEY = "cashflow-copilot:draft";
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
  const [announce, setAnnounce] = useState("");
  const [undo, setUndo] = useState<Undo | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const drawerToggleRef = useRef<HTMLButtonElement>(null);
  const drawerCloseRef = useRef<HTMLButtonElement>(null);
  const closeUndo = useCallback(() => setUndo(null), []);

  useEffect(() => {
    const saved = load();
    setStatements(saved.statements);
    setMessages(saved.messages);
    try { setInput(sessionStorage.getItem(DRAFT_KEY) ?? ""); } catch { /* ignore */ }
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
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    endRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "end" });
  }, [messages, busy]);

  // keep an unsent draft across reloads in this tab
  useEffect(() => {
    try { sessionStorage.setItem(DRAFT_KEY, input); } catch { /* ignore */ }
  }, [input]);

  // mobile records drawer: move focus in, Escape closes, focus returns to the toggle
  useEffect(() => {
    if (!drawerOpen) return;
    drawerCloseRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") closeDrawer(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  function closeDrawer() {
    setDrawerOpen(false);
    drawerToggleRef.current?.focus();
  }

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

  function removeStatements() {
    const before = statements;
    setStatements([]);
    setUndo({ message: "Bank statements removed.", undo: () => setStatements(before) });
  }

  function newConversation() {
    const before = messages;
    setMessages([]);
    setDrawerOpen(false);
    setUndo({ message: "Started a new conversation.", undo: () => setMessages(before) });
  }

  async function resetBook() {
    const before = book;
    try {
      const sb = await sampleBook();
      setBook(sb);
      saveBook(sb);
      setUndo({
        message: "Sample records reset. Saved entries were removed.",
        undo: () => { setBook(before); saveBook(before); },
      });
    } catch (e) {
      setNotice(`Couldn't reset the records: ${(e as Error).message}`);
    }
  }

  function setPendingState(index: number, state: SlipState, savedId?: string) {
    setMessages((ms) => ms.map((m, i) => (i === index && m.role === "assistant" ? { ...m, pendingState: state, savedId } : m)));
  }

  async function confirm(index: number, pending: Pending) {
    if (!book) return;
    setPendingState(index, "saving");
    try {
      const res = await confirmEntry(book, pending);
      setBook(res.book);
      saveBook(res.book);
      setPendingState(index, "saved", res.entry?.id);  // the slip is stamped; no extra message
      setAnnounce(res.message);
    } catch (e) {
      setPendingState(index, "failed");
      const msg = `Not saved. ${(e as Error).message}`;
      setMessages((m) => [...m, { role: "error", text: msg }]);
      setAnnounce(msg);
    }
  }

  function cancel(index: number) {
    setPendingState(index, "cancelled");
    setAnnounce("Cancelled. Nothing was saved.");
  }

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    const history: Turn[] = messages
      .filter((m): m is Exclude<Message, { role: "error" }> => m.role !== "error")
      .map((m) => ({ role: m.role, content: m.text }))
      .slice(-12);
    if (text === input) setInput("");
    setDrawerOpen(false);
    setMessages((m) => {
      // retrying: drop the failed attempt (the question and its error) before asking again
      const e = m.findIndex((x) => x.role === "error" && x.retry === q);
      const cleaned = e < 0 ? m : m.filter((_, i) => i !== e && !(i === e - 1 && m[i].role === "user"));
      return [...cleaned, { role: "user", text: q }];
    });
    setBusy(true);
    setAnnounce("Working on your answer");
    try {
      const res = await sendMessage(q, statements, history, book);
      setMessages((m) => [...m, {
        role: "assistant", text: res.reply, toolCalls: res.tool_calls, mode: res.mode,
        pending: res.pending ?? null, pendingState: res.pending ? "open" : undefined,
      }]);
      const first = plainText(res.reply).split("\n")[0].slice(0, 160);
      setAnnounce(res.pending ? `Check the entry and press Confirm to save. ${first}` : `Answer: ${first}`);
    } catch (e) {
      // the question stays in the conversation with a Retry button, so nothing typed is lost
      const msg = `Couldn't get an answer. ${(e as Error).message}`;
      setMessages((m) => [...m, { role: "error", text: msg, retry: q }]);
      setAnnounce(msg);
    } finally {
      setBusy(false);
    }
  }

  const total = statements.reduce((n, s) => n + s.imported, 0);
  const isSample = statements.length === 1 && statements[0].name.startsWith("sample-statement");

  const badge = provider
    ? (provider === "rules" ? "Free mode · no AI" : hybrid ? `Hybrid · free + ${provider}` : `AI: ${provider}`)
    : null;

  return (
    <div className="shell">
      <header className="topbar">
        <h1>Cashflow Copilot</h1>
        <div className="topbar-actions">
          <button type="button" className="btn btn-quiet" onClick={newConversation} disabled={!messages.length}>
            New chat
          </button>
          <button type="button" ref={drawerToggleRef} className="btn btn-secondary btn-sm"
                  aria-expanded={drawerOpen} aria-controls="records" onClick={() => setDrawerOpen(true)}>
            Records
          </button>
        </div>
      </header>

      <aside id="records" className={`sidebar${drawerOpen ? " open" : ""}`} aria-label="Business records and settings">
        <button type="button" ref={drawerCloseRef} className="btn btn-secondary btn-sm sidebar-close" onClick={closeDrawer}>
          Close
        </button>
        <div className="sidebar-header">
          <h1>Cashflow Copilot</h1>
          <p className="secondary">Manage stock and payments by simply asking. Answers come from your own records.</p>
          {badge && <span className={`badge${provider === "rules" ? "" : " ai"}`}>{badge}</span>}
        </div>

        <button type="button" className="btn btn-secondary sidebar-new" onClick={newConversation} disabled={!messages.length}>
          New conversation
        </button>

        {book && <ShopPanel book={book} disabled={busy} onAsk={(q) => void ask(q)} onReset={() => void resetBook()} />}

        <section className="panel-section" aria-labelledby="statements-heading">
          <h2 id="statements-heading">Bank statements</h2>
          <p className="meta" style={{ margin: 0 }}>Optional. Add one for cash-flow forecasts.</p>
          <label className="upload" aria-busy={uploading}>
            <input ref={fileRef} type="file" accept=".csv,text/csv" multiple disabled={uploading || !ready}
                   className="sr-only" aria-describedby="upload-status"
                   onChange={(e) => void onFiles(e.target.files)} />
            {uploading ? "Importing…" : "Upload a statement (CSV)"}
          </label>
          <div id="upload-status" aria-live="polite">
            {notice && <p className="status-error" style={{ margin: 0 }}>{notice}</p>}
          </div>
          {!statements.length && (
            <button type="button" className="btn-link" onClick={() => void useSample()} disabled={uploading || !ready}>
              Use a sample statement
            </button>
          )}
          {statements.length > 0 && (
            <>
              <ul className="file-list">
                {statements.map((f) => (
                  <li key={f.name}>
                    <span className="file-name">{f.name}</span>
                    <span className="meta">{f.imported} transactions · {fmtRange(f)}</span>
                    {f.warnings.map((w, j) => <span key={j} className="status-warning">Warning: {w}</span>)}
                  </li>
                ))}
              </ul>
              <p className="meta" style={{ margin: 0 }}>{total} transactions loaded</p>
              {isSample && <p className="meta" style={{ margin: 0 }}>Sample statement is made up: a Bengaluru agency, Sep–Nov 2026.</p>}
              <button type="button" className="btn-link" onClick={removeStatements}>Remove statements</button>
            </>
          )}
        </section>

        <p className="panel-footer">
          Your records stay in this browser and are sent only to answer your questions. Sample data is made up.
          Cashflow Copilot doesn&apos;t give tax, legal or investment advice.
        </p>
      </aside>

      <main className="chat" aria-label="Conversation">
        <div className="thread">
          <div className="thread-inner">
            {messages.length === 0 && (
              <div className="empty">
                <h2>Namaste. What would you like to check or record?</h2>
                <p className="secondary">Answers come from your shop&apos;s book. Tap a line or type in your own words.</p>
                <div className="prompt-groups">
                  <div className="prompt-group">
                    <h3 id="check-heading">Check</h3>
                    <p className="meta">Stock, dues and follow-ups</p>
                    <ul className="suggestions" aria-labelledby="check-heading">
                      {CHECK_SUGGESTIONS.map((q) => (
                        <li key={q}>
                          <button type="button" className="chip" disabled={!ready || !book || busy} onClick={() => void ask(q)}>{q}</button>
                        </li>
                      ))}
                      {statements.length > 0 && STATEMENT_SUGGESTIONS.map((q) => (
                        <li key={q}>
                          <button type="button" className="chip" disabled={!ready || busy} onClick={() => void ask(q)}>{q}</button>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="prompt-group">
                    <h3 id="record-heading">Record</h3>
                    <p className="meta">Saved only after you confirm the slip</p>
                    <ul className="suggestions" aria-labelledby="record-heading">
                      {RECORD_SUGGESTIONS.map((q) => (
                        <li key={q}>
                          <button type="button" className="chip" disabled={!ready || !book || busy} onClick={() => void ask(q)}>{q}</button>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            <ol className="thread-list">
              {messages.map((m, i) => {
                if (m.role === "user") {
                  return (
                    <li key={i} className="msg msg-user">
                      <span className="sr-only">You: </span>{m.text}
                    </li>
                  );
                }
                if (m.role === "error") {
                  return (
                    <li key={i} className="msg msg-error">
                      <p><span className="sr-only">Error: </span>{m.text}</p>
                      {m.retry && (
                        <button type="button" className="btn btn-secondary btn-sm" disabled={busy}
                                onClick={() => void ask(m.retry!)}>
                          Retry
                        </button>
                      )}
                    </li>
                  );
                }
                const chart = chartFrom(m.toolCalls);
                const draft = m.toolCalls.find((c) => c.name === "draft_reminder" && typeof c.output.draft === "string");
                return (
                  <li key={i} className="msg msg-assistant">
                    <span className="sr-only">Cashflow Copilot: </span>
                    <RichText text={withoutSlipLines(m.text, m.pending)} />
                    {m.pending && (
                      <EntrySlip index={i} pending={m.pending} state={m.pendingState} savedId={m.savedId}
                                 onConfirm={() => void confirm(i, m.pending!)} onCancel={() => cancel(i)} />
                    )}
                    {chart && <ForecastChart points={chart.points} alert={chart.alert} />}
                    <ToolCalls calls={m.toolCalls} />
                    <div className="msg-footer">
                      {draft ? <CopyButton text={draft.output.draft as string} label="Copy reminder" />
                             : <CopyButton text={plainText(withoutSlipLines(m.text, m.pending)) || (m.pending?.lines.join("\n") ?? "")} />}
                      {m.mode === "free" && provider !== "rules" && <span className="meta">Instant answer · free mode</span>}
                      {m.mode === "ai" && <span className="meta">Answered by AI ({provider})</span>}
                    </div>
                  </li>
                );
              })}
              {busy && <li className="msg msg-working" aria-hidden="true">Checking your records…</li>}
            </ol>
            <div ref={endRef} />
          </div>
        </div>

        <Composer value={input} onChange={setInput} onSubmit={() => void ask(input)} busy={busy} />
      </main>

      <div className="sr-only" role="status" aria-live="polite">{announce}</div>
      <UndoToast item={undo} onClose={closeUndo} />
    </div>
  );
}
