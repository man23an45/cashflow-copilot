"use client";

// The signature element (DESIGN.md §15): an entry to save is shown as a
// paper slip (parchi) with ruled rows, like a khata. Nothing is written to the
// book until the owner presses Confirm; then a quiet green "✓ Saved" closes it,
// the same as on the website. No fake success: it only appears after the save
// succeeded. The entry's number is in Records → Entries log.
import { Check, Loader2 } from "lucide-react";
import { useEffect, useRef } from "react";

import type { Pending, Tap } from "@/lib/api";
import { t as en } from "@/lib/strings/en";
import { chatText, type ReplyLang } from "@/lib/strings/hi";

export type SlipState = "open" | "saving" | "saved" | "cancelled" | "failed" | "duplicate" | "waiting";

type Row = { label: string; value: string } | { warn: boolean; text: string };

/** "Label: value" lines become ruled rows; anything else is a note or warning.
 *  The first line repeats the slip's title ("Goods received: 20 cartons…",
 *  "Payment received from Sharma Stores: ₹15,000"), so it is re-labelled. */
function rows(lines: string[], title: string, w: ReturnType<typeof chatText>["rows"]): Row[] {
  return lines.flatMap((line): Row[] => {
    const warn = line.startsWith("⚠");
    const i = line.indexOf(": ");
    if (warn || i < 0) return [{ warn, text: line.replace(/^⚠\s*/, "") }];
    const label = line.slice(0, i), value = line.slice(i + 2);
    if (label === title) return [{ label: w.item, value }];
    const party = label.match(new RegExp(`^${title} (from|to) (.+)$`));
    if (party) return [{ label: party[1] === "from" ? w.from : w.to, value: party[2] }, { label: w.amount, value }];
    // Hinglish: "Gupta Kirana se payment aaya: ₹5,000", "Patel Traders ko payment kiya: ₹8,000"
    const hi = label.match(/^(.+) (se payment aaya|ko payment kiya)$/);
    if (hi) return [{ label: hi[2].startsWith("se") ? w.from : w.to, value: hi[1] }, { label: w.amount, value }];
    return [{ label, value }];
  });
}

/** The money line of a slip, split for reading only: the amount large, how it was worked out under it.
 *  Nothing is worked out here; a line in any other shape is shown exactly as it came. */
function moneyParts(value: string): { big: string; small: string } | null {
  if (value.includes("→")) return null;
  const sum = value.match(/^(.+) = (₹[\d,]+\.\d\d)(?: \((.+)\))?$/);
  if (sum) return { big: sum[2], small: [sum[1], sum[3]].filter(Boolean).join(" · ") };
  const plain = value.match(/^(₹[\d,]+\.\d\d)(?:,? ([^()]+?))?(?: \((.+)\))?$/);
  return plain ? { big: plain[1], small: [plain[2], plain[3]].filter(Boolean).join(" · ") } : null;
}

export function EntrySlip({ pending, state = "open", note, onConfirm, onAgain, onCancel, onChange, after, taps, onTap, then, index, canSave = true, lang }: {
  pending: Pending; state?: SlipState; note?: string; index: number; canSave?: boolean; lang?: ReplyLang;
  onConfirm: () => void; onAgain?: () => void; onCancel: () => void;
  onChange?: () => void;                              // put the owner's own words back in the box instead of saving this
  after?: { label: string; onClick: () => void };     // the way back once it is saved
  taps?: Tap[]; onTap?: (say: string) => void;        // the usual change to this slip, one press each
  then?: Tap[];                                       // the other items of the same message, after this one
}) {
  const id = `slip-${index}`;
  // the pressed button goes away: keep the keyboard and the screen reader on this slip
  const box = useRef<HTMLElement>(null);
  // the second question makes the slip taller: bring its buttons above the composer
  const askingAgain = state === "duplicate" && !!onAgain;
  useEffect(() => { if (askingAgain) box.current?.querySelector(".confirm-bar")?.scrollIntoView({ block: "nearest" }); }, [askingAgain]);
  const press = (fn: () => void) => () => { fn(); requestAnimationFrame(() => box.current?.focus({ preventScroll: true })); };
  const words = chatText(lang);
  const t = { ...en, slip: words.slip };
  const title = t.slip.titles[pending.action] ?? t.slip.fallbackTitle;
  // the lines are in the language the reply came in; an old English slip still reads right
  const lineTitle = /^(Maal |Kisse:|Kisko:|Tareekh:|Rakam:|Naya |Grahak:|Kharche |Kaise diya:|Pehle ka|Wapas hua maal:|Nuksaan:|Ghar ke liye|Paise wapas)|se payment aaya:|ko payment kiya:/
    .test(pending.lines.join("\n")) ? chatText("hinglish") : chatText("en");
  const all = rows(pending.lines, lineTitle.slip.titles[pending.action] ?? "", lineTitle.rows);
  const table = all.filter((r) => "label" in r) as { label: string; value: string }[];
  const notes = all.filter((r) => !("label" in r)) as { warn: boolean; text: string }[];
  const moneyAt = table.findIndex((r) => moneyParts(r.value));      // the first money line is what the entry is worth
  // cancelling an entry: "Cancel" alone could mean either thing, so both buttons say what happens to the entry
  const undoing = pending.action === "correction";
  const noPrice = pending.action === "sell_goods" && moneyAt < 0;
  const tapLabel = noPrice ? t.slip.lastPrice(taps?.[0]?.say.match(/₹[\d.,]*\d/)?.[0] ?? "") : pending.action === "sell_goods" ? t.slip.paidNow : t.slip.howPaid;
  const status = undoing && state === "cancelled" ? t.slip.kept : state === "duplicate" && onAgain ? t.slip.status.open : t.slip.status[state];

  return (
    <section ref={box} tabIndex={-1} className={`slip is-${state}${askingAgain ? " is-asking" : ""}`} aria-label={`${title} ${Math.floor(index / 2) + 1}`}>
      <div className="slip-head">
        <h2 id={`${id}-title`}>{title}</h2>
        {state !== "saved" && state !== "saving" && <span className="slip-status">{status}</span>}
      </div>
      <dl className="slip-rows">
        {table.map((r, i) => {
          const money = i === moneyAt ? moneyParts(r.value) : null;
          return (
            <div key={r.label} className={`slip-row${money ? " is-total" : ""}`}>
              <dt>{r.label}</dt>
              <dd>{money ? <>{money.big}{money.small && <span className="slip-how"> {money.small}</span>}</> : r.value}</dd>
            </div>
          );
        })}
      </dl>
      {notes.map((n) => (
        <p key={n.text} className={n.warn ? "slip-warn" : "slip-note meta"}>{n.warn ? `${t.slip.warning}${n.text}` : n.text}</p>
      ))}

      {noPrice && (state === "open" || state === "duplicate") && (
        <p className="slip-warn">{pending.data?.party ? t.slip.noPrice : t.slip.noPriceWalkIn}{state === "open" && canSave && onChange && !taps?.length && <>{" "}
          <button type="button" className="btn-link slip-link" onClick={onChange}>{t.slip.addPrice}</button></>}</p>
      )}

      {state === "open" && canSave && !!taps?.length && onTap && (
        <div className="slip-taps" role="group" aria-label={tapLabel}>
          <span className="meta" aria-hidden="true">{tapLabel}</span>
          {taps.map((x) => <button key={x.label} type="button" className="btn btn-secondary btn-sm" onClick={() => onTap(x.say)}>{x.label}</button>)}
        </div>
      )}
      {(state === "open" || state === "saving") && !!then?.length && <p className="slip-note meta">{t.slip.thenItems(then.map((x) => x.label).join(", "))}</p>}

      {state === "open" && !canSave && <p className="slip-note status-warning">{t.account.readOnly}</p>}
      {(state === "open" || state === "saving") && canSave && (
        <>
          {note ? <p className="slip-note status-error" role="alert">{note}</p> : <p className="slip-note meta">{undoing ? t.slip.checkCancel : t.slip.check}{state === "open" && onChange && !undoing && !noPrice && <>{" "}
            <button type="button" className="btn-link slip-link" onClick={onChange}>{t.slip.change}</button></>}</p>}
          <div className={`confirm-bar${undoing ? " is-undo" : ""}`}>
            {/* while it saves the buttons stay put (nothing jumps) but can't be pressed again */}
            <button type="button" className="btn btn-primary btn-sm" disabled={state === "saving"} aria-busy={state === "saving"} onClick={press(onConfirm)}>
              {state === "saving" ? <><Loader2 aria-hidden="true" className="spin" />{t.slip.status.saving}</> : undoing ? t.slip.cancelEntry : t.slip.confirm}</button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={state === "saving"} onClick={press(onCancel)}>{undoing ? t.slip.keepEntry : t.slip.cancel}</button>
          </div>
        </>
      )}
      {state === "saving" && <p className="sr-only" role="status">{t.slip.saving}</p>}
      {state === "waiting" && <p className="slip-note status-warning" role="status">{t.slip.waitingNote}</p>}
      {state === "saved" && (
        <div className="saved-line">
          <p className="saved-note"><Check aria-hidden="true" /><span><span className="sr-only">✓ </span>{t.slip.saved}</span></p>
          {after && canSave && <button type="button" className="btn-link slip-link" onClick={after.onClick}>{after.label}</button>}
        </div>
      )}
      {state === "cancelled" && <p className="slip-note meta">{note ?? (undoing ? t.slip.keptNote : t.slip.cancelledNote)}</p>}
      {state === "duplicate" && <p className="slip-note status-warning">{note}</p>}
      {/* The same entry twice in a few minutes: it can be right, so ask once more. "No" sits where Confirm was,
          so a hurried double tap never saves the second one. */}
      {state === "duplicate" && onAgain && canSave && (
        <div className="confirm-bar">
          <button type="button" className="btn btn-secondary btn-sm" onClick={press(onCancel)}>{t.slip.againNo}</button>
          <button type="button" className="btn btn-primary btn-sm" onClick={press(onAgain)}>{t.slip.againYes}</button>
        </div>
      )}
      {state === "failed" && <p className="slip-note status-error">{note ?? t.slip.failedNote}</p>}
    </section>
  );
}
