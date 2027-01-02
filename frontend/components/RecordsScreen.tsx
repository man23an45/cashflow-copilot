"use client";

// Records: the evidence behind any answer. Stock, parties and dues, the entries
// log, and statements and cash. Every figure comes from POST /api/records
// (tested backend functions); rows pre-fill Chat with a question.
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { FileUp } from "lucide-react";

import { Amount } from "@/components/Amount";
import { ForecastChart } from "@/components/ForecastChart";
import { type Money, type Records } from "@/lib/api";
import { useShopData } from "@/lib/shopData";
import { t } from "@/lib/strings/en";
import { ExportGuides } from "@/components/ExportGuides";
import { SkeletonRows } from "@/components/SkeletonRows";
import { ExportForCA, ItemsImport, PartiesImport } from "@/components/BooksTools";
import { lateClass, stockClass } from "@/lib/urgency";
import { useWorkspace } from "@/lib/workspace";

import { CopyButton } from "@/components/CopyButton";
import { RowMenu, type RowAction } from "@/components/RowMenu";
import { ShareButton } from "@/components/ShareButton";
import { isMirror } from "@/lib/books";
import { daysSince } from "@/lib/dates";
import { type Section } from "@/lib/sections";
export const SECTION_LABEL: Record<Section, string> = { stock: t.records.stock, parties: t.records.parties, entries: t.records.entries, cash: t.records.cash };

const day = (iso: string) => new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }).replace("Sept", "Sep");
/** A date in the last ten months or so is clear without its year. */
const shortDay = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString("en-IN",
  { day: "numeric", month: "short", ...(Math.abs(daysSince(iso.slice(0, 10))) < 300 ? {} : { year: "numeric" }) }).replace("Sept", "Sep");
const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
const localDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function useHighlight(key: string) {
  const sp = useSearchParams();
  const want = sp.get(key);
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (want) ref.current?.scrollIntoView({ block: "center" }); }, [want]);
  return { want, ref };
}

/** A long list gets a box to find a name in; a short one doesn't need it. */
function useFind(id: string, total: number, words: { label: string; help: string }) {
  const [find, setFind] = useState("");
  const q = total > 10 ? find.trim().toLowerCase() : "";
  const has = (name: string) => q.split(/\s+/).every((x) => name.toLowerCase().includes(x));
  const box = (shown: number) => total > 10 && (
    <>
      <div className="field">
        <label htmlFor={id}>{words.label}</label>
        <input id={id} type="search" value={find} placeholder={words.help} autoComplete="off" onChange={(e) => setFind(e.target.value)} />
        <span className="sr-only" role="status">{q ? t.records.found(shown) : ""}</span>
      </div>
      {q && !shown && <p className="secondary">{t.records.noName}</p>}
    </>
  );
  return { q, has, box };
}
/** "Milk 500 ml" already says 500 ml: the size is shown beside a name only when the name doesn't. */
const sizeBeside = (name: string, note?: string) => !!note && !name.toLowerCase().replace(/\s/g, "").includes(note.toLowerCase().replace(/\s/g, ""));

function Stock({ r }: { r: Records }) {
  const { want, ref } = useHighlight("item");
  const low = new Map(useWorkspace().overview?.attention?.low_stock.map((x) => [x.item, x.usual_supplier]));
  const { book, canSave } = useWorkspace();
  const can = canSave && !isMirror(book);
  // "came in" starts from the last delivery of this item: its usual count and supplier
  const lastIn = new Map((book?.movements ?? []).filter((m) => m.type === "received" && m.party).map((m) => {
    const it = book!.items.find((i) => i.sku === m.sku);
    return [m.sku, `Received ${Number(m.qty)} ${it?.unit ?? ""} of ${it?.name ?? ""} from ${m.party}`];
  }));
  const { has, box } = useFind("find-item", r.stock.length, { label: t.records.findItem, help: t.records.findItemHelp });
  if (!r.stock.length) return <div className="empty-state"><p>{isMirror(book) ? t.records.noItemsMirror : t.records.noItems}</p></div>;
  const shown = r.stock.filter((s) => has(s.item));
  const lowItems = r.stock.filter((s) => s.below_reorder_level);
  const from = [...new Set(lowItems.map((s) => low.get(s.item) ?? ""))].sort((a, b) => Number(!a) - Number(!b) || a.localeCompare(b));
  const orderList = [t.records.orderTitle(shortDay(localDay(new Date()))), ...from.flatMap((f) => ["", ...(f || from.length > 1 ? [f || t.records.noSupplier] : []),
    ...lowItems.filter((s) => (low.get(s.item) ?? "") === f).map((s) => `• ${s.item}: ${t.records.left(s.quantity, s.unit)}`)])].join("\n");
  return (
    <>
    {lowItems.length > 0 && (
      <div className="order-list">
        <p className="meta">{t.records.orderHelp(lowItems.length)}</p>
        <div className="next-steps"><ShareButton text={orderList} label={t.records.shareOrder} /><CopyButton text={orderList} label={t.records.copyOrder} /></div>
      </div>
    )}
    {box(shown.length)}
    <ul className="ledger">
      {[...shown.filter((s) => s.below_reorder_level && stockClass(s.quantity) === "low"), ...shown.filter((s) => s.below_reorder_level && stockClass(s.quantity) !== "low"), ...shown.filter((s) => !s.below_reorder_level)].map((s) => {
        const last = s.last_movement;
        const hit = want === s.item;
        return (
          <li key={s.sku} ref={hit ? ref : undefined}>
            <RowMenu open={hit} actions={can ? [
              { label: t.records.do.sold, fill: `Sold 1 ${s.item} ` },
              { label: t.records.do.cameIn, fill: lastIn.get(s.sku) ?? `Received 1 ${s.item} from ` },
              { label: t.records.do.damaged, fill: `1 ${s.item} damaged` },
              { label: t.records.do.whoBought, ask: `Who bought ${s.item}?` },
            ] : [{ label: t.records.do.whoBought, ask: `Who bought ${s.item}?` }]} head={<>
              <span>{s.item}{sizeBeside(s.item, s.unit_note) ? <span className="meta"> ({s.unit_note})</span> : null}
                <span className="sub">
                  {t.records.reorder} {s.reorder_level}
                  {low.get(s.item) ? ` · ${t.records.usually(low.get(s.item)!)}` : last && <> · {last.quantity} {last.type === "returned by" || last.type === "returned to" ? "returned" : last.type} {shortDay(last.date)}
                    {last.party && <span className="wide-only">{` · ${last.party}`}</span>}</>}
                </span>
              </span>
              <span className={`fig ${s.below_reorder_level ? stockClass(s.quantity) : ""}`}>
                {s.below_reorder_level && stockClass(s.quantity) === "low" ? t.records.out : <>{s.quantity} {s.unit}{s.below_reorder_level ? ` · ${t.records.low}` : ""}</>}
              </span></>} />
          </li>
        );
      })}
    </ul>
    </>
  );
}

function Parties({ r }: { r: Records }) {
  const { book, canSave } = useWorkspace();
  const can = canSave && !isMirror(book);
  const { want, ref } = useHighlight("party");
  const d = t.records.do;
  const actions = (p: Records["parties"][number], due: boolean): RowAction[] => {
    const call: RowAction[] = p.phone ? [{ label: d.call, href: `tel:${p.phone.replace(/[^\d+]/g, "")}` }] : [];
    if (p.kind === "supplier") return [
      ...(can && due ? [{ label: d.paidThem(p.balance.display), ask: `Paid ${p.balance.display} to ${p.party}`, main: true }, { label: d.paidPart, fill: `Paid to ${p.party} ₹` }] : []),
      ...(can ? [{ label: d.cameIn, fill: `Received from ${p.party}: ` }] : []), { label: d.iBought, ask: `What did I buy from ${p.party}?` }, ...call];
    return [
      ...(can && due ? [{ label: d.paidAll(p.balance.display), ask: `${p.party} paid ${p.balance.display}`, main: true }, { label: d.paidPart, fill: `${p.party} paid ₹` }] : []),
      ...(can ? [{ label: d.newSale, fill: `Sold to ${p.party}: ` }] : []),
      ...(due ? [{ label: d.reminder, ask: t.ask.reminder(p.party) }] : []), { label: d.theyBought, ask: `What did ${p.party} buy?` }, ...call];
  };
  const { q, has, box } = useFind("find-party", r.parties.length, { label: t.records.findParty, help: t.records.findPartyHelp });
  const shown = r.parties.filter((p) => has(p.party));
  const group = (kind: "customer" | "supplier", title: string, word: string) => (!q || shown.some((p) => p.kind === kind)) && (
    <div className="group">
      <h3>{title}</h3>
      {!r.parties.some((p) => p.kind === kind) && <p className="secondary" style={{ margin: 0 }}>{t.records.noParties(kind)}</p>}
      <ul className="ledger">
        {shown.filter((p) => p.kind === kind).map((p) => {
          const due = Number(p.balance.value) > 0;
          const hit = want === p.party;
          const one = p.open_invoices.length === 1 ? p.open_invoices[0] : null;      // one bill says it all on the row itself
          return (
            <li key={p.party} ref={hit ? ref : undefined}>
              <RowMenu open={hit} actions={actions(p, due)} head={<>
                <span>{p.party}
                  <span className={`sub ${lateClass(p.days_overdue)}`}>
                    {one ? <span className="sub-bill">{p.days_overdue > 0 ? one.invoice : t.records.bill(one.invoice, shortDay(one.due))} · </span>
                      : p.open_invoices.length > 1 && <span className="sub-bill">{t.records.bills(p.open_invoices.length)} · </span>}
                    {due ? (p.days_overdue > 0 ? t.today.daysOverdue(p.days_overdue) : word) : t.records.settled}
                  </span>
                  {p.advance && <span className="sub">{t.records.advance(p.advance.display, kind)}</span>}
                </span>
                <span className="fig"><Amount>{p.balance.display}</Amount></span></>}>
              {p.open_invoices.length > 1 && (
                <div className="table-frame">
                  <table className="invoice-table">
                    <colgroup><col className="col-bill" /><col /><col className="col-amount" /></colgroup>
                    <thead><tr><th>{t.records.invoice}</th><th>{t.records.due}</th><th className="num">{t.records.outstanding}</th></tr></thead>
                    <tbody>
                      {p.open_invoices.map((i) => (
                        <tr key={i.invoice}>
                          <td>{i.invoice}</td>
                          <td className={lateClass(i.days_overdue)}>{shortDay(i.due)}{i.days_overdue > 0 ? ` · ${t.records.late(i.days_overdue)}` : ""}</td>
                          <td className="num"><Amount>{i.outstanding.display}</Amount></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              </RowMenu>
            </li>
          );
        })}
      </ul>
    </div>
  );
  return (
    <>
      {r.dues && (
        <ul className="ledger ledger-sums">
          <li><div className="ledger-row"><span>{t.today.toCollect}</span><span className="fig"><Amount>{r.dues.to_collect.display}</Amount></span></div></li>
          <li><div className="ledger-row"><span>{t.today.toPay}</span><span className="fig"><Amount>{r.dues.to_pay.display}</Amount></span></div></li>
        </ul>
      )}
      {box(shown.length)}
      {group("customer", t.records.customers, t.records.owesYou)}
      {group("supplier", t.records.suppliers, t.records.youOwe)}
    </>
  );
}

const cancelAsk = t.records.askCancel;
/** One entry: what, who, when. The rest of its slip is behind the row, with the way to cancel it. */
function Entry({ e, open }: { e: Records["entries"][number]; open: boolean }) {
  const { ask, canSave, busy } = useWorkspace();
  const [title, ...rest] = e.summary.split("; ");
  const who = rest.find((x) => /^(To|From): /.test(x));
  const more = rest.filter((x) => x !== who && !/^Date: |^Cancels: |stays in your records/.test(x));
  const can = canSave && !e.reversed_by && !["correction", "import_rows"].includes(e.action);
  return (
    <details className="entry" open={open || undefined}>
      <summary className={`ledger-row${open ? " highlight" : ""}`}>
        <span><span className={e.reversed_by ? "is-cancelled" : undefined}>{title}</span>
          <span className="sub">{[e.reversed_by ? t.common.cancelledBy(e.reversed_by) : null, who?.replace(": ", " "), clock(e.at)].filter(Boolean).join(" · ")}</span></span>
        <span className="entry-id">{e.id}</span>
      </summary>
      <div className="entry-more">
        {more.length > 0 && <ul>{more.map((x) => <li key={x}>{x}</li>)}</ul>}
        {can && <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => void ask(cancelAsk(e.id), "suggestion")}>{t.records.cancelEntry}</button>}
      </div>
    </details>
  );
}

function Entries({ r }: { r: Records }) {
  const { want, ref } = useHighlight("entry");
  const [find, setFind] = useState("");
  if (!r.entries.length) return <div className="empty-state"><p>{t.records.noEntries}</p></div>;
  const q = find.trim().toLowerCase();
  const shown = q ? r.entries.filter((e) => `${e.id} ${e.summary}`.toLowerCase().includes(q)) : r.entries;
  const now = new Date(), today = localDay(now), before = localDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1));
  const days: { key: string; rows: Records["entries"] }[] = [];
  for (const e of shown) {
    const key = localDay(new Date(e.at));
    if (days.at(-1)?.key === key) days.at(-1)!.rows.push(e); else days.push({ key, rows: [e] });
  }
  return (
    <>
      {r.entries.length > 10 && (
        <div className="field">
          <label htmlFor="find-entry">{t.records.findEntry}</label>
          <input id="find-entry" type="search" value={find} placeholder={t.records.findHelp} onChange={(e) => setFind(e.target.value)} />
          <span className="sr-only" role="status">{q ? t.records.found(shown.length) : ""}</span>
        </div>
      )}
      {q && !shown.length && <p className="secondary">{t.records.noMatch}</p>}
      {days.map((d) => (
        <div className="group" key={d.key}>
          <h3>{d.key === today ? t.records.today : d.key === before ? t.records.yesterday : day(d.key)}</h3>
          <ul className="ledger">
            {d.rows.map((e) => <li key={e.id} ref={want === e.id ? ref : undefined}><Entry e={e} open={want === e.id} /></li>)}
          </ul>
        </div>
      ))}
    </>
  );
}

type Tx = { date: string; description: string; amount: Money; category: string };
type Rec = { name: string; category: string; cadence: string; typical_amount: Money; next_due: string };

function Cash({ r }: { r: Records }) {
  const w = useWorkspace();
  const c = r.cash as null | {
    position: { balance?: Money; as_of?: string; accounts?: number; error?: string };
    summary: { period: { from: string; to: string }; money_in: Money; money_out: Money; net: Money; by_category?: Record<string, Money> };
    recurring: { items: Rec[] };
    forecast: { chart?: { date: string; balance: string }[]; min_balance_alert: Money | null; lowest_balance: Money; lowest_on: string };
    largest_out: { transactions: Tx[] }; largest_in: { transactions: Tx[] };
  };
  const [allRegular, setAllRegular] = useState(false);
  const isSample = w.statements.length === 1 && w.statements[0].name.startsWith("sample-statement");
  const from = c?.position.as_of;
  const old = from ? daysSince(from) : 0;
  const spent = Object.entries(c?.summary.by_category ?? {}).filter(([, v]) => Number(v.value) < 0).slice(0, 5);   // the backend sends the largest first
  const regular = c?.recurring.items ?? [];
  const upload = (
      <div className="group">
        <h3>{t.records.statements}</h3>
        <p className="meta" style={{ margin: "0 0 var(--space-2)" }}>{t.records.statementsHelp}</p>
        {w.canSave && <div className="field-row">
          <label className="upload" aria-busy={w.uploading}>
            <input type="file" accept=".csv,.xlsx,.pdf,text/csv,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" multiple className="sr-only" disabled={w.uploading}
                   onChange={(e) => { void w.onFiles(e.target.files); e.target.value = ""; }} />
            <FileUp aria-hidden="true" />{w.uploading ? t.composer.importing : t.records.upload}
          </label>
          {!w.statements.length && <button type="button" className="btn-link" disabled={w.uploading} onClick={() => void w.useSample()}>{t.records.useSample}</button>}
        </div>}
        <ExportGuides target="statement" />
        {w.statements.length > 0 && (
          <ul className="ledger" style={{ marginTop: "var(--space-2)" }}>
            {w.statements.map((s) => (
              <li key={s.name}><div className="ledger-row"><span>{s.name}<span className="sub">{s.from && s.to ? `${day(s.from)} – ${day(s.to)}` : ""}</span>
                {s.warnings.map((x, i) => <span key={i} className="sub status-warning">{x}</span>)}</span>
                <span className="fig fig-act"><span>{s.register ? t.records.salesEntries(s.imported) : t.records.transactions(s.imported)}</span>
                  {w.canSave && w.statements.length > 1 && <button type="button" className="btn-link" aria-label={t.records.removeOneLabel(s.name)} onClick={() => void w.removeStatements(s.name)}>{t.records.removeOne}</button>}</span></div></li>
            ))}
          </ul>
        )}
        {isSample && <p className="meta">{t.records.sampleNote}</p>}
        {w.canSave && w.statements.length > 0 && <button type="button" className="btn-link" onClick={() => void w.removeStatements()}>{w.statements.length > 1 ? t.records.removeAll : t.records.remove}</button>}
      </div>
  );
  return (
    <>
      {w.notice && <p className="status-error" role="alert">{w.notice}</p>}
      {!c && upload}
      {!c && <div className="empty-state"><p>{t.records.noStatements}</p></div>}
      {c && (
        <>
          <div className="group">
            <div className="section-head"><h3>{t.records.balance}</h3>
              {c.position.as_of && <span className="meta">{day(c.position.as_of)}</span>}</div>
            {/* a UPI list has no balance: say so, never make one up */}
            {c.position.balance
              ? <p className="big-fig" style={{ margin: 0 }}><Amount>{c.position.balance.display}</Amount></p>
              : <p className="meta" style={{ margin: 0 }}>{c.position.error}</p>}
            {(c.position.accounts ?? 1) > 1 && <p className="meta" style={{ margin: 0 }}>{t.records.accounts(c.position.accounts!)}</p>}
            <ul className="ledger ledger-sums" style={{ marginTop: "var(--space-2)" }}>
              <li><div className="ledger-row"><span>{t.records.moneyIn}<span className="sub">{day(c.summary.period.from)} – {day(c.summary.period.to)}</span></span><span className="fig"><Amount>{c.summary.money_in.display}</Amount></span></div></li>
              <li><div className="ledger-row"><span>{t.records.moneyOut}</span><span className="fig"><Amount>{c.summary.money_out.display}</Amount></span></div></li>
            </ul>
          </div>
          {spent.length > 0 && (
            <div className="group">
              <h3>{t.records.whereWent}</h3>
              <ul className="ledger ledger-sums">
                {spent.map(([name, v]) => (
                  <li key={name}><div className="ledger-row"><span>{name}</span><span className="fig"><Amount>{v.display.replace(/^[-−]/, "")}</Amount></span></div></li>
                ))}
              </ul>
            </div>
          )}
          {c.forecast.chart && (
            <div className="group">
              <h3>{old > 7 ? t.records.after30(day(from!)) : t.records.forecast}</h3>
              {old > 7 && <p className="status-warning" style={{ margin: 0 }}>{t.records.oldStatement(old)}</p>}
              <ForecastChart points={c.forecast.chart} alert={c.forecast.min_balance_alert ? Number(c.forecast.min_balance_alert.value) : null} />
            </div>
          )}
          {regular.length > 0 && <div className="group">
            <h3>{t.records.recurring}</h3>
            <ul className="ledger">
              {(allRegular ? regular : regular.slice(0, 5)).map((it) => (
                <li key={it.name}><button type="button" className="ledger-row" onClick={() => w.prefill(t.records.whatIfLate(it.name))}>
                  <span>{it.name}<span className="sub">{it.cadence} · {t.records.next(day(it.next_due))}</span></span>
                  <span className="fig"><Amount>{it.typical_amount.display}</Amount></span></button></li>
              ))}
            </ul>
            {!allRegular && regular.length > 5 && <button type="button" className="btn-link" style={{ alignSelf: "flex-start" }} onClick={() => setAllRegular(true)}>{t.records.showAll(regular.length)}</button>}
          </div>}
          {(["largest_out", "largest_in"] as const).map((k) => (
            <div className="group" key={k}>
              <h3>{k === "largest_out" ? t.records.largestOut : t.records.largestIn}</h3>
              <ul className="ledger ledger-sums">
                {c[k].transactions.map((x, i) => (
                  <li key={i}><div className="ledger-row"><span>{x.description}<span className="sub">{day(x.date)} · {x.category}</span></span>
                    <span className="fig"><Amount>{x.amount.display}</Amount></span></div></li>
                ))}
              </ul>
            </div>
          ))}
          {upload}
        </>
      )}
    </>
  );
}

export function RecordsScreen({ section }: { section: Section }) {
  const w = useWorkspace();
  const { data, error, retry } = useShopData("records");

  return (
    <section className="section" aria-labelledby="sec-h">
      <h2 id="sec-h" className="sr-only">{SECTION_LABEL[section]}</h2>
      {!data && !error && <SkeletonRows label={t.records.loading} rows={6} />}
      {error && <p className="status-error" role="alert">{t.records.error}{" "}
        <button type="button" className="btn btn-secondary btn-sm" onClick={retry}>{t.today.retry}</button></p>}
      {data && section === "stock" && <><Stock r={data} /><ItemsImport /></>}
      {data && section === "parties" && <><Parties r={data} /><PartiesImport /></>}
      {data && section === "entries" && <><Entries r={data} />{w.canSave && <ExportForCA />}</>}
      {data && section === "cash" && <Cash r={data} />}
    </section>
  );
}
