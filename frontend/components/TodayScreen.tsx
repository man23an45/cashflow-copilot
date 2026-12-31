"use client";

// Today: what needs attention, what happened in the book, and what to ask or
// record. Every figure comes from POST /api/overview (tested backend code);
// this screen only lays them out. Tapping an item pre-fills Chat; nothing here
// can save an entry.
import Link from "next/link";
import { useEffect, useState } from "react";

import { Gate } from "@/components/AccountGate";
import { Amount } from "@/components/Amount";
import { BooksSetup, booksAlreadyChosen, markBooksAsked } from "@/components/BooksSetup";
import { Composer } from "@/components/Composer";
import { MorningBrief } from "@/components/MorningBrief";
import { SkeletonRows } from "@/components/SkeletonRows";
import { Suggestions } from "@/components/Suggestions";
import type { Overview } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { chatText } from "@/lib/strings/hi";
import { CHECK_JOBS, lines, recordLines, RECORD_JOBS } from "@/lib/suggest";
import { isMirror } from "@/lib/books";
import { daysSince } from "@/lib/dates";
import { useWorkspace } from "@/lib/workspace";

const day = (iso: string) => new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short" }).replace("Sept", "Sep");
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).replace("Sept", "Sep");

/** Sparkline path: scales the backend's daily balances into the box (display only). */
function spark(points: { balance: string }[], w = 320, h = 56) {
  const v = points.map((p) => Number(p.balance));
  const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1;
  const xy = v.map((x, i) => [(i * w) / Math.max(v.length - 1, 1), 4 + ((hi - x) / span) * (h - 8)]);
  const low = v.indexOf(lo);
  return { d: "M" + xy.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" L"), low: xy[low], w, h };
}

function Attention({ o }: { o: NonNullable<Overview["attention"]> }) {
  const { prefill, ask, busy } = useWorkspace();
  const d = o.dues;
  const owed = Number(d.to_collect.value) > 0 || Number(d.to_pay.value) > 0;
  const nothing = o.low_stock_count === 0 && !owed && o.follow_up_count === 0;
  const lastIn = o.low_stock.find((r) => r.days_since_stock_in !== null);

  return (
    <section className="section" aria-labelledby="att-h">
      <h2 id="att-h">{t.today.attention}</h2>
      {nothing && <p className="secondary" style={{ margin: 0 }}>{t.today.nothing}</p>}

      {o.low_stock_count > 0 && (
        <div className="group">
          <div className="section-head">
            <h3>{t.today.stock} <span className="overdue">· {t.nav.low(o.low_stock_count)}</span></h3>
            <span className="meta">{t.today.belowReorder}</span>
          </div>
          <ul className="ledger">
            {o.low_stock.map((r) => (
              <li key={r.item}>
                <button type="button" className="ledger-row" onClick={() => prefill(t.ask.item(r.item))}>
                  <span>{r.item}<span className="sub">{t.today.reorderAt(r.reorder_level, r.unit, r.usual_supplier)}</span></span>
                  <span className="fig low">{r.quantity} {r.unit} · {t.records.low}</span>
                </button>
              </li>
            ))}
          </ul>
          <p className="meta" style={{ margin: "var(--space-1) 0 0" }}>
            {lastIn && lastIn.days_since_stock_in !== null ? `${t.today.lastIn(lastIn.usual_supplier, lastIn.days_since_stock_in)} ` : ""}
            {t.today.tapToAsk}
          </p>
        </div>
      )}

      {owed && (
        <div className="group">
          <h3>{t.today.dues}</h3>
          <ul className="ledger">
            <li>
              <button type="button" className="ledger-row" onClick={() => prefill(t.ask.unpaid)}>
                <span>{t.today.toCollect}
                  <span className={`sub${d.to_collect_overdue_count ? " low" : ""}`}>
                    {d.to_collect_overdue_count ? t.today.overdue(d.to_collect_overdue.display, d.to_collect_overdue_count, "invoice") : t.today.noneOverdue}
                  </span>
                </span>
                <span className="fig"><Amount>{d.to_collect.display}</Amount></span>
              </button>
            </li>
            <li>
              <Link className="ledger-row" href="/records/parties">
                <span>{t.today.toPay}
                  <span className={`sub${d.to_pay_overdue_count ? " low" : ""}`}>
                    {d.to_pay_overdue_count ? t.today.overdue(d.to_pay_overdue.display, d.to_pay_overdue_count, "bill") : t.today.noneOverdue}
                  </span>
                </span>
                <span className="fig"><Amount>{d.to_pay.display}</Amount></span>
              </Link>
            </li>
          </ul>
          <Link href="/records/parties" className="btn-link" style={{ alignSelf: "flex-start" }}>{t.today.seeUnpaid}</Link>
        </div>
      )}

      {o.follow_up_count > 0 && (
        <div className="group">
          <h3>{t.today.followUp}</h3>
          <ul className="ledger">
            {o.follow_ups.map((f) => (
              <li key={f.party}>
                <div className="ledger-row">
                  <span>{f.party}
                    <span className="sub"><span className="num">{f.outstanding.display}</span> · <span className={f.days_overdue > 0 ? "overdue" : ""}>{t.today.daysOverdue(f.days_overdue)}</span></span>
                  </span>
                  <span className="actions">
                    <button type="button" className="btn btn-secondary btn-sm" disabled={busy} onClick={() => void ask(t.ask.reminder(f.party))}>
                      {t.today.draftReminder}
                    </button>
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Cash({ c, noBalance }: { c: Overview["cash"]; noBalance: boolean }) {
  if (!c) {
    return (
      <section className="section" aria-labelledby="cash-h">
        <h2 id="cash-h">{t.today.cash}</h2>
        <ul className="ledger"><li><Link className="ledger-row" href="/records/cash">{noBalance ? t.today.noBalance : t.today.addStatement}</Link></li></ul>
      </section>
    );
  }
  const s = spark(c.chart);
  const old = daysSince(c.balance_on);
  const span = old > 7 ? `${t.records.after30(day(c.balance_on))}:` : t.today.next30;
  return (
    <section className="section" aria-labelledby="cash-h">
      <h2 id="cash-h">{t.today.cash}</h2>
      <div className="section-head">
        <span className="secondary">{t.today.balanceOn(day(c.balance_on))}</span>
        <span className="big-fig"><Amount>{c.balance.display}</Amount></span>
      </div>
      <div className="spark-box"><svg className="spark" viewBox={`0 0 ${s.w} ${s.h}`} preserveAspectRatio="none" role="img"
           aria-label={`${span} ${t.today.lowest} ${c.lowest_balance.display} ${t.today.around} ${day(c.lowest_on)}, ${c.end_balance.display}`}>
        <path d={s.d} />
      </svg>
      <span className="spark-low" aria-hidden="true" style={{ left: `${(s.low[0] / s.w) * 100}%`, top: `${(s.low[1] / s.h) * 100}%` }} /></div>
      <p style={{ margin: 0 }}>
        {span} {t.today.lowest} <strong className="num">{c.lowest_balance.display}</strong> {t.today.around} {day(c.lowest_on)},{" "}
        {t.today.then} <span className="num">{c.end_balance.display}</span>.
      </p>
      {c.goes_negative && <p className="status-error" style={{ margin: 0 }}>{t.today.goesNegative}</p>}
      {c.min_balance_alert && c.first_breach_on && (
        <p className="status-warning" style={{ margin: 0 }}>{t.today.belowAlert(c.min_balance_alert.display, day(c.first_breach_on))}</p>
      )}
      <p className="meta" style={{ margin: 0 }}>
        {t.today.estimate} · <Link href="/records/cash">{t.records.cash}</Link>{!c.min_balance_alert && <> ·{" "}<Link href="/settings#alert">{t.today.setAlert}</Link></>}
      </p>
    </section>
  );
}

function SoFar({ d }: { d: NonNullable<Overview["today"]> }) {
  const { prefill } = useWorkspace();
  const empty = d.counts.counter_sales + d.counts.credit_invoices + d.counts.expenses + (d.counts.returns ?? 0) + (d.counts.taken_home ?? 0) === 0;
  return (
    <section className="section" aria-labelledby="sofar-h">
      <h2 id="sofar-h">{t.today.soFar}</h2>
      {empty ? (
        <div className="empty-state">
          <p>{t.today.nothingToday}</p>
          <p className="secondary">{t.today.nothingTodayHelp}</p>
          <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap" }}>
            <button type="button" className="btn-link" onClick={() => prefill(t.ask.recordSales)}>{t.today.recordSale}</button>
            <button type="button" className="btn-link" onClick={() => prefill(t.ask.recordExpense)}>{t.today.recordExpense}</button>
          </div>
        </div>
      ) : (
        <ul className="ledger">
          <li>
            <button type="button" className="ledger-row" onClick={() => prefill(t.ask.salesToday)}>
              <span>{t.today.sales}<span className="sub">{t.today.paidNow(d.sales_paid_now.display)} · {t.today.onCredit(d.sales_on_credit.display)}</span></span>
              <span className="fig"><Amount>{d.sales_total.display}</Amount></span>
            </button>
          </li>
          <li>
            <button type="button" className="ledger-row" onClick={() => prefill(t.ask.expensesToday)}>
              <span>{t.today.expenses}</span>
              <span className="fig"><Amount>{d.expenses_total.display}</Amount></span>
            </button>
          </li>
          {!!d.counts.returns && d.returned_total && d.sales_after_returns && (
            <li>
              <button type="button" className="ledger-row" onClick={() => prefill(t.ask.salesToday)}>
                <span>{t.today.returned}<span className="sub">{t.today.afterReturns(d.sales_after_returns.display)}</span></span>
                <span className="fig"><Amount>{d.returned_total.display}</Amount></span>
              </button>
            </li>
          )}
          {!!d.counts.taken_home && d.taken_home && (
            <li>
              <button type="button" className="ledger-row" onClick={() => prefill(t.ask.expensesToday)}>
                <span>{t.today.takenHome}<span className="sub">{t.today.notExpense}</span></span>
                <span className="fig"><Amount>{d.taken_home.display}</Amount></span>
              </button>
            </li>
          )}
        </ul>
      )}
    </section>
  );
}


function Setup({ counts }: { counts: NonNullable<Overview["counts"]> }) {
  const { prefill, book } = useWorkspace();
  const mirror = isMirror(book);
  // asked once: after the owner answers (or the shop already has entries), show the first steps
  const [booksChosen, setBooksChosen] = useState(true);
  useEffect(() => {
    setBooksChosen(booksAlreadyChosen(counts.entries, book?.setup?.software));
  }, [book?.setup, counts.entries]);
  const answered = () => {
    markBooksAsked();
    setBooksChosen(true);
  };
  const steps = [
    { key: "items", label: t.setup.items, example: t.setup.itemsExample, done: counts.items, word: t.setup.itemsWord },
    { key: "parties", label: t.setup.parties, example: t.setup.partiesExample, done: counts.parties, word: t.setup.partiesWord },
    { key: "dues", label: t.setup.dues, example: t.setup.duesExample, done: 0, word: "" },
  ];
  return (
    <section className="section" aria-labelledby="setup-h">
      <h2 id="setup-h">{mirror ? t.setup.mirrorTitle : t.setup.title}</h2>
      {!booksChosen && <BooksSetup compact onSaved={answered} />}
      {booksChosen && <p className="secondary">{mirror ? t.setup.mirrorLede : t.setup.lede}</p>}
      <ol className="setup-steps">
        {mirror && [{ href: "/records/parties", label: t.setup.mirrorParties, done: counts.parties, word: t.setup.partiesWord },
                    { href: "/records/stock", label: t.setup.mirrorItems, done: counts.items, word: t.setup.itemsWord }].map((st) => (
          <li key={st.href} className={st.done ? "is-done" : undefined}>
            <span className="setup-label">{st.label}{st.done ? <span className="sub">{t.setup.done(st.done, st.word)}</span> : null}</span>
            <Link className="btn btn-secondary btn-sm" href={st.href} aria-label={`${t.setup.upload}: ${st.label}`}>{t.setup.upload}</Link>
          </li>
        ))}
        {!mirror && steps.map((st) => (
          <li key={st.key} className={st.done ? "is-done" : undefined}>
            <span className="setup-label">{st.label}{st.done ? <span className="sub">{t.setup.done(st.done, st.word)}</span> : null}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => prefill(st.example)}
                    aria-label={`${t.setup.tryIt}: ${st.example}`}>{t.setup.tryIt}</button>
          </li>
        ))}
        <li>
          <span className="setup-label">{t.setup.statement}</span>
          <Link className="btn btn-secondary btn-sm" href="/records/cash" aria-label={t.setup.statementAction}>{t.setup.add}</Link>
        </li>
      </ol>
    </section>
  );
}

function CarryStatements() {
  const w = useWorkspace();
  const a = w.account;
  if (!w.deviceStatements.length || a.status !== "signed") return null;
  const shop = a.shops.find((s) => s.id === a.shopId)?.name ?? "";
  return (
    <section className="section notice-card" aria-labelledby="carry-h">
      <h2 id="carry-h">{t.setup.carryTitle}</h2>
      <p>{t.setup.carry(w.deviceStatements.length, shop)}</p>
      <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap" }}>
        <button type="button" className="btn btn-primary btn-sm" onClick={() => void w.keepDeviceStatements()}>{t.setup.keep}</button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={w.dismissDeviceStatements}>{t.setup.notNow}</button>
      </div>
    </section>
  );
}

function Recent({ entries }: { entries: Overview["recent_entries"] }) {
  const { prefill } = useWorkspace();
  return (
    <section className="section" aria-labelledby="recent-h">
      <h2 id="recent-h">{t.today.recent}</h2>
      {entries.length === 0 ? (
        <div className="empty-state">
          <p>{t.today.noEntries}</p>
          <p className="secondary">{t.today.noEntriesHelp}</p>
          <button type="button" className="btn-link" onClick={() => prefill(t.ask.firstSale)}>{t.today.recordFirst}</button>
        </div>
      ) : (
        <>
          <ul className="ledger">
            {entries.map((e) => (
              <li key={e.id}>
                <Link className="ledger-row" href={`/records/entries?entry=${e.id}`}>
                  <span><span className={e.reversed_by ? "is-cancelled" : undefined}>{e.summary.split(";")[0]}</span><span className="sub">{e.reversed_by ? `${t.common.cancelledBy(e.reversed_by)} · ` : ""}{when(e.at)}</span></span>
                  <span className="fig">{e.id}</span>
                </Link>
              </li>
            ))}
          </ul>
          <Link href="/records/entries" className="btn-link" style={{ alignSelf: "flex-start" }}>{t.today.seeAll}</Link>
        </>
      )}
    </section>
  );
}

export function TodayScreen() {
  return <Gate label={t.today.title}><TodayContent /></Gate>;
}

function TodayContent() {
  const w = useWorkspace();
  const o = w.overview;
  const business = o?.business ?? w.book?.business ?? "";
  const today = new Date().toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" }).replace("Sept", "Sep");

  const words = chatText(w.settings.replyLang).composer;
  const mirror = isMirror(w.book);     // the shop's other app is the main book: nothing is recorded here

  return (
    <div className="screen">
      <main className="page" aria-labelledby="today-h">
        <div className="page-inner">
          <section className="section" aria-labelledby="today-h">
            <div>
              <p className="brace-label"><i aria-hidden="true">{"{"}</i>{today}<i aria-hidden="true">{"}"}</i></p>
              <h1 id="today-h" className="page-title">{business ? t.today.namaste(business) : t.today.title}</h1>
            </div>
            <div className="today-composer">
              <Composer id="today-question" value={w.input} onChange={w.setInput} onSubmit={() => void w.ask(w.input)}
                        busy={w.busy} rows={2} placeholder={words.placeholder} hint={words.hint} onFiles={(f) => void w.onFiles(f)} uploading={w.uploading} />
            </div>
            {w.notice && <p className="status-error" role="alert" style={{ margin: 0 }}>{w.notice}</p>}
          </section>

          {!o && !w.overviewError && <SkeletonRows label={t.today.loading} />}
          {w.overviewError && !o && (
            <p className="status-error" role="alert">
              {t.today.error} <button type="button" className="btn btn-secondary btn-sm" onClick={w.refreshOverview}>{t.today.retry}</button>
            </p>
          )}
          <CarryStatements />
          {o && (o.has_book || o.has_statements) && <MorningBrief />}
          {o?.counts && (o.counts.items === 0 || o.counts.parties === 0) && <Setup counts={o.counts} />}
          {o?.attention && <Attention o={o.attention} />}
          {o?.today && !mirror && <SoFar d={o.today} />}
          {o && <Cash c={o.cash} noBalance={o.has_statements} />}
          {o?.has_book && !(mirror && o.recent_entries.length === 0) && <Recent entries={o.recent_entries} />}
          {business.includes("(sample)") && <p className="meta" style={{ margin: 0 }}>{t.today.sample}</p>}
          {o && !(o.counts && (o.counts.items === 0 || o.counts.parties === 0)) && (
            <section className="section" aria-labelledby="ideas-h">
              <h2 id="ideas-h">{t.today.ideas}</h2>
              <Suggestions labelledby="ideas-h" disabled={!w.ready || w.busy} onAsk={(q) => void w.ask(q, "suggestion")}
                           items={[...lines(t.suggestions.check, CHECK_JOBS, w.book).slice(0, 2), ...(mirror ? lines(t.suggestions.check, CHECK_JOBS, w.book).slice(2) : recordLines(t.suggestions.record, RECORD_JOBS, t.suggestions.own, w.book, w.overview))]} />
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
