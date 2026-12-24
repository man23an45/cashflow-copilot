"use client";

// The hero's phone. It first plays a short scripted day (the app's real replies to these
// messages, from the demo shop), and becomes the live demo the moment the visitor taps a
// chip, the box or the button: a made-up shop's book, kept in this page's memory, sent to
// the real app's API in free mode through /demo-api. Nothing typed here is stored.
// The script can be paused (WCAG 2.2.2) and doesn't play at all with reduced motion.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";

import { Rich, slipRows } from "./Rich";

const t = en.demo;
const ph = en.phone;
const TITLES: Record<string, string> = {
  receive_goods: "Goods received", sell_goods: "Goods sold", payment_in: "Payment received",
  payment_out: "Payment made", cash_sale: "Sale paid now", expense: "Expense", add_party: "New person",
  opening_due: "Old dues", correction: "Correction", add_item: "New item",
};

type Pending = { id: string; action: string; lines: string[] } & Record<string, unknown>;
type Bot = { role: "bot"; text: string; pending?: Pending; title?: string;
             state?: "open" | "pressing" | "saving" | "saved" | "cancelled" | "failed"; saved?: string; note?: string };
type Msg = { role: "user"; text: string } | Bot | { role: "typing" };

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

/** The scripted day as a list of frames: each frame is the whole chat at that moment. */
function scriptFrames(): { msgs: Msg[]; wait: number }[] {
  const frames: { msgs: Msg[]; wait: number }[] = [];
  let shown: Msg[] = [];
  const push = (msgs: Msg[], wait: number) => { shown = msgs; frames.push({ msgs, wait }); };
  ph.script.forEach((s, i) => {
    const bot = (state: Bot["state"]): Bot => s.kind === "slip"
      ? { role: "bot", text: "", title: s.title, pending: { id: `s${i}`, action: "script", lines: s.lines }, state,
          saved: "stamp" in s ? s.stamp : undefined }
      : { role: "bot", text: s.lines.join("\n") };
    const before = shown;
    push([...before, { role: "user", text: s.ask }], 900);
    push([...before, { role: "user", text: s.ask }, { role: "typing" }], 800);
    if (s.kind === "slip") {
      push([...before, { role: "user", text: s.ask }, bot("open")], 1700);
      push([...before, { role: "user", text: s.ask }, bot("pressing")], 450);
      push([...before, { role: "user", text: s.ask }, bot("saved")], 2000);
    } else {
      push([...before, { role: "user", text: s.ask }, bot(undefined)], 3600);
    }
  });
  frames.push({ msgs: shown, wait: 2600 });
  return frames;
}

export function PhoneDemo() {
  const [mode, setMode] = useState<"script" | "live">("script");
  const [paused, setPaused] = useState(false);
  const [still, setStill] = useState(false);         // reduced motion: the finished script, no playing
  const [frame, setFrame] = useState(0);
  const frames = useRef(scriptFrames());

  const [book, setBook] = useState<unknown>(null);
  const [offline, setOffline] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const logRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    setOffline(false);
    try { setBook(await call("/ledger/sample")); } catch { setOffline(true); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const set = () => { setStill(mq.matches); if (mq.matches) setFrame(frames.current.length - 1); };
    set();
    mq.addEventListener("change", set);
    return () => mq.removeEventListener("change", set);
  }, []);

  // play the script: one frame at a time, then start again from an empty chat
  useEffect(() => {
    if (mode !== "script" || paused || still) return;
    const f = frames.current;
    const id = window.setTimeout(() => setFrame((n) => (n + 1) % f.length), f[frame].wait);
    return () => window.clearTimeout(id);
  }, [frame, mode, paused, still]);

  const shown: Msg[] = mode === "script" ? frames.current[frame].msgs : msgs;
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: still ? "auto" : "smooth" });
  }, [shown, still]);

  function takeOver() {
    if (mode === "live") return;
    setMode("live");
    setMsgs([]);
  }

  async function ask(text: string) {
    takeOver();
    const q = text.trim();
    if (!q || busy || !book) return;
    setBusy(true); setError("");
    setMsgs((m) => [...m, { role: "user", text: q }, { role: "typing" }]);
    try {
      const r = await call<{ reply: string; pending: Pending | null }>("/chat", { message: q, book, free_only: true });
      setMsgs((m) => [...m.filter((x) => x.role !== "typing"),
        { role: "bot", text: r.reply, pending: r.pending ?? undefined, state: r.pending ? "open" : undefined,
          title: r.pending ? TITLES[r.pending.action] : undefined }]);
      setInput("");
    } catch {
      setMsgs((m) => m.filter((x) => x.role !== "typing").slice(0, -1));
      setInput(q);
      setError(t.error);
    } finally {
      setBusy(false);
    }
  }

  function patch(i: number, p: Partial<Bot>) {
    setMsgs((m) => m.map((x, j) => (j === i && x.role === "bot" ? { ...x, ...p } : x)));
  }

  async function confirm(i: number, pending: Pending) {
    patch(i, { state: "saving" });
    try {
      const r = await call<{ book: unknown; entry: { id: string } }>("/ledger/confirm", { book, pending });
      setBook(r.book);
      patch(i, { state: "saved", saved: r.entry.id });
    } catch (e) {
      patch(i, { state: "failed", note: (e as Error).message });
    }
  }

  function submit(e: FormEvent) { e.preventDefault(); void ask(input); }

  const usedChips = msgs.filter((m) => m.role === "user").map((m) => (m as { text: string }).text);
  const chips = t.chips.filter((c) => !usedChips.includes(c)).slice(0, 3);

  return (
    <div className="phone" role="region" aria-label={ph.label}>
      <div className="phone-body">
        <div className="phone-notch" aria-hidden="true" />
        <div className="phone-top">
          <span className="phone-avatar" aria-hidden="true">₹</span>
          <span className="phone-who">
            <span className="phone-shop">{ph.shop}</span>
            <span className="phone-note">{ph.shopNote}</span>
          </span>
          {mode === "script" && !still && (
            <button type="button" className="phone-pause" onClick={() => setPaused((p) => !p)}
                    aria-label={paused ? ph.play : ph.pause} aria-pressed={paused}>
              {paused ? "▶" : "❚❚"}
            </button>
          )}
        </div>

        {offline && mode === "live" ? (
          <div className="phone-log phone-offline" role="status">
            <p>{t.offline}</p>
            <button type="button" className="btn btn-chalk" onClick={() => void load()}>{t.retry}</button>
            {APP_URL ? <a className="text-link" href={APP_URL}>{t.offlineAction}</a> : null}
          </div>
        ) : (
          <div className="phone-log" ref={logRef} role="log" aria-live={mode === "live" ? "polite" : "off"}
               aria-busy={busy} tabIndex={0} aria-label={mode === "script" ? ph.playing : t.title}>
            {mode === "script" && <p className="sr-only">{ph.playing}</p>}
            {mode === "live" && !book && <p className="phone-quiet">{t.loading}</p>}
            {shown.map((m, i) => m.role === "user" ? (
              <p key={`${mode}-${i}`} className="bubble bubble-me"><span className="sr-only">{t.you}: </span>{m.text}</p>
            ) : m.role === "typing" ? (
              <p key={`${mode}-${i}`} className="bubble bubble-typing" aria-label={t.sending}><span /><span /><span /></p>
            ) : m.pending ? (
              <Slip key={`${mode}-${i}`} m={m} live={mode === "live"}
                    onConfirm={() => confirm(i, m.pending!)} onCancel={() => patch(i, { state: "cancelled" })} />
            ) : (
              <div key={`${mode}-${i}`} className="bubble bubble-bot"><span className="sr-only">{t.bot}: </span><Rich lines={m.text.split("\n")} /></div>
            ))}
          </div>
        )}

        <div className="phone-bottom">
          <p className="phone-hint">{mode === "script" ? ph.yourTurn : t.chipsLabel}</p>
          <div className="phone-chips" role="group" aria-label={t.chipsLabel}>
            {chips.map((c) => (
              <button key={c} type="button" className="chip" onClick={() => void ask(c)} disabled={busy || !book}>{c}</button>
            ))}
            {mode === "live" && msgs.length > 0 && (
              <button type="button" className="chip chip-quiet" disabled={busy}
                      onClick={() => { setMsgs([]); void load(); }}>{t.reset}</button>
            )}
          </div>
          <form className="phone-form" onSubmit={submit}>
            <label htmlFor="demo-input" className="sr-only">{t.placeholder}</label>
            <input id="demo-input" ref={inputRef} value={input} onFocus={takeOver}
                   onChange={(e) => { takeOver(); setInput(e.target.value); }}
                   placeholder={t.placeholder} autoComplete="off" maxLength={300} />
            <button type="submit" className="phone-send" disabled={busy || !book || !input.trim()} aria-label={t.send}>➤</button>
          </form>
          {error && <p className="phone-error" role="alert">{error}</p>}
        </div>
      </div>
      <p className="phone-foot">{t.footnote}</p>
    </div>
  );
}

function Slip({ m, live, onConfirm, onCancel }: { m: Bot; live: boolean; onConfirm: () => void; onCancel: () => void }) {
  const p = m.pending!;
  const rows = slipRows(p.lines);
  const state = m.state ?? "open";
  return (
    <div className={`slip slip-${state}`}>
      <div className="slip-top">
        <p className="slip-title">{m.title ?? TITLES[p.action] ?? "Entry"}</p>
        {(state === "open" || state === "pressing") && <p className="slip-state">{t.slipOpen}</p>}
      </div>
      <dl className="slip-rows">
        {rows.map((r, i) => "label" in r ? (
          <div key={i} className="slip-row"><dt>{r.label}</dt><dd>{r.value}</dd></div>
        ) : null)}
      </dl>
      {rows.filter((r) => "note" in r).map((r, i) => <p key={i} className="slip-note">{(r as { note: string }).note}</p>)}
      {(state === "open" || state === "pressing") && (
        <div className="slip-actions">
          {live ? (
            <>
              <button type="button" className="btn btn-ink btn-sm" onClick={onConfirm}>{t.confirm}</button>
              <button type="button" className="btn btn-plain btn-sm" onClick={onCancel}>{t.cancel}</button>
            </>
          ) : (
            <span className={`fake-btn${state === "pressing" ? " is-pressed" : ""}`} aria-hidden="true">{t.confirm}</span>
          )}
        </div>
      )}
      {state === "saving" && <p className="slip-note" role="status">…</p>}
      {state === "saved" && m.saved && <p className="stamp" role={live ? "status" : undefined}>{t.saved(m.saved)}</p>}
      {state === "cancelled" && <p className="slip-note" role="status">{t.cancelled}</p>}
      {state === "failed" && <p className="phone-error" role="alert">{m.note}</p>}
    </div>
  );
}
