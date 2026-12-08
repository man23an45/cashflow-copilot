"use client";

// "Figures behind this answer": the lookups an answer used and what they
// returned, in plain language, with links to the records they touched.
// Read only: it never offers Confirm and cannot save anything.
// Desktop: a complementary panel beside the conversation. Below 64rem: a dialog.
import { X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";

import type { ToolCall } from "@/lib/api";
import { t } from "@/lib/strings/en";

export const TOOL_LABELS: Record<string, string> = {
  get_data_coverage: "Statements loaded",
  get_cash_position: "Latest bank balance",
  get_cashflow_summary: "Cash-flow summary",
  list_transactions: "Transactions",
  get_largest_transactions: "Largest transactions",
  get_recurring_items: "Regular payments",
  get_forecast: "Projected balance",
  run_what_if: "What-if scenario",
  get_stock: "Stock of one item",
  get_low_stock: "Items below reorder level",
  get_balances: "Balances",
  list_stock_movements: "Stock movements",
  get_follow_ups: "Follow-ups",
  draft_reminder: "Reminder draft",
  get_activity_log: "Activity log",
  prepare_entry: "Entry checked (not saved)",
};

const KEY_LABELS: Record<string, string> = {
  item: "Item", quantity: "In stock", unit: "Unit", unit_note: "Pack", reorder_level: "Reorder level",
  below_reorder_level: "Below reorder?", last_movement: "Last movement", party: "Party", owes_you: "Owes you",
  you_owe: "You owe", customers_owe_you: "Customers owe you", you_owe_suppliers: "You owe suppliers",
  balance: "Balance", as_of: "As of", count: "Count", total: "Total", start_balance: "Start balance",
  end_balance: "End balance", lowest_balance: "Lowest balance", lowest_on: "Lowest on", until: "Until",
  first_date_below_alert: "First below alert", min_balance_alert: "Alert level", short_by: "Short by",
  usual_supplier: "Usual supplier", total_due: "Total due",
};

type Row = { label: string; value: string };
const isMoney = (v: unknown): v is { display: string } => !!v && typeof v === "object" && "display" in (v as object);

function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (isMoney(v)) return v.display;
  if (Array.isArray(v)) return `${v.length} ${v.length === 1 ? "row" : "rows"}`;
  if (typeof v === "object") {
    const o = v as Record<string, unknown>;
    if ("date" in o && "type" in o) {
      const d = new Date(`${o.date}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
      return [d, `${o.quantity ?? ""} ${o.type}`.trim(), o.party].filter(Boolean).join(" · ");
    }
    return Object.values(o).map(show).join(" · ");
  }
  return String(v);
}

function rowsOf(output: Record<string, unknown>): Row[] {
  return Object.entries(output)
    .filter(([k]) => !["chart", "sku", "draft", "note", "weekly_balances", "scheduled", "assumptions"].includes(k))
    .slice(0, 12)
    .map(([k, v]) => ({ label: KEY_LABELS[k] ?? k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), value: show(v) }));
}

/** Items and parties named in the outputs, for "Records it touched". */
function touched(calls: ToolCall[]) {
  const items = new Set<string>(), parties = new Set<string>();
  const walk = (v: unknown, key = "") => {
    if (Array.isArray(v)) v.forEach((x) => walk(x, key));
    else if (v && typeof v === "object") Object.entries(v as Record<string, unknown>).forEach(([k, x]) => walk(x, k));
    else if (typeof v === "string") {
      if (key === "item") items.add(v);
      if (key === "party" || key === "usual_supplier") parties.add(v);
    }
  };
  calls.forEach((c) => walk(c.output));
  return { items: [...items].slice(0, 6), parties: [...parties].slice(0, 6) };
}

function Content({ question, calls, onClose, hid }: { question?: string; calls: ToolCall[]; onClose: () => void; hid: string }) {
  const tch = touched(calls);
  return (
    <>
      <div className="evidence-head">
        <h2 id={hid}>{t.evidence.title}</h2>
        <button type="button" className="btn btn-quiet" onClick={onClose} aria-label={t.evidence.close}>
          <X aria-hidden="true" width={18} height={18} />
        </button>
      </div>
      {question && <p className="meta" style={{ margin: 0 }}>{t.evidence.for(question)}</p>}
      {calls.length === 0 && <p className="meta">{t.evidence.none}</p>}
      {calls.map((c, i) => (
        <div key={i}>
          <h3>{t.evidence.lookup(i + 1, TOOL_LABELS[c.name] ?? c.name)}</h3>
          <dl>
            {rowsOf(c.output).map((r) => (
              <div key={r.label} style={{ display: "contents" }}>
                <dt>{r.label}</dt><dd>{r.value}</dd>
              </div>
            ))}
          </dl>
          <details>
            <summary>{t.evidence.raw}</summary>
            <pre>{JSON.stringify(c.output, (k, v) => (k === "chart" ? undefined : v), 2)}</pre>
          </details>
        </div>
      ))}
      {(tch.items.length > 0 || tch.parties.length > 0) && (
        <div>
          <h3>{t.evidence.touched}</h3>
          <ul className="ledger">
            {tch.items.map((it) => (
              <li key={`i-${it}`}><Link className="ledger-row" href={`/records/stock?item=${encodeURIComponent(it)}`}>
                {t.evidence.inStock(it)} <span aria-hidden="true">→</span></Link></li>
            ))}
            {tch.parties.map((p) => (
              <li key={`p-${p}`}><Link className="ledger-row" href={`/records/parties?party=${encodeURIComponent(p)}`}>
                {t.evidence.inParties(p)} <span aria-hidden="true">→</span></Link></li>
            ))}
          </ul>
        </div>
      )}
      <p className="evidence-note">{t.evidence.note}</p>
    </>
  );
}

export function EvidencePanel({ open, question, calls, onClose }: {
  open: boolean; question?: string; calls: ToolCall[]; onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = dialogRef.current;
    if (!d) return;
    const small = window.matchMedia("(max-width: 64rem)").matches;
    if (open && small && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open, calls]);

  if (!open) return <dialog ref={dialogRef} className="evidence-dialog" />;
  return (
    <>
      <aside className="evidence desktop" aria-labelledby="evidence-title">
        <Content question={question} calls={calls} onClose={onClose} hid="evidence-title" />
      </aside>
      <dialog ref={dialogRef} className="evidence-dialog" aria-labelledby="evidence-title-d"
              onClose={onClose} onClick={(e) => { if (e.target === dialogRef.current) onClose(); }}>
        <div className="evidence"><Content question={question} calls={calls} onClose={onClose} hid="evidence-title-d" /></div>
      </dialog>
    </>
  );
}
