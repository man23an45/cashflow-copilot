"use client";
import { t } from "@/lib/strings/en";

// Projected balance line for a get_forecast / run_what_if result.
// Single series: no legend box (the title names it). Hover crosshair + tooltip,
// direct labels on the lowest point and the end, optional dashed alert line,
// and a table view so no value depends on hovering.
import { useEffect, useMemo, useRef, useState } from "react";

type Point = { date: string; balance: string };

const H = 200, PAD_L = 56, PAD_R = 12, PAD_T = 16, PAD_B = 28;

function inr(n: number): string {
  return (Math.round(n) < 0 ? "-₹" : "₹") + Math.abs(Math.round(n)).toLocaleString("en-IN");
}

/** Axis labels: `more` adds decimals when the plain ones would repeat (₹18k, ₹18k, ₹18k). */
function short(n: number, more = 0): string {
  const a = Math.abs(n), sign = n < 0 ? "-" : "";
  if (a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(1 + more)}Cr`;
  if (a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(1 + more)}L`;
  if (a >= 1e3) return `${sign}₹${(a / 1e3).toFixed(more)}k`;
  return `${sign}₹${a.toFixed(0)}`;
}

/** The axis's words, and how many extra decimals they needed: the labels on the line use the same. */
function tickLabels(ticks: number[]): { labels: string[]; more: number } {
  for (const more of [0, 1, 2]) {
    const labels = ticks.map((v) => short(v, more));
    if (new Set(labels).size === labels.length) return { labels, more };
  }
  return { labels: ticks.map(inr), more: 2 };
}

function day(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" }).replace("Sept", "Sep");
}

export function ForecastChart({ points, alert }: { points: Point[]; alert?: number | null }) {
  const [hover, setHover] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  // Draw at the real pixel width so text stays 11px on phones instead of shrinking.
  const [W, setW] = useState(640);
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const geo = useMemo(() => {
    const vals = points.map((p) => Number(p.balance));
    let lo = Math.min(...vals, alert ?? Infinity);
    let hi = Math.max(...vals, alert ?? -Infinity);
    // round steps (1, 2 or 5 of something), so the axis reads ₹4L, ₹6L, ₹8L and not ₹4.7L, ₹5.5L
    const rough = ((hi - lo) || Math.abs(hi) * 0.2 || 1) / 3;
    const ten = 10 ** Math.floor(Math.log10(rough));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * ten).find((s) => s >= rough) ?? 10 * ten;
    lo = Math.floor(lo / step) * step;
    hi = Math.ceil(hi / step) * step;
    if (hi === lo) hi = lo + step;
    const x = (i: number) => PAD_L + (i / Math.max(points.length - 1, 1)) * (W - PAD_L - PAD_R);
    const y = (v: number) => PAD_T + (1 - (v - lo) / (hi - lo)) * (H - PAD_T - PAD_B);
    const path = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const ticks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, k) => lo + k * step);
    let lowIdx = 0;
    vals.forEach((v, i) => { if (v < vals[lowIdx]) lowIdx = i; });
    return { vals, x, y, path, ticks, lowIdx };
  }, [points, alert, W]);

  if (points.length < 2) return null;
  const { vals, x, y, path, ticks, lowIdx } = geo;
  const last = vals.length - 1;

  function onMove(e: React.PointerEvent<SVGRectElement>) {
    const svg = svgRef.current;
    if (!svg) return;
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.round(((px - PAD_L) / (W - PAD_L - PAD_R)) * last);
    setHover(Math.max(0, Math.min(last, i)));
  }

  /** The keyboard walks along the line; the same figures are in the table below. */
  function onKey(e: React.KeyboardEvent) {
    const by = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!by) { if (e.key === "Escape" && hover !== null) { e.preventDefault(); e.stopPropagation(); setHover(null); } return; }
    e.preventDefault();
    setHover((h) => Math.max(0, Math.min(last, (h ?? (by > 0 ? -1 : last + 1)) + by)));
  }
  const lowY = y(vals[lowIdx]), lowUnder = lowY + 24 < H - PAD_B;      // no room under the point: its label goes above
  const lowX = Math.max(PAD_L + 30, Math.min(W - PAD_R - 30, x(lowIdx)));

  const hx = hover !== null ? x(hover) : 0;
  const tipRight = hx > W / 2;                                          // the tip stays on the empty side of the line

  const { labels, more } = tickLabels(ticks);
  const label = (v: number) => short(v, Math.abs(v) < 1e5 ? Math.max(more, 1) : more);      // ₹34.3k, not a second ₹34k beside the axis
  // the balance falls to its last day: the label goes over the line, not on it
  const lowLast = lowIdx === last;
  const overLine = Math.max(PAD_T + 4, Math.min(...vals.map((v, i) => (x(i) > x(last) - 90 ? y(v) : Infinity))) - 10);
  return (
    <figure className="fchart">
      <figcaption>{t.chart.title}</figcaption>
      <div className="fchart-plot" ref={boxRef} tabIndex={0} role="group" aria-label={t.chart.keys} onKeyDown={onKey} onBlur={() => setHover(null)}>
        <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img"
             aria-label={`Projected balance from ${inr(vals[0])} to ${inr(vals[last])}, lowest ${inr(vals[lowIdx])} on ${day(points[lowIdx].date)}`}>
          {ticks.map((t, k) => (
            <g key={k}>
              <line x1={PAD_L} x2={W - PAD_R} y1={y(t)} y2={y(t)} className="grid" />
              <text x={PAD_L - 8} y={y(t) + 4} textAnchor="end" className="axis">{labels[k]}</text>
            </g>
          ))}
          {[0, Math.floor(last / 2), last].map((i) => (
            <text key={i} x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === last ? "end" : "middle"}
                  className="axis">{day(points[i].date)}</text>
          ))}
          {alert != null && (
            <g>
              <line x1={PAD_L} x2={W - PAD_R} y1={y(alert)} y2={y(alert)} className="alert-line" />
              <text x={W - PAD_R} y={y(alert) - 6} textAnchor="end" className="alert-label">
                ⚠ alert {short(alert, more)}
              </text>
            </g>
          )}
          <path d={path} className="line" />
          <circle cx={x(lowIdx)} cy={y(vals[lowIdx])} r={4} className="dot" />
          <text x={lowLast ? x(last) : lowX} y={lowUnder ? lowY + 18 : lowLast ? overLine : lowY - 10} textAnchor={lowLast ? "end" : "middle"} className="label">
            low {label(vals[lowIdx])}
          </text>
          <circle cx={x(last)} cy={y(vals[last])} r={4} className="dot" />
          {lowIdx !== last && <text x={x(last) - 6} y={y(vals[last]) - 10} textAnchor="end" className="label">
            {label(vals[last])}
          </text>}
          {hover !== null && (
            <g pointerEvents="none">
              <line x1={hx} x2={hx} y1={PAD_T} y2={H - PAD_B} className="crosshair" />
              <circle cx={hx} cy={y(vals[hover])} r={5} className="dot ring" />
            </g>
          )}
          <rect x={PAD_L} y={PAD_T} width={W - PAD_L - PAD_R} height={H - PAD_T - PAD_B}
                fill="transparent" onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
        </svg>
        {hover !== null && (
          <div className={`fchart-tip${tipRight ? " is-left" : ""}`} role="status" style={{ left: `${(hx / W) * 100}%` }}>
            <strong>{inr(vals[hover])}</strong>
            <span>{day(points[hover].date)}</span>
          </div>
        )}
      </div>
      <details className="fchart-table">
        <summary>{t.chart.table}</summary>
        <table>
          <thead><tr><th>{t.chart.date}</th><th>{t.chart.balance}</th></tr></thead>
          <tbody>
            {points.filter((_, i) => i % 7 === 6 || i === last).map((p) => (
              <tr key={p.date}><td>{day(p.date)}</td><td>{inr(Number(p.balance))}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
