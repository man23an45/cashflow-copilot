"use client";

// The signature element (DESIGN.md §15): an entry to save is shown as a
// paper slip (parchi) with ruled rows, like a khata. Nothing is written to the
// book until the owner presses Confirm; then the slip is stamped with the real
// entry number the server returned. No fake success: the stamp only appears
// after the save succeeded.
import type { Pending } from "@/lib/api";

export type SlipState = "open" | "saving" | "saved" | "cancelled" | "failed";

const TITLES: Record<string, string> = {
  receive_goods: "Goods received",
  sell_goods: "Goods sold",
  payment_in: "Payment received",
  payment_out: "Payment made",
};

type Row = { label: string; value: string } | { warn: boolean; text: string };

/** "Label: value" lines become ruled rows; anything else is a note or warning.
 *  The first line repeats the slip's title ("Goods received: 20 cartons…",
 *  "Payment received from Sharma Stores: ₹15,000"), so it is re-labelled. */
function rows(lines: string[], title: string): Row[] {
  return lines.flatMap((line): Row[] => {
    const warn = line.startsWith("⚠");
    const i = line.indexOf(": ");
    if (warn || i < 0) return [{ warn, text: line.replace(/^⚠\s*/, "") }];
    const label = line.slice(0, i), value = line.slice(i + 2);
    if (label === title) return [{ label: "Item", value }];
    const party = label.match(new RegExp(`^${title} (from|to) (.+)$`));
    if (party) return [{ label: party[1] === "from" ? "From" : "To", value: party[2] }, { label: "Amount", value }];
    return [{ label, value }];
  });
}

export function EntrySlip({ pending, state = "open", savedId, onConfirm, onCancel, index }: {
  pending: Pending; state?: SlipState; savedId?: string; index: number;
  onConfirm: () => void; onCancel: () => void;
}) {
  const id = `slip-${index}`;
  const title = TITLES[pending.action] ?? "Entry to save";
  const all = rows(pending.lines, title);
  const table = all.filter((r) => "label" in r) as { label: string; value: string }[];
  const notes = all.filter((r) => !("label" in r)) as { warn: boolean; text: string }[];
  const status = { open: "Not saved yet", saving: "Saving…", saved: "Saved", cancelled: "Cancelled", failed: "Not saved" }[state];

  return (
    <section className={`slip is-${state}`} aria-labelledby={`${id}-title`}>
      <div className="slip-head">
        <h3 id={`${id}-title`}>{title}</h3>
        {state !== "saved" && <span className="slip-status">{status}</span>}
      </div>
      <dl className="slip-rows">
        {table.map((r) => (
          <div key={r.label} style={{ display: "contents" }}>
            <dt>{r.label}</dt>
            <dd>{r.value}</dd>
          </div>
        ))}
      </dl>
      {notes.map((n) => (
        <p key={n.text} className={n.warn ? "slip-warn" : "slip-note meta"}>{n.warn ? `Warning: ${n.text}` : n.text}</p>
      ))}

      {state === "open" && (
        <>
          <p className="slip-note meta">Check it. Nothing goes in your book until you press Confirm.</p>
          <div className="confirm-bar">
            <button type="button" className="btn btn-primary btn-sm" onClick={onConfirm}>Confirm and save</button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={onCancel}>Cancel</button>
          </div>
        </>
      )}
      {state === "saving" && <p className="slip-note meta" role="status">Saving to your book…</p>}
      {state === "saved" && (
        <p className="stamp"><span aria-hidden="true">✓</span>{savedId ? `Saved as entry ${savedId}` : "Saved"}</p>
      )}
      {state === "cancelled" && <p className="slip-note meta">Cancelled. Nothing was saved.</p>}
      {state === "failed" && <p className="slip-note status-error">Not saved. See the message below.</p>}
    </section>
  );
}
