"use client";

// The chat workspace, the hero: the conversation at reading width, the composer
// above the keyboard, entry slips (the only way to save), and the evidence panel.
import { useEffect, useRef, useState } from "react";

import { Gate } from "@/components/AccountGate";
import { BooksSetup, booksAlreadyChosen, markBooksAsked } from "@/components/BooksSetup";
import { Composer } from "@/components/Composer";
import { CopyButton, plainText } from "@/components/CopyButton";
import { EntrySlip } from "@/components/EntrySlip";
import { EvidencePanel } from "@/components/EvidencePanel";
import { ForecastChart } from "@/components/ForecastChart";
import { RichText } from "@/components/RichText";
import { ShareButton } from "@/components/ShareButton";
import { WhatsAppButton } from "@/components/WhatsAppButton";
import { sendFeedback, type Pending, type ToolCall } from "@/lib/api";
import { t as en } from "@/lib/strings/en";
import { chatText } from "@/lib/strings/hi";
import { useWorkspace } from "@/lib/workspace";

/** When an entry slip is shown, drop the lines it already lists from the reply text. */
const CONFIRM_LINES = ["Please check this entry. **Nothing is saved until you press Confirm.**",
  "Kripya ye entry check kar lijiye. **Jab tak aap Confirm nahi dabayenge, kuch save nahi hoga.**"];
function withoutSlipLines(text: string, p?: Pending | null): string {
  if (!p) return text;
  const listed = new Set(p.lines.map((l) => `- ${l}`.trim()));
  return text.split("\n").filter((l) => !listed.has(l.trim()) && !CONFIRM_LINES.includes(l.trim()))
    .join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

function chartFrom(calls: ToolCall[]) {
  const f = [...calls].reverse().find((c) => c.name === "get_forecast" && Array.isArray(c.output.chart));
  if (!f) return null;
  const alert = f.output.min_balance_alert as { value: string } | null;
  return { points: f.output.chart as { date: string; balance: string }[], alert: alert ? Number(alert.value) : null };
}

/** Sends this one message to the team, only when the owner taps it, so the app learns that wording. */
function HelpItLearn({ question, lang }: { question: string; lang: "en" | "hinglish" }) {
  const [state, setState] = useState<"idle" | "sending" | "sent" | "failed">("idle");
  const s = chatText(lang).learn;
  if (state === "sent") return <span className="meta" role="status">{s.sent}</span>;
  return (
    <>
      <button type="button" className="btn btn-quiet btn-sm" disabled={state === "sending"} aria-describedby="learn-help"
              onClick={() => { setState("sending"); sendFeedback(`Not understood: ${question}`.slice(0, 2000))
                .then(() => setState("sent")).catch(() => setState("failed")); }}>
        {s.button}
      </button>
      <span id="learn-help" className="sr-only">{s.help}</span>
      {state === "failed" && <span className="status-error" role="status">{s.failed}</span>}
    </>
  );
}

export function ChatScreen() {
  return <Gate label={en.chat.title}><Chat /></Gate>;
}

function Chat() {
  const w = useWorkspace();
  const lang = w.settings.replyLang ?? "en";
  const words = chatText(lang);
  const t = { ...en, chat: words.chat, suggestions: words.suggestions, today: { ...en.today, ...words.today } };
  const { messages, busy, ready, book, statements, provider, evidence, setEvidence } = w;
  // a brand-new shop: suggest setting up, not questions about the sample shop's items
  const newShop = !!book && (book.items.length === 0 || book.parties.length === 0);
  // a new shop opens on Chat, so the one-time "where do you keep your books?" question shows here too
  const [askBooks, setAskBooks] = useState(false);
  useEffect(() => {
    setAskBooks(newShop && !booksAlreadyChosen(book?.log.length ?? 0, book?.setup?.software));
  }, [newShop, book?.log.length, book?.setup?.software]);
  const endRef = useRef<HTMLDivElement>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  const lastRef = useRef<HTMLLIElement>(null);
  const nearBottom = useRef(true);
  const [showJump, setShowJump] = useState(false);

  // Scrolling (DESIGN.md §7.4): follow new messages only if the owner is already
  // near the bottom; long answers are pinned at their first line.
  const smooth = () => (window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth") as ScrollBehavior;
  const following = useRef(0);       // our own scroll to a new message is still moving until then
  function onThreadScroll() {
    const el = threadRef.current;
    if (!el || Date.now() < following.current) return;
    nearBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 96;
    setShowJump(!nearBottom.current);
  }
  const lastRole = messages.at(-1)?.role;
  useEffect(() => {
    const el = threadRef.current, last = lastRef.current;
    if (!el) return;
    if (lastRole === "user" || busy) {
      nearBottom.current = true;      // they just asked: the answer (and its Confirm) must come into view
      following.current = Date.now() + 700;
      setShowJump(false);
      endRef.current?.scrollIntoView({ behavior: smooth(), block: "end" });
      return;
    }
    if (!nearBottom.current || !last) return;
    const tall = last.offsetHeight > el.clientHeight * 0.6;
    last.scrollIntoView({ behavior: smooth(), block: tall ? "start" : "end" });
  }, [messages.length, lastRole, busy]);
  useEffect(() => {  // opening Chat: start at the latest message, without animation
    if (ready && messages.length) endRef.current?.scrollIntoView({ block: "end" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  // the example lines name the sample shop's goods and people: in a real shop, name theirs
  const swap = book && !newShop ? ([["Basmati rice", book.items], ["Patel Traders", book.parties.filter((p) => p.kind === "supplier")],
    ["Sharma Stores", book.parties.filter((p) => p.kind === "customer")]] as [string, { name: string }[]][])
    .filter(([n, from]) => from.length > 0 && !from.some((x) => x.name === n)).map(([n, from]) => [n, from[0].name] as const) : [];
  const unit = swap.some(([n]) => n === "Basmati rice") ? book?.items[0].unit : null;
  const own = (lines: string[]) => lines.map((q) => swap.reduce((x, [a, b]) => x.replace(a, b), unit ? q.replace("cartons", unit) : q));
  const sampleBank = statements.some((x) => /^sample-statement/i.test(x.name));
  const ownStatement = (lines: string[]) => (sampleBank ? lines : lines.filter((q) => !q.includes("Acme")));   // Acme pays only the sample shop

  const closeFigures = () => {
    const at = evidence;
    setEvidence(null);
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-figures="${at}"]`)?.focus());
  };
  const ev = evidence !== null ? messages[evidence] : null;
  const evCalls = ev && ev.role === "assistant" ? ev.toolCalls : [];

  return (
    <div className="screen">
      <main className="chat" aria-label={t.chat.title}>
        <h1 className="sr-only desktop-title">{t.chat.title}</h1>
        <div className="chat-bar">
          <fieldset className="lang-switch">
            <legend className="sr-only">{words.lang.label}</legend>
            <span className="meta" aria-hidden="true">{words.lang.label}</span>
            {(["en", "hinglish"] as const).map((v) => (
              <label key={v} className={lang === v ? "is-on" : undefined}>
                <input type="radio" name="reply-lang" value={v} checked={lang === v}
                       onChange={() => w.updateSettings({ replyLang: v })} />
                {words.lang[v]}
              </label>
            ))}
          </fieldset>
          {w.waitingCount > 0 && <span className="status-warning" role="status">{words.waiting(w.waitingCount)}</span>}
          {messages.length > 0 && (
            <button type="button" className="btn btn-quiet btn-sm" onClick={() => {
              w.newConversation();
              // a computer's keyboard goes to the box; on a phone that would pop the keyboard up
              if (window.matchMedia("(pointer: fine)").matches) requestAnimationFrame(() => document.getElementById("question")?.focus());
            }}>{t.nav.newChat}</button>
          )}
        </div>
        <div className="thread" ref={threadRef} onScroll={onThreadScroll}>
          <div className="thread-inner">
            {messages.length === 0 && (
              <div className="empty">
                <h2>{t.chat.emptyTitle}</h2>
                <p className="secondary">{t.chat.emptyHelp}</p>
                {askBooks && <div className="chat-books"><BooksSetup compact onSaved={() => { markBooksAsked(); setAskBooks(false); }} /></div>}
                <div className="prompt-groups">
                  <div className="prompt-group">
                    <h3 id="check-heading">{t.today.check}</h3>
                    <p className="meta">{t.suggestions.checkHelp}</p>
                    <ul className="suggestions" aria-labelledby="check-heading">
                      {(newShop ? t.suggestions.setupCheck : [...own(t.suggestions.check), ...(statements.length ? ownStatement(t.suggestions.statement) : [])]).map((q) => (
                        <li key={q}>
                          <button type="button" className="chip" disabled={!ready || !book || busy} onClick={() => void w.ask(q, "suggestion")}>{q}</button>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="prompt-group">
                    <h3 id="record-heading">{t.today.record}</h3>
                    <p className="meta">{t.suggestions.recordHelp}</p>
                    <ul className="suggestions" aria-labelledby="record-heading">
                      {(newShop ? t.suggestions.setupRecord : own(t.suggestions.record)).map((q) => (
                        <li key={q}>
                          <button type="button" className="chip" disabled={!ready || !book || busy} onClick={() => void w.ask(q, "suggestion")}>{q}</button>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            <ol className="thread-list">
              {messages.map((m, i) => {
                const isLast = i === messages.length - 1;
                if (m.role === "user") {
                  return <li key={i} className="msg msg-user"><span className="sr-only">{t.chat.you}</span>{m.text}</li>;
                }
                if (m.role === "error") {
                  return (
                    <li key={i} className="msg msg-error" ref={isLast ? lastRef : undefined}>
                      <p><span className="sr-only">{t.chat.error}</span>{m.text}</p>
                      {m.retry && (
                        <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => void w.ask(m.retry!)}>
                          {t.chat.retry}
                        </button>
                      )}
                    </li>
                  );
                }
                const chart = chartFrom(m.toolCalls);
                const draft = m.toolCalls.find((c) => c.name === "draft_reminder" && typeof c.output.draft === "string");
                const text = withoutSlipLines(m.text, m.pending);
                return (
                  <li key={i} className="msg msg-assistant" ref={isLast ? lastRef : undefined}>
                    <span className="sr-only">{t.chat.bot}</span>
                    <RichText text={text} />
                    {m.pending && (
                      <EntrySlip index={i} pending={m.pending} state={m.pendingState} note={m.slipNote} canSave={w.canSave} lang={lang}
                                 onConfirm={() => void w.confirm(i, m.pending!)} onAgain={m.againOf ? () => void w.confirm(i, m.pending!, m.againOf) : undefined}
                                 onCancel={() => w.cancel(i)} />
                    )}
                    {chart && <ForecastChart points={chart.points} alert={chart.alert} />}
                    <div className="msg-footer">
                      {m.toolCalls.length > 0 && (
                        <button type="button" className="btn btn-secondary btn-sm figures-btn"
                                data-figures={i} aria-expanded={evidence === i} aria-controls="evidence-region"
                                onClick={() => setEvidence(evidence === i ? null : i)}>
                          {t.chat.figures(m.toolCalls.length)} <span aria-hidden="true">→</span>
                        </button>
                      )}
                      {draft && <WhatsAppButton text={draft.output.draft as string} phone={draft.output.phone as string | undefined}
                                                party={draft.output.party as string | undefined} words={t.chat} />}
                      {draft && <ShareButton text={draft.output.draft as string} label={t.chat.shareReminder} />}
                      {draft ? <CopyButton text={draft.output.draft as string} label={t.chat.copyReminder} copied={t.chat.copied} failed={t.chat.copyFailed} />
                             : <CopyButton text={plainText(text) || (m.pending?.lines.join("\n") ?? "")} label={t.chat.copy}
                                           copied={t.chat.copied} failed={t.chat.copyFailed} />}
                      {(m.outcome === "not_understood" || m.outcome === "out_of_scope") && m.question
                        && w.account.status === "signed" && <HelpItLearn question={m.question} lang={lang} />}
                      {m.mode === "free" && provider !== "rules" && <span className="meta">{t.mode.instant}</span>}
                      {m.mode === "ai" && <span className="meta">{t.mode.byAi(provider ?? "")}</span>}
                    </div>
                  </li>
                );
              })}
              {busy && <li className="msg msg-working" aria-hidden="true">{t.chat.working}</li>}
            </ol>
            <div ref={endRef} />
            {showJump && messages.length > 0 && (
              <div className="jump-wrap">
                <button type="button" className="jump btn btn-secondary btn-sm"
                        onClick={() => endRef.current?.scrollIntoView({ behavior: smooth(), block: "end" })}>
                  {t.chat.jump} <span aria-hidden="true">↓</span>
                </button>
              </div>
            )}
          </div>
        </div>

        <Composer value={w.input} onChange={w.setInput} onSubmit={() => void w.ask(w.input)} busy={busy}
                  onFiles={(f) => void w.onFiles(f)} uploading={w.uploading} focusKey={w.focusComposer}
                  placeholder={words.composer.placeholder} />
        {w.notice && <p className="status-error composer-notice" role="alert">{w.notice}</p>}
        {w.signedOut && (
          <p className="status-error composer-notice" role="alert">{en.account.expired}{" "}
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => void w.signInAgain()}>{en.account.signInAgain}</button></p>
        )}
      </main>
      <div id="evidence-region" style={{ display: "contents" }}>
        <EvidencePanel open={evidence !== null && !!ev} question={ev && ev.role === "assistant" ? ev.question : undefined}
                       calls={evCalls} onClose={closeFigures} onLeave={() => setEvidence(null)} />
      </div>
    </div>
  );
}
