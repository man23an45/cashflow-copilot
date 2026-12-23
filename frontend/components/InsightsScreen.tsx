"use client";

// Insights: patterns in the shop's own records (Notion #45). Every figure comes from
// /api/insights (tested Python), never from the model. Each line can be asked about
// in Chat, which shows the figures behind the answer.
import { useEffect, useState } from "react";

import { insights, type Insights } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

const s = t.insights;
const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" }).replace(",", "");

export function InsightsScreen() {
  const w = useWorkspace();
  const [data, setData] = useState<Insights | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!w.ready) return;
    let live = true;
    setError(false);
    insights({ book: w.book, statements: w.statements, min_balance: w.settings.minBalance })
      .then((r) => { if (live) setData(r); }).catch(() => { if (live) setError(true); });
    return () => { live = false; };
  }, [w.ready, w.book, w.statements, w.settings.minBalance]);

  const Row = ({ label, sub, fig, ask }: { label: string; sub?: string; fig?: string; ask?: string }) => (
    <li>
      {ask ? (
        <button type="button" className="ledger-row" onClick={() => w.prefill(ask)}>
          <span>{label}{sub ? <span className="sub">{sub}</span> : null}</span>{fig ? <span className="fig">{fig}</span> : null}
        </button>
      ) : (
        <div className="ledger-row"><span>{label}{sub ? <span className="sub">{sub}</span> : null}</span>{fig ? <span className="fig">{fig}</span> : null}</div>
      )}
    </li>
  );

  return (
    <div className="screen">
      <main className="page" aria-labelledby="ins-h">
        <div className="page-inner">
          <div className="section">
            <h1 id="ins-h" className="page-title">{s.title}</h1>
            <p className="secondary">{s.lede}</p>
          </div>
          {!data && !error && <p className="meta" role="status">{s.loading}</p>}
          {error && <p className="status-error" role="alert">{s.error}</p>}
          {data && !data.has_book && <div className="empty-state"><p>{s.noBook}</p></div>}
          {data?.has_book && data.week && (
            <>
              <section className="section" aria-labelledby="ins-week">
                <h2 id="ins-week">{s.week}</h2>
                <ul className="ledger">
                  <Row label={s.sales} sub={`${s.vsLast(data.week.previous_sales.display, data.week.change_pct)}. ${s.split(data.week.paid_now.display, data.week.on_credit.display)}`}
                       fig={data.week.sales.display} ask={s.askSales} />
                  <Row label={s.expenses} fig={data.week.expenses.display} />
                </ul>
              </section>
              <section className="section" aria-labelledby="ins-days">
                <h2 id="ins-days">{s.days}</h2>
                <div className="table-wrap" tabIndex={0} role="group" aria-labelledby="ins-days">
                  <table className="import-table">
                    <thead><tr><th scope="col">Day</th><th scope="col" className="num">{s.sold}</th><th scope="col" className="num">{s.spent}</th></tr></thead>
                    <tbody>{data.days.map((d) => (
                      <tr key={d.date}><td>{day(d.date)}</td><td className="num">{d.sales.display}</td><td className="num">{d.expenses.display}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </section>
              <section className="section" aria-labelledby="ins-soon">
                <h2 id="ins-soon">{s.soon}</h2>
                {data.runs_out_soon.length ? (
                  <ul className="ledger">{data.runs_out_soon.map((r) => (
                    <Row key={r.item} label={r.item} sub={s.bestRow(r.sold_30d, r.unit, `${r.in_stock} ${r.unit}`)}
                         fig={s.daysLeft(r.days_left)} ask={s.askItem(r.item)} />
                  ))}</ul>
                ) : <p className="secondary">{s.soonNone}</p>}
              </section>
              <section className="section" aria-labelledby="ins-best">
                <h2 id="ins-best">{s.best}</h2>
                {data.top_items.length ? (
                  <ul className="ledger">{data.top_items.map((r) => (
                    <Row key={r.item} label={r.item} sub={s.bestRow(r.sold_30d, r.unit, `${r.in_stock} ${r.unit}`)}
                         fig={s.daysLeft(r.days_left)} ask={s.askItem(r.item)} />
                  ))}</ul>
                ) : <p className="secondary">{s.noSales}</p>}
              </section>
              <section className="section" aria-labelledby="ins-late">
                <h2 id="ins-late">{s.late}</h2>
                {data.slow_payers.length ? (
                  <ul className="ledger">{data.slow_payers.map((p) => (
                    <Row key={p.party} label={p.party} sub={s.lateRow(p.oldest_days, p.invoices)} fig={p.amount.display} ask={s.remind(p.party)} />
                  ))}</ul>
                ) : <p className="secondary">{s.lateNone}</p>}
              </section>
              <section className="section" aria-labelledby="ins-month">
                <h2 id="ins-month">{s.month}</h2>
                {data.expenses_month.length ? (
                  <ul className="ledger">{data.expenses_month.map((e) => <Row key={e.category} label={e.category} fig={e.amount.display} />)}</ul>
                ) : <p className="secondary">{s.monthNone}</p>}
              </section>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
