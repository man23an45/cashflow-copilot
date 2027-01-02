"use client";

// The chat workspace, the hero: the conversation at reading width, the composer
// above the keyboard, entry slips (the only way to save), and the evidence panel.
import { ArrowDown, ReceiptText, RotateCw, SquarePen } from "lucide-react";
import Link from "next/link";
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
import { Suggestions } from "@/components/Suggestions";
import { WhatsAppButton } from "@/components/WhatsAppButton";
import { sendFeedback, type Pending, type ToolCall } from "@/lib/api";
import { isMirror } from "@/lib/books";
import { t as en } from "@/lib/strings/en";
import { chatText } from "@/lib/strings/hi";
import { aboutCash, CHECK_JOBS, didYouMean, isNewShop, lines, recordLines as ownRecordLines, RECORD_JOBS, SETUP_CHECK_JOBS, SETUP_RECORD_JOBS } from "@/lib/suggest";
import { OFFLINE_NOTICE, useWorkspace } from "@/lib/workspace";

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

/** Who to remind, from the follow-ups the answer itself looked up: each button only drafts a message. */
function toRemind(calls: ToolCall[], text: string): string[] {
  const names = (rows: unknown[]) => everyone(rows).filter((n) => text.includes(n)).slice(0, 3);
  if (calls.some((c) => c.name === "draft_reminder")) return [];
  const f = calls.find((c) => c.name === "get_follow_ups")?.output.follow_ups;
  if (Array.isArray(f)) return names(f);
  // "who owes me?": the ones already late, from the same bills the answer listed
  const b = calls.find((c) => c.name === "get_balances")?.output;
  const bills = b?.unpaid_sales_invoices ?? (b?.kind === "customer" ? b?.open_invoices : null);
  return Array.isArray(bills) ? names(bills.filter((x) => Number((x as { days_overdue?: number }).days_overdue) > 0)) : [];
}
const everyone = (rows: unknown[]) => [...new Set(rows.map((x) => (x as { party?: string }).party).filter((x): x is string => !!x))];
/** "If they're new, say Add customer Ramesh": the exact words the answer asked for, as a button. */
function toAdd(text: string, outcome?: string): { ask: string; name: string } | null {
  if (outcome !== "answered" || !/couldn't find|nahi mila/.test(text)) return null;
  const m = text.match(/(?:“|\*\*)(Add (?:customer|supplier) ([^”*]{1,80}))(?:”|\*\*)/);
  return m ? { ask: m[1], name: m[2].replace(/^\p{L}/u, (c) => c.toUpperCase()) } : null;
}
const SAY_DRAFT = /^(Say \*\*draft a reminder for <name>|\*\*<naam> ko yaad dila do)/;

/** Three dots and honest words while an answer is on its way; the words change if it takes long. */
function Working({ text, longer }: { text: string; longer: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => { const id = setTimeout(() => setSlow(true), 8000); return () => clearTimeout(id); }, []);
  return <li className="msg msg-working" aria-hidden="true"><span className="typing"><i /><i /><i /></span>{slow ? longer : text}</li>;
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
  const newShop = isNewShop(book);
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
    if (!el) return;
    el.closest(".chat")?.toggleAttribute("data-scrolled", el.scrollTop > 4);      // a line shows that there is more above
    if (Date.now() < following.current) return;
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
    // a slip to confirm comes into view whole, buttons and all; if it's taller than the screen, from its top
    const slip = last.querySelector<HTMLElement>(".slip.is-open");
    // on a phone the keyboard would hide the slip's buttons: put it away, unless the next line is being typed
    const typing = document.activeElement;
    if (slip && typing instanceof HTMLTextAreaElement && !typing.value.trim() && window.matchMedia("(pointer: coarse)").matches) typing.blur();
    if (slip) slip.scrollIntoView({ behavior: smooth(), block: slip.offsetHeight + 32 > el.clientHeight ? "start" : "end" });
    else last.scrollIntoView({ behavior: smooth(), block: last.offsetHeight > el.clientHeight * 0.6 ? "start" : "end" });
    // when the end (Confirm, perhaps) is still below the screen, the arrow says so
    const id = setTimeout(onThreadScroll, 750);
    return () => clearTimeout(id);
  }, [messages.length, lastRole, busy]);
  // a save can add a next step under the slip: bring that into view too, unless they have scrolled up
  const savedCount = messages.filter((m) => m.role === "assistant" && m.pendingState === "saved").length;
  const savedBefore = useRef<number | null>(null);
  useEffect(() => {
    const more = savedBefore.current !== null && savedCount > savedBefore.current;
    savedBefore.current = ready ? savedCount : null;
    // several items in one message: this one is saved, so the next one's slip comes up by itself
    const last = messages.at(-1);
    if (more && last?.role === "assistant" && last.pendingState === "saved" && last.then?.length) { void w.ask(last.then[0].say, "suggestion", last.then.slice(1)); return; }
    if (more && nearBottom.current) endRef.current?.scrollIntoView({ behavior: smooth(), block: "end" });
  }, [savedCount, ready]);
  useEffect(() => {  // opening Chat: start at the latest message, without animation
    if (ready && messages.length) endRef.current?.scrollIntoView({ block: "end" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  const sampleBank = statements.some((x) => /^sample-statement/i.test(x.name));
  const ownStatement = (lines: string[]) => (sampleBank ? lines : lines.filter((q) => !q.includes("Acme")));   // Acme pays only the sample shop

  const mirror = isMirror(book);           // the other app is the book: offer its reports, never an entry that would be refused
  const checkLines = newShop ? lines(mirror ? t.suggestions.setupCheck.slice(0, 1) : t.suggestions.setupCheck, SETUP_CHECK_JOBS, book)
    : [...lines(t.suggestions.check, CHECK_JOBS, book), ...(statements.length ? lines(ownStatement(t.suggestions.statement), [], book) : [])];
  const recordLines = mirror ? [] : newShop ? lines(t.suggestions.setupRecord, SETUP_RECORD_JOBS, book) : ownRecordLines(t.suggestions.record, RECORD_JOBS, t.suggestions.own, book, w.overview);
  const askLine = (q: string) => {
    void w.ask(q, "suggestion");
    // the pressed button goes away: a computer's keyboard carries on from the message box
    if (window.matchMedia("(pointer: fine)").matches) requestAnimationFrame(() => document.getElementById("question")?.focus());
  };
  const sampleShop = w.account.status === "guest" && !!book?.business.includes("(sample)");
  // the last entry saved in this chat, if it still stands: the one that can be taken back from its slip
  const undone = new Set(book?.reversals?.map((r) => r.reverses));
  const lastSaved = messages.findLastIndex((m) => m.role === "assistant" && m.pendingState === "saved");
  /** what a saved slip offers next: cancel it, or write the right one after a cancel */
  const afterSave = (i: number) => {
    const m = messages[i];
    if (i !== lastSaved || busy || m.role !== "assistant" || !m.pending || !m.savedId) return undefined;
    if (m.pending.action === "correction") {
      const was = messages.find((x) => x.role === "assistant" && x.savedId === m.pending!.data?.reverses);
      const q = was?.role === "assistant" ? was.question : undefined;
      return q ? { label: words.slip.rightOne, onClick: () => w.prefill(q) } : undefined;
    }
    const going = messages.some((x) => x.role === "assistant" && x.pending?.data?.reverses === m.savedId && ["saving", "waiting"].includes(x.pendingState ?? ""));
    if (m.pending.action === "import_rows" || undone.has(m.savedId) || going) return undefined;
    return { label: words.slip.wrong, onClick: () => askLine(en.records.askCancel(m.savedId!)) };
  };
  /** a new customer was added because an entry named them: offer that entry again, in the owner's own words */
  const heldUp = (i: number) => {
    const m = messages[i];
    if (m.role !== "assistant" || m.pending?.action !== "add_party" || m.pendingState !== "saved") return null;
    const before = messages.slice(0, i).findLast((x) => x.role === "assistant");
    return before?.role === "assistant" && toAdd(before.text, before.outcome) ? before.question ?? null : null;
  };
  const cannotAsk = !ready || !book || busy;

  // Escape puts the figures away, wherever the keyboard is
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
      if (e.key === "Escape" && evidence !== null) closeFigures();
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  });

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
            <span className="lang-pills">{(["en", "hinglish"] as const).map((v) => (
              <label key={v} className={lang === v ? "is-on" : undefined}>
                <input type="radio" name="reply-lang" value={v} checked={lang === v}
                       onChange={() => w.updateSettings({ replyLang: v })} />
                {words.lang[v]}
              </label>
            ))}</span>
          </fieldset>
          {messages.length > 0 && (
            <button type="button" className="btn btn-quiet btn-sm new-chat" title={t.chat.newChat} onClick={() => {
              w.newConversation();
              // a computer's keyboard goes to the box; on a phone that would pop the keyboard up
              if (window.matchMedia("(pointer: fine)").matches) requestAnimationFrame(() => document.getElementById("question")?.focus());
            }}><SquarePen aria-hidden="true" /><span className="label">{t.chat.newChat}</span></button>
          )}
        </div>
        {w.waitingCount > 0 && <p className="chat-waiting status-warning" role="status">{words.waiting(w.waitingCount)}</p>}
        <div className="thread" ref={threadRef} onScroll={onThreadScroll}>
          <div className="thread-inner">
            {messages.length === 0 && (
              <div className="empty">
                <h2>{t.chat.emptyTitle}</h2>
                <p className="secondary">{t.chat.emptyHelp}{sampleShop && <> <span className="sample-line">{t.chat.sampleShop}</span></>}</p>
                {askBooks && <div className="chat-books"><BooksSetup compact onSaved={() => { markBooksAsked(); setAskBooks(false); }} /></div>}
                <div className="prompt-groups">
                  <div className="prompt-group">
                    <h3 id="check-heading">{t.today.check}</h3>
                    <p className="meta">{t.suggestions.checkHelp}</p>
                    <Suggestions items={checkLines} onAsk={askLine} disabled={cannotAsk} labelledby="check-heading" />
                  </div>
                  <div className="prompt-group">
                    <h3 id="record-heading">{mirror ? t.chat.bringIn : t.today.record}</h3>
                    <p className="meta">{mirror ? t.chat.bringInHelp : t.suggestions.recordHelp}</p>
                    {!mirror ? <Suggestions items={recordLines} onAsk={askLine} disabled={cannotAsk} labelledby="record-heading" /> : (
                      <ul className="suggestions" aria-labelledby="record-heading">
                        <li><Link className="chip job-udhaar" href="/records/parties">{t.chat.bringParties}</Link></li>
                        <li><Link className="chip job-stock" href="/records/stock">{t.chat.bringItems}</Link></li>
                      </ul>
                    )}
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
                        <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => void w.ask(m.retry!, undefined, m.then)}>
                          <RotateCw aria-hidden="true" />{t.chat.retry}
                        </button>
                      )}
                    </li>
                  );
                }
                const chart = chartFrom(m.toolCalls);
                const draft = m.toolCalls.find((c) => c.name === "draft_reminder" && typeof c.output.draft === "string");
                // "who owes me the most?" names one person: the buttons are for the people the answer names
                const owing = toRemind(m.toolCalls, m.text), remind = isLast && !busy ? owing : [];
                const missed = !!m.lost && !m.pending;           // say so, and offer lines to tap, not a list to retype
                const needsStatement = missed && isLast && !statements.length && aboutCash(m.question ?? "");
                const add = isLast && !busy && w.canSave ? toAdd(m.text, m.outcome) : null;
                const held = isLast && !busy ? heldUp(i) : null;
                let text = withoutSlipLines(m.text, m.pending);
                if (owing.length) text = text.split("\n").filter((l) => !SAY_DRAFT.test(l.trim())).join("\n");
                const sent = draft ? (draft.output.draft as string) : null;           // what the customer will read, set apart from the bot's words
                const split = !!sent && text.includes(sent);
                const shown = missed ? (isLast ? t.chat.didntGet : t.chat.didntGetOld) : split ? text.replace(sent!, "").trim() : text;
                return (
                  <li key={i} className="msg msg-assistant" ref={isLast ? lastRef : undefined}>
                    <span className="sr-only">{t.chat.bot}</span>
                    <RichText text={shown} />
                    {split && <div className="draft"><RichText text={sent!} /></div>}
                    {needsStatement && <p className="needs-statement">{t.chat.needStatement} <Link href="/records/cash">{t.chat.addStatement}</Link></p>}
                    {missed && isLast && <Suggestions onAsk={askLine} disabled={cannotAsk} label={t.chat.tryThese}
                      items={didYouMean(m.question ?? "", t.suggestions.miss, [...checkLines.slice(0, mirror ? 4 : 2), ...recordLines.slice(0, 2)], book, statements.length > 0)} />}
                    {m.pending && (
                      <EntrySlip index={i} pending={m.pending} state={m.pendingState} note={m.slipNote} canSave={w.canSave} lang={lang}
                                 onConfirm={() => void w.confirm(i, m.pending!)} onAgain={m.againOf ? () => void w.confirm(i, m.pending!, m.againOf) : undefined}
                                 onCancel={() => w.cancel(i)} after={afterSave(i)} then={m.then}
                                 taps={isLast && !busy ? m.taps : undefined} onTap={askLine}
                                 onChange={m.question ? () => { w.cancel(i); w.prefill(`${m.question} `); } : undefined} />
                    )}
                    {isLast && !busy && !m.pending && !!m.taps?.length && (
                      <div className="next-steps" role="group" aria-label={t.chat.next}>
                        {m.taps.map((x) => <button key={x.label} type="button" className="btn btn-secondary btn-sm" disabled={cannotAsk} onClick={() => askLine(x.say)}>{x.label}</button>)}
                      </div>
                    )}
                    {isLast && !busy && w.canSave && !!m.then?.length && !["open", "saving", "duplicate"].includes(m.pendingState ?? "") && (
                      <div className="next-steps" role="group" aria-label={t.chat.next}>
                        <button type="button" className="btn btn-secondary btn-sm" disabled={cannotAsk} onClick={() => void w.ask(m.then![0].say, "suggestion", m.then!.slice(1))}>{t.chat.nextItem(m.then[0].label)}</button>
                      </div>
                    )}
                    {(add || held) && (
                      <div className="next-steps" role="group" aria-label={t.chat.next}>
                        <button type="button" className="btn btn-secondary btn-sm" disabled={cannotAsk} onClick={() => askLine(add ? add.ask : held!)}>
                          {add ? t.chat.addParty(add.name) : t.chat.thenAsk(held!)}</button>
                      </div>
                    )}
                    {remind.length > 0 && (
                      <div className="next-steps" role="group" aria-label={t.chat.remindGroup}>
                        {remind.map((p) => (
                          <button key={p} type="button" className="btn btn-secondary btn-sm" disabled={cannotAsk}
                                  onClick={() => askLine(t.chat.askReminder(p))}>{t.chat.remind(p)}</button>
                        ))}
                      </div>
                    )}
                    {chart && <ForecastChart points={chart.points} alert={chart.alert} />}
                    {draft && <div className="next-steps"><WhatsAppButton text={draft.output.draft as string} phone={draft.output.phone as string | undefined}
                                                party={draft.output.party as string | undefined} words={t.chat} /></div>}
                    <div className="msg-footer">
                      {draft && <ShareButton text={draft.output.draft as string} label={t.chat.shareReminder} />}
                      {draft ? <CopyButton text={draft.output.draft as string} label={t.chat.copyReminder} copied={t.chat.copied} failed={t.chat.copyFailed} />
                             : <CopyButton text={plainText(shown) || (m.pending?.lines.join("\n") ?? "")} label={t.chat.copy}
                                           copied={t.chat.copied} failed={t.chat.copyFailed} />}
                      {m.toolCalls.length > 0 && (
                        <button type="button" className="btn btn-quiet btn-sm figures-btn"
                                data-figures={i} aria-expanded={evidence === i} aria-controls="evidence-region"
                                onClick={() => setEvidence(evidence === i ? null : i)}>
                          <ReceiptText aria-hidden="true" />{t.chat.figures}
                        </button>
                      )}
                      {(m.outcome === "not_understood" || m.outcome === "out_of_scope") && m.question
                        && w.account.status === "signed" && <HelpItLearn question={m.question} lang={lang} />}
                      {m.mode === "free" && provider !== "rules" && <span className="meta">{t.mode.instant}</span>}
                      {m.mode === "ai" && <span className="meta">{t.mode.byAi(provider ?? "")}</span>}
                    </div>
                  </li>
                );
              })}
              {busy && <Working text={t.chat.working} longer={t.chat.stillWorking} />}
            </ol>
            <div ref={endRef} />
            {showJump && messages.length > 0 && (
              <div className="jump-wrap">
                <button type="button" className="jump" aria-label={t.chat.jump} title={t.chat.jump}
                        onClick={() => endRef.current?.scrollIntoView({ behavior: smooth(), block: "end" })}>
                  <ArrowDown aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
        </div>

        <Composer value={w.input} onChange={w.setInput} onSubmit={() => void w.ask(w.input)} busy={busy}
                  onFiles={(f) => void w.onFiles(f)} uploading={w.uploading} focusKey={w.focusComposer}
                  placeholder={words.composer.placeholder} hint={words.composer.hint} />
        {w.notice && !(w.notice === OFFLINE_NOTICE && lastRole === "error") && <p className="status-error composer-notice" role="alert">{w.notice}</p>}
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
