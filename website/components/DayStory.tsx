"use client";

// "A day at the counter": a real sequence (time of day), so the times are the
// structure. On wide screens the answer stays pinned beside the moments and
// changes as you scroll; on phones each answer sits under its moment.
import { useEffect, useRef, useState } from "react";

import { en } from "@/lib/strings/en";

import { Rich, slipRows } from "./Rich";

const d = en.day;
type Moment = (typeof d.moments)[number];

function Card({ m }: { m: Moment }) {
  return (
    <div className="story-card">
      <p className="said">{m.ask}</p>
      {m.kind === "slip" ? (
        <div className="slip slip-saved">
          <p className="slip-title">{m.title}</p>
          <dl className="slip-rows">
            {slipRows(m.lines).map((r, i) => "label" in r
              ? <div key={i} className="slip-row"><dt>{r.label}</dt><dd>{r.value}</dd></div> : null)}
          </dl>
          <p className="stamp stamp-still">{en.demo.saved(m.stamp)}</p>
        </div>
      ) : (
        <div className="answer"><Rich lines={m.lines} /></div>
      )}
    </div>
  );
}

export function DayStory() {
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLLIElement | null)[]>([]);
  useEffect(() => {
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.i));
    }, { rootMargin: "-45% 0px -45% 0px" });
    refs.current.forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, []);
  return (
    <section id="day" className="band band-paper" aria-labelledby="day-title">
      <div className="wrap">
        <h2 id="day-title" className="section-title">{d.title}</h2>
        <p className="section-lede">{d.lede}</p>
        <div className="story">
          <ol className="story-moments">
            {d.moments.map((m, i) => (
              <li key={m.time} data-i={i} ref={(el) => { refs.current[i] = el; }}
                  className={`moment${i === active ? " is-active" : ""}`}>
                <p className="moment-time"><time>{m.time}</time></p>
                <p className="moment-when">{m.when}</p>
                <p className="moment-ask">“{m.ask}”</p>
                <div className="moment-inline"><Card m={m} /></div>
              </li>
            ))}
          </ol>
          <div className="story-stage" aria-hidden="true">
            <div className="story-sticky">
              <div key={active} className="story-swap"><Card m={d.moments[active]} /></div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
