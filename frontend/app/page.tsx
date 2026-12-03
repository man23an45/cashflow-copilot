"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { RichText } from "@/components/RichText";
import { ToolCalls } from "@/components/ToolCalls";
import { createSession, sendMessage, uploadStatement, type ToolCall, type UploadReport } from "@/lib/api";

type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[] }
  | { role: "error"; text: string };

type Loaded = { name: string; report: UploadReport };

const SUGGESTIONS = [
  "How much cash do I have right now?",
  "How did last month go overall?",
  "What were my five biggest expenses?",
  "Who paid me this month?",
  "How much did I spend on salaries and rent?",
];

export default function Home() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [loaded, setLoaded] = useState<Loaded[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    createSession()
      .then((s) => setSessionId(s.session_id))
      .catch((e: Error) => setNotice(e.message));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  async function onFiles(files: FileList | null) {
    if (!files || !sessionId) return;
    setUploading(true);
    setNotice(null);
    for (const file of Array.from(files)) {
      try {
        const report = await uploadStatement(sessionId, file);
        setLoaded((l) => [...l, { name: file.name, report }]);
      } catch (e) {
        setNotice(`${file.name}: ${(e as Error).message}`);
      }
    }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
  }

  async function ask(text: string) {
    const q = text.trim();
    if (!q || !sessionId || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text: q }]);
    setBusy(true);
    try {
      const res = await sendMessage(sessionId, q);
      setMessages((m) => [...m, { role: "assistant", text: res.reply, toolCalls: res.tool_calls }]);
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

  const totalTx = loaded.at(-1)?.report.total_loaded ?? 0;

  return (
    <div className="shell">
      <aside className="sidebar">
        <h1>Cashflow Copilot</h1>
        <p className="muted">Ask about your money in plain language. Answers use only your statements.</p>

        <section>
          <h2>Statements</h2>
          <label className={`drop ${uploading ? "busy" : ""}`}>
            <input
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              multiple
              disabled={!sessionId || uploading}
              onChange={(e) => void onFiles(e.target.files)}
            />
            {uploading ? "Importing…" : "Upload bank statement (CSV)"}
          </label>
          {loaded.length > 0 && (
            <ul className="files">
              {loaded.map((f, i) => (
                <li key={i}>
                  <span className="file-name">{f.name}</span>
                  <span className="muted">{f.report.imported} transactions</span>
                  {f.report.warnings.map((w, j) => (
                    <span key={j} className="warn">{w}</span>
                  ))}
                </li>
              ))}
            </ul>
          )}
          {totalTx > 0 && <p className="muted small">{totalTx} transactions loaded in total</p>}
        </section>

        {notice && <p className="warn">{notice}</p>}

        <p className="muted small disclaimer">
          Cashflow Copilot explains your cash flow. It doesn't give tax, legal or investment advice.
        </p>
      </aside>

      <main className="chat">
        <div className="thread">
          {messages.length === 0 && (
            <div className="empty">
              <h2>{loaded.length ? "What would you like to know?" : "Start by uploading a statement"}</h2>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} disabled={!loaded.length || busy} onClick={() => void ask(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="msg user">{m.text}</div>
            ) : m.role === "assistant" ? (
              <div key={i} className="msg assistant">
                <RichText text={m.text} />
                <ToolCalls calls={m.toolCalls} />
              </div>
            ) : (
              <div key={i} className="msg error">{m.text}</div>
            ),
          )}
          {busy && <div className="msg assistant typing">Checking your numbers…</div>}
          <div ref={endRef} />
        </div>

        <form className="composer" onSubmit={onSubmit}>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={loaded.length ? "Ask about your cash flow…" : "Upload a statement first"}
            disabled={!sessionId || busy}
            aria-label="Your question"
          />
          <button type="submit" disabled={!input.trim() || !sessionId || busy}>
            Send
          </button>
        </form>
      </main>
    </div>
  );
}
