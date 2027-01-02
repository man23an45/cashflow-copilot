"use client";

// Try it: pick a real shop moment and see the app's real answer on the demo shop, then type your
// own. A made-up shop's book and sample bank statement, kept in this page's memory, sent to the
// app's API in free mode through /demo-api. Confirm really saves into this page's copy of the book
// (with an entry number); nothing reaches any real shop and nothing is stored after the page closes.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { APP_URL } from "@/lib/config";
import { site, type Lang, type Site } from "@/lib/strings";

import { Brace } from "./Brace";
import { isTotal, Rich, slipRows } from "./Rich";
import { CatLabel } from "./Sections";

type Reply = "en" | "hinglish";
const TITLES: Record<Reply, Record<string, string>> = {
  en: { receive_goods: "Goods received", sell_goods: "Goods sold", payment_in: "Payment received", payment_out: "Payment made",
        cash_sale: "Sale paid now", expense: "Expense", add_party: "New customer or supplier", opening_due: "Old dues",
        correction: "Correction", add_item: "New item",
        sales_return: "Customer return", purchase_return: "Returned to supplier", stock_loss: "Damaged or lost", own_use: "Taken for home", owner_in: "Your own money put in" },
  hinglish: { receive_goods: "Maal aaya", sell_goods: "Maal becha", payment_in: "Payment aaya", payment_out: "Payment kiya",
              cash_sale: "Bikri, paise abhi mile", expense: "Kharcha", add_party: "Naya grahak ya supplier",
              opening_due: "Pehle ka baaki", correction: "Sudhaar (correction)", add_item: "Naya item",
              sales_return: "Grahak ki wapsi", purchase_return: "Supplier ko wapsi", stock_loss: "Nuksaan", own_use: "Ghar ke liye", owner_in: "Apna paisa dukaan mein" },
};
const CONFIRM = ["Please check this entry. **Nothing is saved until you press Confirm.**",
                 "Kripya ye entry check kar lijiye. **Jab tak aap Confirm nahi dabayenge, kuch save nahi hoga.**"];

// The sample shop's book was written as if today were 3 Dec 2026, the day the rest of this page
// shows. Move every date by the same number of days, so the demo shop always looks like this morning
// (Reddy is 8 days late, not 8 months) and agrees with the phone and the morning summary.
const SHOP_DAY = Date.UTC(2026, 11, 3), DAY = 86_400_000;
const p2 = (n: number) => String(n).padStart(2, "0");
export function freshen(text: string, now = new Date()): string {
  const by = Math.round((Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - SHOP_DAY) / DAY);
  const move = (y: number, m: number, d: number) => new Date(Date.UTC(y, m - 1, d) + by * DAY);
  return text
    .replace(/\b(20\d\d)-(\d\d)-(\d\d)\b/g, (_, y, m, d) => move(+y, +m, +d).toISOString().slice(0, 10))
    .replace(/(^|,)(\d\d)\/(\d\d)\/(\d\d)(?=,)/gm, (_, pre, d, m, y) => {
      const t = move(2000 + +y, +m, +d);
      return `${pre}${p2(t.getUTCDate())}/${p2(t.getUTCMonth() + 1)}/${p2(t.getUTCFullYear() % 100)}`;
    });
}

type Pending = { id: string; action: string; lines: string[] } & Record<string, unknown>;
type Bot = { role: "bot"; text: string; pending?: Pending; lang: Reply;
             state?: "open" | "saving" | "saved" | "cancelled" | "failed"; saved?: string; note?: string };
type Msg = { role: "user"; text: string } | Bot | { role: "typing" };

/** What the app itself said was wrong ("Not enough stock any more"): safe to show as it is. */
class Said extends Error {}

async function call<T>(path: string, body?: unknown): Promise<T> {
  // never wait for ever: after 20 seconds the visitor gets their words back and can try again
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 20_000);
  const res = await fetch(`/demo-api${path}`, body === undefined ? { signal: ctl.signal } : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: ctl.signal,
  }).finally(() => clearTimeout(timer));
  if (!res.ok) {
    const detail = await res.json().then((j) => j?.detail).catch(() => null);
    if (typeof detail === "string" && res.status < 500) throw new Said(detail);
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export function TryIt({ lang: site_lang = "hi" }: { lang?: Lang }) {
  const en = site(site_lang);
  const t = en.tryit, d = en.demo, p3 = en.phone3d;
  const [lang, setLang] = useState<Reply>(t.replyLang);
  const [book, setBookState] = useState<unknown>(null);
  // the newest copy of the book, and a queue: two quick Confirms must both end up in it
  const bookNow = useRef<unknown>(null);
  const lastSave = useRef<Promise<unknown>>(Promise.resolve());
  const setBook = useCallback((b: unknown) => { bookNow.current = b; setBookState(b); }, []);
  const [statements, setStatements] = useState<{ name: string; text: string }[]>([]);
  const [offline, setOffline] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [announce, setAnnounce] = useState("");
  const [picked, setPicked] = useState("");
  const logRef = useRef<HTMLDivElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const touched = useRef(false);          // the visitor has done something, or the first answer has played

  const load = useCallback(async () => {
    setOffline(false);
    try {
      const [b, s] = await Promise.all([call("/ledger/sample"), call<{ name: string; text: string }>("/sample")]);
      setBook(JSON.parse(freshen(JSON.stringify(b)))); setStatements([{ name: s.name, text: freshen(s.text) }]);
    } catch { setOffline(true); }
  }, [setBook]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { const el = logRef.current; if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" }); }, [msgs]);

  async function ask(text: string, byItself = false) {
    const q = text.trim();
    if (!q || busy || !book) return;
    touched.current = true; setPicked(q);
    setBusy(true); setError("");
    setInput((cur) => (cur.trim() === q ? "" : cur));      // a half-typed message is never wiped by an answer
    setMsgs((m) => [...m, { role: "user", text: q }, { role: "typing" }]);
    try {
      const r = await call<{ reply: string; pending: Pending | null }>("/chat", { message: q, book: bookNow.current, statements, free_only: true, lang });
      const text = r.reply.split("\n").filter((l) => !CONFIRM.includes(l.trim())).join("\n");
      setMsgs((m) => [...m.filter((x) => x.role !== "typing"),
        { role: "bot", text, pending: r.pending ?? undefined, state: r.pending ? "open" : undefined, lang }]);
      if (!byItself) setAnnounce(r.pending ? d.slipOpen : text.split("\n")[0].replace(/\*\*/g, "").slice(0, 160));
    } catch {
      setMsgs((m) => m.filter((x) => x.role !== "typing").slice(0, -1));
      if (byItself) return;              // nobody asked: stay on the "pick a moment" screen
      setInput((cur) => cur || q);
      setError(d.error);
    } finally { setBusy(false); }
  }

  // the first moment answers itself once, when the chat comes into view, so it's never an empty box
  const first = useRef(ask);
  first.current = ask;
  useEffect(() => {
    const el = panelRef.current;
    if (!el || !book || touched.current) return;
    const io = new IntersectionObserver((es) => {
      if (!es[es.length - 1].isIntersecting) return;      // several can arrive at once: the last is now
      io.disconnect();
      if (!touched.current) void first.current(t.situations[0].ask, true);
    }, { threshold: 0.45 });
    io.observe(el);
    return () => io.disconnect();
  }, [book, t]);

  function patch(i: number, x: Partial<Bot>) {
    setMsgs((m) => m.map((y, j) => (j === i && y.role === "bot" ? { ...y, ...x } : y)));
  }
  async function confirm(i: number, pending: Pending, l: Reply) {
    patch(i, { state: "saving" });
    keepFocus(i);
    try {
      const mine = lastSave.current.then(async () => {
        const res = await call<{ book: unknown; entry: { id: string } }>("/ledger/confirm", { book: bookNow.current, pending, lang: l });
        setBook(res.book);
        return res;
      });
      lastSave.current = mine.catch(() => undefined);
      const r = await mine;
      patch(i, { state: "saved", saved: r.entry.id });
      setAnnounce(l === "hinglish" ? "Save ho gaya" : "Saved");
    } catch (e) { patch(i, { state: "failed", note: e instanceof Said ? e.message : d.confirmFailed }); }
  }
  function cancel(i: number) { patch(i, { state: "cancelled" }); setAnnounce(d.cancelled); keepFocus(i); }
  /** the pressed button goes away, so keep the keyboard on the slip it belonged to */
  function keepFocus(i: number) {
    requestAnimationFrame(() => logRef.current?.querySelector<HTMLElement>(`[data-slip="${i}"]`)?.focus({ preventScroll: true }));
  }
  /** a tapped card on a phone: bring the chat into view, so the answer and Confirm aren't below the screen */
  function pick(q: string) {
    if (busy || !book) return;
    const el = panelRef.current;
    if (el && el.getBoundingClientRect().bottom > window.innerHeight) {
      const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({ block: el.offsetHeight > window.innerHeight ? "start" : "end", behavior: calm ? "auto" : "smooth" });
    }
    void ask(q);
  }
  function submit(e: FormEvent) { e.preventDefault(); void ask(input); }

  return (
    <section id="try" className="band try-sec" aria-labelledby="try-title">
      <div className="wrap">
        <div className="sp-head">
          <div>
            <Brace>{en.eyebrows.try}</Brace>
            <h2 id="try-title" className="h-lg" data-split>{t.title}</h2>
          </div>
          <p className="lede">{t.lede}</p>
        </div>

        <div className="try-layout">
        <ul className="try-grid">
          {t.situations.map((s) => (
            <li key={s.ask}>
              <button type="button" className={`try-card cat-edge-${s.cat}${picked === s.ask ? " is-picked" : ""}`} aria-disabled={busy || !book} onClick={() => pick(s.ask)}>
                <span className="try-when"><CatLabel cat={s.cat} lang={site_lang} /> · {s.when}</span>
                <span className="try-label">{s.label}</span>
                <span className="try-ask">“{s.ask}”</span>
              </button>
            </li>
          ))}
        </ul>

        <div className="try-panel" ref={panelRef}>
          <noscript><p className="try-noscript">{d.noScript} {APP_URL ? <a href={APP_URL}>{d.offlineAction}</a> : null}</p></noscript>
          <div className="try-panel-top">
            <p className="try-panel-title">{t.panel}</p>
            <fieldset className="try-lang">
              <legend className="sr-only">{p3.langLabel}</legend>
              <span className="muted small" aria-hidden="true">{p3.langLabel}</span>
              {(["en", "hinglish"] as const).map((v) => (
                <label key={v} className={lang === v ? "is-on" : undefined}>
                  <input type="radio" name="try-lang" value={v} checked={lang === v} onChange={() => setLang(v)} />
                  {v === "en" ? p3.english : p3.hinglish}
                </label>
              ))}
            </fieldset>
          </div>
          {offline ? (
            <div className="try-log" role="status">
              <p>{d.offline}</p>
              <button type="button" className="btn btn-sm" onClick={() => void load()}>{d.retry}</button>
              {APP_URL ? <a className="text-link" href={APP_URL}>{d.offlineAction}</a> : null}
            </div>
          ) : (
            <div className="try-log" ref={logRef} role="log" aria-live="off" aria-busy={busy} tabIndex={0} aria-label={t.panel}>
              {!book && <p className="muted">{d.loading}</p>}
              {!!book && msgs.length === 0 && <p className="muted">{t.empty}</p>}
              {msgs.map((m, i) => m.role === "user" ? (
                <p key={i} className="app-me"><span className="sr-only">{d.you}: </span>{m.text}</p>
              ) : m.role === "typing" ? (
                <p key={i} className="app-typing" aria-label={d.sending}><span /><span /><span /></p>
              ) : m.pending ? (
                <TrySlip key={i} index={i} m={m} d={d} p3={p3} onConfirm={() => void confirm(i, m.pending!, m.lang)} onCancel={() => cancel(i)} />
              ) : (
                <div key={i} className="app-answer"><span className="sr-only">{d.bot}: </span><Rich lines={m.text.split("\n")} /></div>
              ))}
            </div>
          )}
          <form className="try-form" onSubmit={submit}>
            <label htmlFor="try-input" className="sr-only">{t.own}</label>
            <input id="try-input" value={input} onChange={(e) => setInput(e.target.value)} placeholder={t.placeholder}
                   autoComplete="off" maxLength={300} />
            <button type="submit" className="try-send" aria-label={d.send} title={d.send} disabled={busy || !book || !input.trim()}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" /></svg>
            </button>
          </form>
          {error && <p className="phone-error" role="alert">{error}</p>}
          <p className="sr-only" aria-live="polite">{announce}</p>
          <div className="try-foot">
            <p className="muted small">{d.footnote}</p>
            {msgs.length > 0 && <button type="button" className="text-link small" disabled={busy}
                                        onClick={() => { touched.current = true; setPicked(""); setMsgs([]); void load(); document.getElementById("try-input")?.focus({ preventScroll: true }); }}>{d.reset}</button>}
          </div>
        </div>
        </div>
      </div>
    </section>
  );
}

/** "2 × ₹2,100.00 = ₹4,200.00 (due in 15 days)": the total large, how it was worked out small under it. */
function totalParts(value: string) {
  const m = value.match(/^(.+) = (₹[\d,]+\.\d\d)(?: \((.+)\))?$/);
  return m ? <>{m[2]}<small> {[m[1], m[3]].filter(Boolean).join(" · ")}</small></> : value;
}

function TrySlip({ index, m, d, p3, onConfirm, onCancel }: { index: number; m: Bot; d: Site["demo"]; p3: Site["phone3d"]; onConfirm: () => void; onCancel: () => void }) {
  const pnd = m.pending!;
  const rows = slipRows(pnd.lines);
  const state = m.state ?? "open";
  const hi = m.lang === "hinglish";
  return (
    <div className={`app-slip is-${state}`} data-slip={index} tabIndex={-1} role="group" aria-label={TITLES[m.lang][pnd.action] ?? "Entry"}>
      <div className="app-slip-head"><b>{TITLES[m.lang][pnd.action] ?? "Entry"}</b>{state === "open" && <span>{hi ? p3.open : d.slipOpen}</span>}</div>
      <dl>{rows.map((r, i) => "label" in r ? <div key={i} className={isTotal(r.value) ? "is-total" : undefined}><dt>{r.label}</dt><dd>{totalParts(r.value)}</dd></div> : null)}</dl>
      {rows.filter((r) => "note" in r).map((r, i) => <p key={i} className="app-slip-check">{(r as { note: string }).note}</p>)}
      {state === "failed" && <p className="phone-error" role="alert">{m.note}</p>}
      {(state === "open" || state === "failed") && (
        <>
          <p className="app-slip-check">{hi ? p3.check : "Check it. Nothing goes in your book until you press Confirm."}</p>
          <div className="app-slip-actions">
            <button type="button" className="app-confirm" onClick={onConfirm}>{hi ? p3.confirm : "Confirm and save"}</button>
            <button type="button" className="app-cancel" onClick={onCancel}>{hi ? p3.cancel : "Cancel"}</button>
          </div>
        </>
      )}
      {state === "saving" && <p className="app-slip-check" role="status">…</p>}
      {state === "saved" && m.saved && <p className="saved-note">✓ {hi ? "Save ho gaya" : "Saved"}</p>}
      {state === "cancelled" && <p className="app-slip-check">{d.cancelled}</p>}
    </div>
  );
}
