"use client";

// The hero's live demo: a made-up shop's book, kept in this page's memory, sent
// to the real app's API (free mode only) through /demo-api. Entries show as the
// same slips the app uses: nothing is "saved" until Confirm, and then only in
// this page. Nothing typed here is stored anywhere.
import { useEffect, useRef, useState, type FormEvent } from "react";

import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";

import { Rich, slipRows } from "./Rich";

const t = en.demo;
const TITLES: Record<string, string> = {
  receive_goods: "Goods received", sell_goods: "Goods sold", payment_in: "Payment received",
  payment_out: "Payment made", cash_sale: "Sale paid now", expense: "Expense",
};

type Pending = { id: string; action: string; lines: string[] } & Record<string, unknown>;
type Msg =
  | { role: "user"; text: string }
  | { role: "bot"; text: string; pending?: Pending; state?: "open" | "saving" | "saved" | "cancelled" | "failed"; saved?: string; note?: string };

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/demo-api${path}`, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.json().then((j) => j?.detail).catch(() => null);
    throw Object.assign(new Error(typeof detail === "string" ? detail : `HTTP ${res.status}`), { status: res.status });
  }
  return res.json() as Promise<T>;
}

export function LiveDemo() {
  const [book, setBook] = useState<unknown>(null);
  const [offline, setOffline] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const logRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  async function load() {
    setOffline(false);
    try { setBook(await call("/ledger/sample")); } catch { setOffline(true); }
  }
  useEffect(() => { void load(); }, []);
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [msgs]);

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy || !book) return;
    setBusy(true); setError("");
    setMsgs((m) => [...m, { role: "user", text: q }]);
    try {
      const r = await call<{ reply: string; pending: Pending | null }>("/chat", { message: q, book, free_only: true });
      setMsgs((m) => [...m, { role: "bot", text: r.reply, pending: r.pending ?? undefined, state: r.pending ? "open" : undefined }]);
      setInput("");
    } catch {
      setMsgs((m) => m.slice(0, -1));
      setInput(q);
      setError(t.error);
    } finally {
      setBusy(false);
    }
  }

  function setMsg(i: number, patch: Partial<Extract<Msg, { role: "bot" }>>) {
    setMsgs((m) => m.map((x, j) => (j === i && x.role === "bot" ? { ...x, ...patch } : x)));
  }

  async function confirm(i: number, pending: Pending) {
    setMsg(i, { state: "saving" });
    try {
      const r = await call<{ book: unknown; entry: { id: string } }>("/ledger/confirm", { book, pending });
      setBook(r.book);
      setMsg(i, { state: "saved", saved: r.entry.id });
    } catch (e) {
      setMsg(i, { state: "failed", note: (e as Error).message });
    }
  }

  function submit(e: FormEvent) { e.preventDefault(); void ask(input); }

  if (offline) {
    return (
      <div className="demo demo-offline" role="status">
        <p>{t.offline}</p>
        <div className="demo-offline-actions">
          <button type="button" className="btn btn-ink" onClick={load}>{t.retry}</button>
          {APP_URL ? <a className="text-link" href={APP_URL}>{t.offlineAction}</a> : null}
        </div>
      </div>
    );
  }

  return (
    <section className="demo" aria-labelledby="demo-title">
      <div className="demo-head">
        <h2 id="demo-title" className="demo-title">{t.title}</h2>
        <p className="demo-shop">{t.shop}</p>
      </div>
      <div className="demo-log" ref={logRef} aria-live="polite" aria-busy={busy} tabIndex={0} role="log" aria-label={t.title}>
        {!book && <p className="demo-quiet">{t.loading}</p>}
        {book !== null && msgs.length === 0 && (
          <div className="demo-chips" role="group" aria-label={t.chipsLabel}>
            {t.chips.map((c) => (
              <button key={c} type="button" className="chip" onClick={() => ask(c)} disabled={busy}>{c}</button>
            ))}
          </div>
        )}
        {msgs.map((m, i) => m.role === "user" ? (
          <p key={i} className="said"><span className="sr-only">{t.you}: </span>{m.text}</p>
        ) : m.pending ? (
          <Slip key={i} m={m} onConfirm={() => confirm(i, m.pending!)} onCancel={() => setMsg(i, { state: "cancelled" })} />
        ) : (
          <div key={i} className="answer"><span className="sr-only">{t.bot}: </span><Rich lines={m.text.split("\n")} /></div>
        ))}
        {busy && <p className="demo-quiet" role="status">{t.sending}</p>}
      </div>
      {msgs.length > 0 && (
        <div className="demo-chips demo-chips-inline" role="group" aria-label={t.chipsLabel}>
          {t.chips.filter((c) => !msgs.some((m) => m.role === "user" && m.text === c)).slice(0, 3).map((c) => (
            <button key={c} type="button" className="chip" onClick={() => ask(c)} disabled={busy}>{c}</button>
          ))}
          <button type="button" className="chip chip-quiet" onClick={() => { setMsgs([]); void load(); }} disabled={busy}>{t.reset}</button>
        </div>
      )}
      <form className="demo-form" onSubmit={submit}>
        <label htmlFor="demo-input" className="sr-only">{t.placeholder}</label>
        <input id="demo-input" ref={inputRef} value={input} onChange={(e) => setInput(e.target.value)}
               placeholder={t.placeholder} autoComplete="off" maxLength={300} disabled={!book} />
        <button type="submit" className="btn btn-marigold" disabled={busy || !book || !input.trim()}>{t.send}</button>
      </form>
      {error && <p className="demo-error" role="alert">{error}</p>}
      <p className="demo-foot">{t.footnote}</p>
    </section>
  );
}

function Slip({ m, onConfirm, onCancel }: {
  m: Extract<Msg, { role: "bot" }>; onConfirm: () => void; onCancel: () => void;
}) {
  const p = m.pending!;
  const rows = slipRows(p.lines);
  const state = m.state ?? "open";
  return (
    <div className={`slip slip-${state}`}>
      <div className="slip-top">
        <p className="slip-title">{TITLES[p.action] ?? "Entry"}</p>
        {state === "open" && <p className="slip-state">{t.slipOpen}</p>}
      </div>
      <dl className="slip-rows">
        {rows.map((r, i) => "label" in r ? (
          <div key={i} className="slip-row"><dt>{r.label}</dt><dd>{r.value}</dd></div>
        ) : null)}
      </dl>
      {rows.filter((r) => "note" in r).map((r, i) => <p key={i} className="slip-note">{(r as { note: string }).note}</p>)}
      {state === "open" && (
        <div className="slip-actions">
          <button type="button" className="btn btn-ink" onClick={onConfirm}>{t.confirm}</button>
          <button type="button" className="btn btn-plain" onClick={onCancel}>{t.cancel}</button>
        </div>
      )}
      {state === "saving" && <p className="slip-note" role="status">…</p>}
      {state === "saved" && m.saved && <p className="stamp" role="status">{t.saved(m.saved)}</p>}
      {state === "cancelled" && <p className="slip-note" role="status">{t.cancelled}</p>}
      {state === "failed" && <p className="demo-error" role="alert">{m.note}</p>}
    </div>
  );
}
