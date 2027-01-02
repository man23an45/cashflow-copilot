"use client";

// "How much of your money is outside?": the visitor's own three numbers, multiplied in front of them.
// It claims nothing about savings and stores nothing. The days of sales are drawn as chalk tally marks,
// four strokes and a slash, the way a shop counts sacks.
import { useEffect, useRef, useState } from "react";

import { site, type Lang } from "@/lib/strings";

import { Brace } from "./Brace";

const inr = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;
const MOST = 60;            // tally marks drawn; the words always carry the full number

/** One slider over a fixed list of round figures, so ₹500 and ₹50,000 are both easy to land on. */
function Dial({ id, label, steps, at, onAt, show }: { id: string; label: string; steps: number[]; at: number; onAt: (n: number) => void; show: (n: number) => string }) {
  return (
    <div className="dial">
      <label htmlFor={id}>{label}</label>
      <output htmlFor={id}>{show(steps[at])}</output>
      <input id={id} type="range" min={0} max={steps.length - 1} step={1} value={at} aria-valuetext={show(steps[at])}
             style={{ "--at": `${(at / (steps.length - 1)) * 100}%` } as React.CSSProperties} onChange={(e) => onAt(Number(e.target.value))} />
    </div>
  );
}

const PEOPLE = [2, 3, 5, 8, 10, 15, 20, 25, 30, 40, 50, 75, 100, 150, 200];
const EACH = [200, 500, 1000, 1500, 2000, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 30000, 50000];
const DAY = [1000, 2000, 3000, 5000, 7500, 10000, 15000, 20000, 30000, 50000, 75000, 100000];

export function Stuck({ lang = "hi" }: { lang?: Lang }) {
  const t = site(lang);
  const s = t.stuck;
  const [a, setA] = useState(7);
  const [b, setB] = useState(4);
  const [d, setD] = useState(3);
  const total = PEOPLE[a] * EACH[b];
  const days = Math.round(total / DAY[d]);

  // the big figure rolls to its new value; what a screen reader hears is always the real one
  const [shown, setShown] = useState(total);
  const from = useRef(total);
  useEffect(() => {
    const start = from.current;
    if (start === total) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const k = still ? 1 : Math.min(1, (now - t0) / 420);
      const v = start + (total - start) * (1 - (1 - k) ** 3);
      from.current = v; setShown(v);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [total]);

  const marks = Math.min(days, MOST);
  return (
    <section id="stuck" className="band stuck" aria-labelledby="stuck-title">
      <div className="wrap stuck-grid">
        <div>
          <Brace>{t.eyebrows.stuck}</Brace>
          <h2 id="stuck-title" className="h-lg" data-split>{s.title}</h2>
          <div className="dials">
            <Dial id="dial-people" label={s.people} steps={PEOPLE} at={a} onAt={setA} show={(n) => String(n)} />
            <Dial id="dial-each" label={s.each} steps={EACH} at={b} onAt={setB} show={inr} />
            <Dial id="dial-day" label={s.day} steps={DAY} at={d} onAt={setD} show={inr} />
          </div>
        </div>
        <div className="stuck-out">
          <p className="stuck-label">{s.outside}</p>
          <p className="stuck-sum" aria-hidden="true">{inr(shown)}</p>
          <p className="sr-only" role="status">{inr(total)}. {s.days(days)}</p>
          <p className="stuck-days" aria-hidden="true">{s.days(days)}</p>
          <div className="tally" aria-hidden="true">
            {Array.from({ length: Math.ceil(marks / 5) }, (_, g) => (
              <svg key={g} viewBox="0 0 46 40" className="tally-five">
                {Array.from({ length: Math.min(5, marks - g * 5) }, (_, i) => i < 4
                  ? <path key={i} pathLength={1} d={`M${8 + i * 9} ${5 + (i % 2)} L${7 + i * 9 + (g % 2)} ${35 - (i % 3)}`} />
                  : <path key={i} pathLength={1} className="tally-slash" d="M2 30 L42 9" />)}
              </svg>
            ))}
            {days > MOST ? <span className="tally-more chalk-text">+{(days - MOST).toLocaleString("en-IN")}</span> : null}
          </div>
          <a href="#join" className="btn btn-solid btn-lg">{s.cta}</a>
          <p className="muted small">{s.note}</p>
        </div>
      </div>
    </section>
  );
}
