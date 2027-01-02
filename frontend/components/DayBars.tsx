"use client";

// Sales and expenses for each of the last seven days. Two bars a day on one scale; the day's sales are
// written above, and the exact figures of every day are in the table under it.
import { Amount } from "@/components/Amount";
import type { Insights } from "@/lib/api";
import { t } from "@/lib/strings/en";

const s = t.insights;
const date = (iso: string) => new Date(`${iso}T00:00:00`);
const weekday = (iso: string) => date(iso).toLocaleDateString("en-IN", { weekday: "short" });
const day = (iso: string) => date(iso).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" }).replace(",", "").replace("Sept", "Sep");

/** 11,200 → 11.2k, 1,25,000 → 1.3L: short enough to sit over a bar on a phone. */
function short(n: number): string {
  const cut = (x: number) => String(Number(x.toFixed(x < 100 ? 1 : 0)));
  return n >= 1e7 ? `${cut(n / 1e7)}Cr` : n >= 1e5 ? `${cut(n / 1e5)}L` : n >= 1e3 ? `${cut(n / 1e3)}k` : cut(n);
}

export function DayBars({ days }: { days: Insights["days"] }) {
  const rows = days.map((d) => ({ ...d, s: Number(d.sales.value), e: Number(d.expenses.value) }));
  const top = Math.max(1, ...rows.flatMap((r) => [r.s, r.e]));
  const best = rows.reduce((a, b) => (b.s > a.s ? b : a));
  const tall = (n: number) => (n > 0 ? `${Math.max(2.5, (n / top) * 100)}%` : "0");
  return (
    <figure className="bars">
      <figcaption className="meta"><i className="bar-sales" aria-hidden="true" />{s.sold}<i className="bar-spent" aria-hidden="true" />{s.spent}</figcaption>
      <div className="bars-plot" role="img" aria-label={s.barsLabel(day(best.date), best.sales.display)}>
        {rows.map((r) => (
          <div key={r.date} className="bars-day" title={`${day(r.date)}: ${s.sold} ${r.sales.display}, ${s.spent} ${r.expenses.display}`}>
            <div className="bars-pair">
              <span className="bar-sales" style={{ height: tall(r.s) }}><em>{r.s > 0 ? short(r.s) : "–"}</em></span>
              {r.e > 0 && <span className="bar-spent" style={{ height: tall(r.e) }} />}
            </div>
            <span className="meta">{weekday(r.date)}</span>
          </div>
        ))}
      </div>
      <details className="fchart-table">
        <summary>{s.asTable}</summary>
        <table className="day-table">
          <thead><tr><th scope="col">{s.day}</th><th scope="col" className="num">{s.sold}</th><th scope="col" className="num">{s.spent}</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.date}><td>{day(r.date)}</td><td className="num"><Amount>{r.sales.display}</Amount></td><td className="num"><Amount>{r.expenses.display}</Amount></td></tr>
          ))}</tbody>
        </table>
      </details>
    </figure>
  );
}
