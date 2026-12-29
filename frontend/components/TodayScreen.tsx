"use client";

// Today: what needs attention, what happened in the book, and what to ask or
// record. Every figure comes from POST /api/overview (tested backend code);
// this screen only lays them out. Tapping an item pre-fills Chat; nothing here
// can save an entry.
import Link from "next/link";
import { useEffect, useState } from "react";

import { BooksSetup } from "@/components/BooksSetup";
import { Composer } from "@/components/Composer";
import { MorningBrief } from "@/components/MorningBrief";
import type { Overview } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

const day = (iso: string) => new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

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
                <span className="fig">{d.to_collect.display}</span>
              </button>
            </li>
            <li>
              <div className="ledger-row">
                <span>{t.today.toPay}
                  <span className={`sub${d.to_pay_overdue_count ? " low" : ""}`}>
                    {d.to_pay_overdue_count ? t.today.overdue(d.to_pay_overdue.display, d.to_pay_overdue_count, "bill") : t.today.noneOverdue}
                  </span>
                </span>
                <span className="fig">{d.to_pay.display}</span>
              </div>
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

function Cash({ c }: { c: Overview["cash"] }) {
  if (!c) {
    return (
      <section className="section" aria-labelledby="cash-h">
        <h2 id="cash-h">{t.today.cash}</h2>
        <ul className="ledger"><li><Link className="ledger-row" href="/records/cash">{t.today.addStatement} <span aria-hidden="true">→</span></Link></li></ul>
      </section>
    );
  }
  const s = spark(c.chart);
  return (
    <section className="section" aria-labelledby="cash-h">
      <h2 id="cash-h">{t.today.cash}</h2>
      <div className="section-head">
        <span className="secondary">{t.today.balanceOn(day(c.balance_on))}</span>
        <span className="big-fig">{c.balance.display}</span>
      </div>
      <svg className="spark" viewBox={`-6 0 ${s.w + 12} ${s.h}`} preserveAspectRatio="none" role="img"
           aria-label={`${t.today.next30} ${t.today.lowest} ${c.lowest_balance.display} ${t.today.around} ${day(c.lowest_on)}, ${c.end_balance.display}`}>
        <path d={s.d} />
        <circle cx={s.low[0]} cy={s.low[1]} r="4" />
      </svg>
      <p style={{ margin: 0 }}>
        {t.today.next30} {t.today.lowest} <strong className="num">{c.lowest_balance.display}</strong> {t.today.around} {day(c.lowest_on)},{" "}
        {t.today.then} <span className="num">{c.end_balance.display}</span>.
      </p>
      {c.goes_negative && <p className="status-error" style={{ margin: 0 }}>{t.today.goesNegative}</p>}
      {c.min_balance_alert && c.first_breach_on && (
        <p className="status-warning" style={{ margin: 0 }}>{t.today.belowAlert(c.min_balance_alert.display, day(c.first_breach_on))}</p>
      )}
      <p className="meta" style={{ margin: 0 }}>
        {t.today.estimate} · <Link href="/records/cash">{t.records.cash}</Link>
        {!c.min_balance_alert && <> · <Link href="/settings#alert">{t.today.setAlert}</Link></>}
      </p>
    </section>
  );
}

function SoFar({ d }: { d: NonNullable<Overview["today"]> }) {
  const { prefill } = useWorkspace();
  const empty = d.counts.counter_sales + d.counts.credit_invoices + d.counts.expenses === 0;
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
              <span className="fig">{d.sales_total.display}</span>
            </button>
          </li>
          <li>
            <button type="button" className="ledger-row" onClick={() => prefill(t.ask.expensesToday)}>
              <span>{t.today.expenses}</span>
              <span className="fig">{d.expenses_total.display}</span>
            </button>
          </li>
        </ul>
      )}
    </section>
  );
}

const BOOKS_ASKED = "cashflow-copilot:books-asked";

function Setup({ counts }: { counts: NonNullable<Overview["counts"]> }) {
  const { prefill, book } = useWorkspace();
  // asked once: after the owner answers (or the shop already has entries), show the first steps
  const [booksChosen, setBooksChosen] = useState(true);
  useEffect(() => {
    let asked = false;
    try { asked = localStorage.getItem(BOOKS_ASKED) === "1"; } catch { /* storage unavailable */ }
    setBooksChosen(asked || counts.entries > 0 || Boolean(book?.setup && book.setup.software !== "none"));
  }, [book?.setup, counts.entries]);
  const answered = () => {
    try { localStorage.setItem(BOOKS_ASKED, "1"); } catch { /* storage unavailable */ }
    setBooksChosen(true);
  };
  const steps = [
    { key: "items", label: t.setup.items, example: t.setup.itemsExample, done: counts.items, word: t.setup.itemsWord },
    { key: "parties", label: t.setup.parties, example: t.setup.partiesExample, done: counts.parties, word: t.setup.partiesWord },
    { key: "dues", label: t.setup.dues, example: t.setup.duesExample, done: 0, word: "" },
  ];
  return (
    <section className="section" aria-labelledby="setup-h">
      <h2 id="setup-h">{t.setup.title}</h2>
      {!booksChosen && <BooksSetup compact onSaved={answered} />}
      {booksChosen && <p className="secondary">{t.setup.lede}</p>}
      <ol className="setup-steps">
        {steps.map((st) => (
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

/** Signed in but no shop yet (or the book couldn't load): one short step, nothing else. */
function AccountGate() {
  const w = useWorkspace();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const a = w.account;
  if (a.status === "loading") return <p className="meta" role="status">{t.today.loading}</p>;
  if (a.status !== "signed") return null;
  if (a.error) {
    return (
      <div className="empty-state" role="alert">
        <p>{t.account.loadError}</p>
        <p className="secondary">{/401|expired|sign in/i.test(a.error) ? t.account.expired : a.error}</p>
        <div className="field-row">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => window.location.reload()}>{t.account.retry}</button>
          <button type="button" className="btn-link" onClick={() => void w.signOut()}>{t.account.signOut}</button>
        </div>
      </div>
    );
  }
  return (
    <form className="empty-state field" style={{ maxWidth: "none" }} onSubmit={async (e) => {
      e.preventDefault();
      if (!name.trim()) return;
      setBusy(true); setError("");
      try { await w.createShop(name); } catch (err) { setError((err as Error).message); setBusy(false); }
    }}>
      <h2 style={{ margin: 0, fontSize: "var(--text-heading-sm)" }}>{t.account.noShopTitle}</h2>
      <p className="secondary">{t.account.noShopHelp}</p>
      <label htmlFor="shop-name">{t.account.shopName}</label>
      <div className="field-row">
        <input id="shop-name" type="text" value={name} maxLength={120} autoComplete="organization"
               onChange={(e) => setName(e.target.value)} />
        <button type="submit" className="btn btn-primary" disabled={busy || !name.trim()}>{busy ? t.account.creating : t.account.create}</button>
      </div>
      {error && <p className="status-error" role="alert">{error}</p>}
    </form>
  );
}

export function TodayScreen() {
  const w = useWorkspace();
  const gate = w.account.status === "loading" || (w.account.status === "signed" && (!w.account.shopId || !!w.account.error));
  if (gate) {
    return (
      <div className="screen">
        <main className="page" aria-label={t.today.title}>
          <div className="page-inner"><AccountGate /></div>
        </main>
      </div>
    );
  }
  return <TodayContent />;
}

function TodayContent() {
  const w = useWorkspace();
  const o = w.overview;
  const business = o?.business ?? w.book?.business ?? "";
  const today = new Date().toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

  function onType(v: string) {
    w.setInput(v);
    if (v.trim()) w.prefill(v);   // starting to type moves into Chat; the draft comes along
  }

  return (
    <div className="screen">
      <main className="page" aria-labelledby="today-h">
        <div className="page-inner">
          <section className="section" aria-labelledby="today-h">
            <div>
              <p className="meta" style={{ margin: 0 }}>{today}</p>
              <h1 id="today-h" className="page-title">{business ? t.today.namaste(business) : t.today.title}</h1>
            </div>
            <div className="today-composer">
              <Composer id="today-question" value={w.input} onChange={onType} onSubmit={() => void w.ask(w.input)}
                        busy={w.busy} rows={2} onFiles={(f) => void w.onFiles(f)} uploading={w.uploading} />
            </div>
            {w.notice && <p className="status-error" role="alert" style={{ margin: 0 }}>{w.notice}</p>}
            {!(o?.counts && (o.counts.items === 0 || o.counts.parties === 0)) && <div className="prompt-groups">
              <div className="prompt-group">
                <h3 id="t-check">{t.today.check}</h3>
                <ul className="suggestions" aria-labelledby="t-check">
                  {t.suggestions.check.slice(0, 2).map((q) => (
                    <li key={q}><button type="button" className="chip" disabled={!w.ready || w.busy} onClick={() => void w.ask(q, "suggestion")}>{q}</button></li>
                  ))}
                </ul>
              </div>
              <div className="prompt-group">
                <h3 id="t-record">{t.today.record}</h3>
                <ul className="suggestions" aria-labelledby="t-record">
                  {t.suggestions.record.map((q) => (
                    <li key={q}><button type="button" className="chip" disabled={!w.ready || w.busy} onClick={() => void w.ask(q, "suggestion")}>{q}</button></li>
                  ))}
                </ul>
              </div>
            </div>}
          </section>

          {!o && !w.overviewError && <p className="meta" role="status">{t.today.loading}</p>}
          {w.overviewError && !o && (
            <p className="status-error" role="alert">
              {t.today.error} <button type="button" className="btn btn-secondary btn-sm" onClick={w.refreshOverview}>{t.today.retry}</button>
            </p>
          )}
          <CarryStatements />
          {o && (o.has_book || o.has_statements) && <MorningBrief />}
          {o?.counts && (o.counts.items === 0 || o.counts.parties === 0) && <Setup counts={o.counts} />}
          {o?.attention && <Attention o={o.attention} />}
          {o?.today && <SoFar d={o.today} />}
          {o && <Cash c={o.cash} />}
          {o?.has_book && <Recent entries={o.recent_entries} />}
          {business.includes("(sample)") && <p className="meta" style={{ margin: 0 }}>{t.today.sample}</p>}
        </div>
      </main>
    </div>
  );
}
