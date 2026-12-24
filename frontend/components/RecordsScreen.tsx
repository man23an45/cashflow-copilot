"use client";

// Records: the evidence behind any answer. Stock, parties and dues, the entries
// log, and statements and cash. Every figure comes from POST /api/records
// (tested backend functions); rows pre-fill Chat with a question.
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ForecastChart } from "@/components/ForecastChart";
import { records as fetchRecords, type Money, type Records } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { ImportSheet } from "@/components/ImportSheet";
import { ExportGuides } from "@/components/ExportGuides";
import { ExportForCA, PartiesImport } from "@/components/BooksTools";
import { useWorkspace } from "@/lib/workspace";

import { SECTIONS, type Section } from "@/lib/sections";
const LABEL: Record<Section, string> = { stock: t.records.stock, parties: t.records.parties, entries: t.records.entries, cash: t.records.cash };

const day = (iso: string) => new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

function useHighlight(key: string) {
  const sp = useSearchParams();
  const want = sp.get(key);
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (want) ref.current?.scrollIntoView({ block: "center" }); }, [want]);
  return { want, ref };
}

function Stock({ r }: { r: Records }) {
  const { prefill } = useWorkspace();
  const { want, ref } = useHighlight("item");
  return (
    <ul className="ledger">
      {r.stock.map((s) => {
        const last = s.last_movement;
        const hit = want === s.item;
        return (
          <li key={s.sku} ref={hit ? ref : undefined}>
            <button type="button" className={`ledger-row${hit ? " highlight" : ""}`} onClick={() => prefill(t.ask.item(s.item))}>
              <span>{s.item}{s.unit_note ? <span className="meta"> ({s.unit_note})</span> : null}
                <span className="sub">
                  {t.records.reorder} {s.reorder_level} {s.unit}
                  {last ? ` · ${day(last.date)}: ${last.quantity} ${last.type}${last.party ? ` · ${last.party}` : ""}` : ""}
                </span>
              </span>
              <span className={`fig${s.below_reorder_level ? " low" : ""}`}>
                {s.quantity} {s.unit}{s.below_reorder_level ? ` · ${t.records.low}` : ""}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Parties({ r }: { r: Records }) {
  const { prefill } = useWorkspace();
  const { want, ref } = useHighlight("party");
  const group = (kind: "customer" | "supplier", title: string, word: string) => (
    <div className="group">
      <h3>{title}</h3>
      <ul className="ledger">
        {r.parties.filter((p) => p.kind === kind).map((p) => {
          const due = Number(p.balance.value) > 0;
          const hit = want === p.party;
          return (
            <li key={p.party} ref={hit ? ref : undefined}>
              <button type="button" className={`ledger-row${hit ? " highlight" : ""}`} onClick={() => prefill(t.ask.party(p.party))}>
                <span>{p.party}
                  <span className={`sub${p.days_overdue > 0 ? " low" : ""}`}>
                    {due ? (p.days_overdue > 0 ? t.today.daysOverdue(p.days_overdue) : word) : t.records.settled}
                  </span>
                </span>
                <span className="fig">{p.balance.display}</span>
              </button>
              {p.open_invoices.length > 0 && (
                <div className="table-frame">
                  <table className="invoice-table">
                    <thead><tr><th>{t.records.invoice}</th><th>{t.records.due}</th><th className="num">{t.records.outstanding}</th></tr></thead>
                    <tbody>
                      {p.open_invoices.map((i) => (
                        <tr key={i.invoice}>
                          <td>{i.invoice}</td>
                          <td className={i.days_overdue > 0 ? "overdue" : ""}>{day(i.due)}{i.days_overdue > 0 ? ` · ${t.today.daysOverdue(i.days_overdue)}` : ""}</td>
                          <td className="num">{i.outstanding.display}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
  return (
    <>
      {r.dues && (
        <ul className="ledger">
          <li><div className="ledger-row"><span>{t.today.toCollect}</span><span className="fig">{r.dues.to_collect.display}</span></div></li>
          <li><div className="ledger-row"><span>{t.today.toPay}</span><span className="fig">{r.dues.to_pay.display}</span></div></li>
        </ul>
      )}
      {group("customer", t.records.customers, t.records.owesYou)}
      {group("supplier", t.records.suppliers, t.records.youOwe)}
    </>
  );
}

function Entries({ r }: { r: Records }) {
  const { want, ref } = useHighlight("entry");
  if (!r.entries.length) return <div className="empty-state"><p>{t.records.noEntries}</p></div>;
  return (
    <ul className="ledger">
      {r.entries.map((e) => {
        const hit = want === e.id;
        return (
          <li key={e.id} ref={hit ? ref : undefined}>
            <div className={`ledger-row${hit ? " highlight" : ""}`}>
              <span><span className={e.reversed_by ? "is-cancelled" : undefined}>{e.summary.split(";")[0]}</span><span className="sub">{e.reversed_by ? `${t.common.cancelledBy(e.reversed_by)} · ` : ""}{e.summary.split(";").slice(1).join(" ·")}</span>
                <span className="sub">{when(e.at)}</span></span>
              <span className="fig">{e.id}</span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

type Tx = { date: string; description: string; amount: Money; category: string };
type Rec = { name: string; category: string; cadence: string; typical_amount: Money; next_due: string };

function Cash({ r }: { r: Records }) {
  const w = useWorkspace();
  const c = r.cash as null | {
    position: { balance: Money; as_of: string };
    summary: { period: { from: string; to: string }; money_in: Money; money_out: Money; net: Money };
    recurring: { items: Rec[] };
    forecast: { chart: { date: string; balance: string }[]; min_balance_alert: Money | null; lowest_balance: Money; lowest_on: string };
    largest_out: { transactions: Tx[] }; largest_in: { transactions: Tx[] };
  };
  const isSample = w.statements.length === 1 && w.statements[0].name.startsWith("sample-statement");
  return (
    <>
      <div className="group">
        <h3>{t.records.statements}</h3>
        <p className="meta" style={{ margin: "0 0 var(--space-2)" }}>{t.records.statementsHelp}</p>
        <div className="field-row">
          <label className="upload" aria-busy={w.uploading}>
            <input type="file" accept=".csv,.xlsx,.pdf,text/csv,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" multiple className="sr-only" disabled={w.uploading}
                   onChange={(e) => { void w.onFiles(e.target.files); e.target.value = ""; }} />
            {w.uploading ? t.composer.importing : t.records.upload}
          </label>
          {!w.statements.length && <button type="button" className="btn-link" disabled={w.uploading} onClick={() => void w.useSample()}>{t.records.useSample}</button>}
        </div>
        <ExportGuides target="statement" />
        {w.notice && <p className="status-error" role="alert">{w.notice}</p>}
        {w.statements.length > 0 && (
          <ul className="ledger" style={{ marginTop: "var(--space-2)" }}>
            {w.statements.map((s) => (
              <li key={s.name}><div className="ledger-row"><span>{s.name}<span className="sub">{s.from && s.to ? `${day(s.from)} – ${day(s.to)}` : ""}</span>
                {s.warnings.map((x, i) => <span key={i} className="sub status-warning">{x}</span>)}</span>
                <span className="fig">{t.records.transactions(s.imported)}</span></div></li>
            ))}
          </ul>
        )}
        {isSample && <p className="meta">{t.records.sampleNote}</p>}
        {w.statements.length > 0 && <button type="button" className="btn-link" onClick={w.removeStatements}>{t.records.remove}</button>}
      </div>

      {!c && <div className="empty-state"><p>{t.records.noStatements}</p></div>}
      {c && (
        <>
          <div className="group">
            <div className="section-head"><h3>{t.records.balance}</h3><span className="meta">{day(c.position.as_of)}</span></div>
            <p className="big-fig" style={{ margin: 0 }}>{c.position.balance.display}</p>
            <ul className="ledger" style={{ marginTop: "var(--space-2)" }}>
              <li><div className="ledger-row"><span>{t.records.moneyIn}<span className="sub">{day(c.summary.period.from)} – {day(c.summary.period.to)}</span></span><span className="fig">{c.summary.money_in.display}</span></div></li>
              <li><div className="ledger-row"><span>{t.records.moneyOut}</span><span className="fig">{c.summary.money_out.display}</span></div></li>
            </ul>
          </div>
          <div className="group">
            <h3>{t.records.forecast}</h3>
            <ForecastChart points={c.forecast.chart} alert={c.forecast.min_balance_alert ? Number(c.forecast.min_balance_alert.value) : null} />
          </div>
          <div className="group">
            <h3>{t.records.recurring}</h3>
            <ul className="ledger">
              {c.recurring.items.map((it) => (
                <li key={it.name}><button type="button" className="ledger-row" onClick={() => w.prefill(t.records.whatIfLate(it.name))}>
                  <span>{it.name}<span className="sub">{it.cadence} · {t.records.next(day(it.next_due))}</span></span>
                  <span className="fig">{it.typical_amount.display}</span></button></li>
              ))}
            </ul>
          </div>
          {(["largest_out", "largest_in"] as const).map((k) => (
            <div className="group" key={k}>
              <h3>{k === "largest_out" ? t.records.largestOut : t.records.largestIn}</h3>
              <ul className="ledger">
                {c[k].transactions.map((x, i) => (
                  <li key={i}><div className="ledger-row"><span>{x.description}<span className="sub">{day(x.date)} · {x.category}</span></span>
                    <span className="fig">{x.amount.display}</span></div></li>
                ))}
              </ul>
            </div>
          ))}
        </>
      )}
    </>
  );
}

export function RecordsScreen({ section }: { section: Section }) {
  const w = useWorkspace();
  const [data, setData] = useState<Records | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!w.ready) return;
    let live = true;
    setError(false);
    fetchRecords({ book: w.book, statements: w.statements, min_balance: w.settings.minBalance })
      .then((r) => { if (live) setData(r); })
      .catch(() => { if (live) setError(true); });
    return () => { live = false; };
  }, [w.ready, w.book, w.statements, w.settings.minBalance]);

  return (
    <div className="screen">
      <main className="page" aria-labelledby="records-h">
        <div className="page-inner">
          <div className="section">
            <h1 id="records-h" className="page-title">{t.records.title}</h1>
            <nav aria-label={t.records.tabs}>
              <ul className="tabs">
                {SECTIONS.map((s) => (
                  <li key={s}><Link className="tab" href={`/records/${s}`} aria-current={s === section ? "page" : undefined}>
                    {LABEL[s]}{s === "stock" && w.lowCount > 0 ? <span className="overdue">&nbsp;· {t.nav.low(w.lowCount)}</span> : null}
                  </Link></li>
                ))}
              </ul>
            </nav>
          </div>
          <section className="section" aria-labelledby="sec-h">
            <h2 id="sec-h" className="sr-only">{LABEL[section]}</h2>
            {!data && !error && <p className="meta" role="status">{t.records.loading}</p>}
            {error && <p className="status-error" role="alert">{t.records.error}</p>}
            {data && section === "stock" && <><Stock r={data} /><ImportSheet kind="items" /></>}
            {data && section === "parties" && <><Parties r={data} /><PartiesImport /></>}
            {data && section === "entries" && <><Entries r={data} />{w.canSave && <ExportForCA />}</>}
            {data && section === "cash" && <Cash r={data} />}
          </section>
        </div>
      </main>
    </div>
  );
}
