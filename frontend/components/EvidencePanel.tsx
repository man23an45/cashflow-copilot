"use client";

// "Figures behind this answer": the lookups an answer used and what they
// returned, in plain language, with links to the records they touched.
// Read only: it never offers Confirm and cannot save anything.
// Desktop: a complementary panel beside the conversation. Below 64rem: a dialog.
import { X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";

import { Amount } from "@/components/Amount";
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
  get_activity_log: "Saved entries",
  get_sales_and_expenses: "Sales and expenses", get_sold: "Sold in this period", get_best_sellers: "Sold most", get_supplier_payments: "Paid to suppliers",
  get_money_received: "Money received", get_goods_received: "Goods received", get_returns_and_losses: "Returns, losses and home use",
  get_stock_on: "Stock on that day", get_invoice: "Invoice",
  prepare_entry: "Entry checked",
};

const KEY_LABELS: Record<string, string> = {
  item: "Item", quantity: "In stock", unit: "Unit", unit_note: "Pack", reorder_level: "Reorder level",
  below_reorder_level: "Below reorder?", last_movement: "Last movement", party: "Party", owes_you: "Owes you",
  you_owe: "You owe", customers_owe_you: "Customers owe you", you_owe_suppliers: "You owe suppliers",
  balance: "Balance", as_of: "As of", count: "Count", total: "Total", start_balance: "Start balance",
  end_balance: "End balance", lowest_balance: "Lowest balance", lowest_on: "Lowest on", until: "Until",
  first_date_below_alert: "First below alert", min_balance_alert: "Alert level", short_by: "Short by",
  usual_supplier: "Usual supplier", total_due: "Total due", low_stock: "Low items", items: "Items", summary: "Entry",
  unpaid_sales_invoices: "Unpaid invoices", unpaid_purchase_bills: "Unpaid bills", open_invoices: "Unpaid bills",
  follow_ups: "Follow up with", total_to_collect: "To collect", transactions: "Transactions", by_category: "By category",
  money_in: "Money in", money_out: "Money out", net: "Net change", closing_balance: "Closing balance", period: "Period",
  sales_total: "Sales", sales_paid_now: "Paid on the spot", sales_on_credit: "On credit", expenses_total: "Expenses",
  returned_total: "Returned by customers", sales_after_returns: "Sales after returns", taken_home: "Taken for home",
  expenses_by_category: "Expenses by type", paid_by_method: "How it was paid", recurring_in: "Regular money in",
  recurring_out: "Regular money out", estimated_irregular_in: "Other money in (estimate)", phone: "Phone", kind: "Type",
  estimated_irregular_out: "Other money out (estimate)", monthly_fixed_out: "Regular payments a month",
  monthly_regular_in: "Regular money in a month", total_of_matched: "Total", matched: "How many", entries: "Entries",
  baseline: "Without this change", scenario: "With this change", difference_in_end_balance: "Change at the end",
  difference_in_lowest_balance: "Change at the lowest point", accounts: "Bank accounts added up", error: "Result",
};
// kept out of the panel: how the app works inside, not figures from the shop's book
const HIDDEN = new Set(["chart", "sku", "draft", "note", "weekly_balances", "scheduled", "assumptions", "status", "instruction",
  "counts", "category_filter", "pay_link", "loaded"]);
const MAX_LINES = 5;

/** One row of a list ("Reddy Supermart · ₹27,000.00 · INV-102"), money and names only. */
function line(v: unknown): string {
  if (v === null || typeof v !== "object") return show(v);
  if (isMoney(v)) return v.display;
  const o = v as Record<string, unknown>;
  const name = o.item ?? o.party ?? o.name ?? o.category ?? o.description ?? o.id;
  const amount = o.outstanding ?? o.balance ?? o.typical_amount ?? o.amount;
  const count = o.quantity !== undefined && o.unit !== undefined ? `${o.quantity} ${o.unit}` : null;
  const text = o.summary ? String(o.summary).split(";")[0] : null;
  return [text ?? name, count, amount !== undefined ? show(amount) : null, o.invoice].filter(Boolean).map(String).join(" · ");
}

type Entry = { name: string; fig: string; sub: string };
type Row = { label: string; value: string; list?: Entry[]; more?: number };

/** A list of people, goods or bills as rows (name, figure, small print). Any other shape stays as text. */
function entriesOf(v: unknown): Entry[] | null {
  if (!Array.isArray(v) || v.length === 0) return null;
  const out = v.slice(0, MAX_LINES).map((x): Entry | null => {
    if (!x || typeof x !== "object" || isMoney(x)) return null;
    const o = x as Record<string, unknown>;
    const name = o.item ?? o.party ?? o.name ?? o.category ?? o.description;
    const amount = o.outstanding ?? o.balance ?? o.typical_amount ?? o.amount ?? o.owes_you ?? o.you_owe;
    const count = o.quantity !== undefined && o.unit !== undefined ? `${o.quantity} ${o.unit}` : null;
    const fig = isMoney(amount) ? amount.display : count;
    if (typeof name !== "string" || !fig) return null;
    const late = typeof o.days_overdue === "number" && o.days_overdue > 0 ? t.today.daysOverdue(o.days_overdue) : null;
    const bill = o.invoice ?? (Array.isArray(o.invoices) ? o.invoices.filter((i) => typeof i === "string").join(", ") : null);
    return { name, fig, sub: [bill, late, isMoney(amount) ? count : null].filter(Boolean).map(String).join(" · ") };
  });
  return out.every(Boolean) ? (out as Entry[]) : null;
}
const isMoney = (v: unknown): v is { display: string } => !!v && typeof v === "object" && "display" in (v as object);

const ISO = /^\d{4}-\d{2}-\d{2}$/;
function show(v: unknown): string {
  if (typeof v === "string" && ISO.test(v)) {
    return new Date(`${v}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }).replace("Sept", "Sep");
  }
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (isMoney(v)) return v.display;
  if (Array.isArray(v)) {
    const rest = v.length - MAX_LINES;
    return [...v.slice(0, MAX_LINES).map(line), ...(rest > 0 ? [t.evidence.more(rest)] : [])].join("\n");
  }
  if (typeof v === "object") {
    const o = v as Record<string, unknown>;
    if ("lowest_balance" in o && "end_balance" in o) {          // a forecast: where it ends and how low it goes
      return [["Ends at", o.end_balance], ["lowest", o.lowest_balance], ["on", o.lowest_on]].map(([k, x]) => `${k} ${show(x)}`).join(", ")
        .replace(", on ", " on ");
    }
    if ("from" in o && "to" in o) return `${show(o.from)} to ${show(o.to)}`;
    if ("date" in o && "type" in o) {
      const d = new Date(`${o.date}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }).replace("Sept", "Sep");
      return [d, `${o.quantity ?? ""} ${o.type}`.trim(), o.party].filter(Boolean).join(" · ");
    }
    return Object.values(o).map(show).join(" · ");
  }
  return String(v);
}

function rowsOf(output: Record<string, unknown>): Row[] {
  return Object.entries(output)
    .filter(([k, v]) => !HIDDEN.has(k) && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0))
    .slice(0, 14)
    .map(([k, v]) => ({ label: KEY_LABELS[k] ?? k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), value: show(v),
      list: entriesOf(v) ?? undefined, more: Array.isArray(v) && v.length > MAX_LINES ? v.length - MAX_LINES : undefined }));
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

function Content({ question, calls, onClose, onLeave, hid }: {
  question?: string; calls: ToolCall[]; onClose: () => void; onLeave: () => void; hid: string;
}) {
  // on a phone the panel covers the chat: following one of its links puts it away
  const leave = () => { if (window.matchMedia("(max-width: 64rem)").matches) onLeave(); };
  const tch = touched(calls);
  return (
    <>
      <div className="evidence-head">
        <h2 id={hid}>{t.evidence.title}</h2>
        <button type="button" className="icon-round" onClick={onClose} aria-label={t.evidence.close} title={t.evidence.close}>
          <X aria-hidden="true" />
        </button>
      </div>
      {question && <p className="meta" style={{ margin: 0 }}>{t.evidence.for(question)}</p>}
      {calls.length === 0 && <p className="meta">{t.evidence.none}</p>}
      {calls.map((c, i) => (
        <div key={i}>
          <h3>{t.evidence.lookup(TOOL_LABELS[c.name] ?? "Figures")}</h3>
          <dl>
            {rowsOf(c.output).map((r) => (
              <div key={r.label} className={r.list ? "ev-list" : "ev-row"}>
                <dt>{r.label}</dt>
                {!r.list ? <dd className={r.value.includes("\n") ? "ev-lines" : undefined}><Amount>{r.value}</Amount></dd> : r.list.map((e, k) => (
                  <dd key={k}><span>{e.name}{e.sub && <span className="sub">{e.sub}</span>}</span><span className="fig"><Amount>{e.fig}</Amount></span></dd>
                ))}
                {r.list && r.more && <dd className="meta">{t.evidence.more(r.more)}</dd>}
              </div>
            ))}
          </dl>
        </div>
      ))}
      {(tch.items.length > 0 || tch.parties.length > 0) && (
        <div>
          <h3>{t.evidence.touched}</h3>
          <ul className="ledger">
            {tch.items.map((it) => (
              <li key={`i-${it}`}><Link className="ledger-row" onClick={leave} href={`/records/stock?item=${encodeURIComponent(it)}`}>
                {t.evidence.inStock(it)}</Link></li>
            ))}
            {tch.parties.map((p) => (
              <li key={`p-${p}`}><Link className="ledger-row" onClick={leave} href={`/records/parties?party=${encodeURIComponent(p)}`}>
                {t.evidence.inParties(p)}</Link></li>
            ))}
          </ul>
        </div>
      )}
      <p className="evidence-note">{t.evidence.note}</p>
    </>
  );
}

export function EvidencePanel({ open, question, calls, onClose, onLeave }: {
  open: boolean; question?: string; calls: ToolCall[]; onClose: () => void; onLeave: () => void;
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
        <Content question={question} calls={calls} onClose={onClose} onLeave={onLeave} hid="evidence-title" />
      </aside>
      <dialog ref={dialogRef} className="evidence-dialog" aria-labelledby="evidence-title-d"
              onClose={onClose} onClick={(e) => { if (e.target === dialogRef.current) onClose(); }}>
        <div className="evidence"><Content question={question} calls={calls} onClose={onClose} onLeave={onLeave} hid="evidence-title-d" /></div>
      </dialog>
    </>
  );
}
