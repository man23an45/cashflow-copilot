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

function tickLabels(ticks: number[]): string[] {
  for (const more of [0, 1, 2]) {
    const out = ticks.map((v) => short(v, more));
    if (new Set(out).size === out.length) return out;
  }
  return ticks.map(inr);
}

function day(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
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
    const pad = (hi - lo) * 0.12 || hi * 0.1 || 1;
    lo -= pad;
    hi += pad;
    const x = (i: number) => PAD_L + (i / Math.max(points.length - 1, 1)) * (W - PAD_L - PAD_R);
    const y = (v: number) => PAD_T + (1 - (v - lo) / (hi - lo)) * (H - PAD_T - PAD_B);
    const path = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const ticks = [0, 1, 2, 3].map((k) => lo + ((hi - lo) * k) / 3);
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

  const hx = hover !== null ? x(hover) : 0;
  const tipLeft = hover !== null ? `${(hx / W) * 100}%` : "0";

  const labels = tickLabels(ticks);
  return (
    <figure className="fchart">
      <figcaption>{t.chart.title}</figcaption>
      <div className="fchart-plot" ref={boxRef}>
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
                ⚠ alert {short(alert)}
              </text>
            </g>
          )}
          <path d={path} className="line" />
          <circle cx={x(lowIdx)} cy={y(vals[lowIdx])} r={4} className="dot" />
          <text x={x(lowIdx)} y={y(vals[lowIdx]) + 18} textAnchor="middle" className="label">
            low {short(vals[lowIdx])}
          </text>
          <circle cx={x(last)} cy={y(vals[last])} r={4} className="dot" />
          <text x={x(last) - 6} y={y(vals[last]) - 10} textAnchor="end" className="label">
            {short(vals[last])}
          </text>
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
          <div className="fchart-tip" style={{ left: tipLeft }}>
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
