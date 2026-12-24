import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";

import { PhoneDemo } from "./PhoneDemo";
import { Rich, slipRows } from "./Rich";

/** Hero: the shop's signboard carries the headline; the phone beside it plays a day, then takes your message. */
export function Hero() {
  const h = en.hero;
  return (
    <section className="hero board" aria-labelledby="hero-title">
      <div className="wrap hero-grid">
        <div className="hero-copy">
          <div className="signboard">
            <span className="nail nail-l" aria-hidden="true" />
            <span className="nail nail-r" aria-hidden="true" />
            <h1 id="hero-title" className="sign-title">
              <span className="sign-line">{h.titleA}</span>
              <span className="sign-line sign-line-red">{h.titleB}</span>
            </h1>
            <p className="sign-strip">{h.strip}</p>
          </div>
          <div className="hero-after">
            <p className="hero-lede">{h.lede}</p>
            <p className="hero-promise"><span className="chalk-tick" aria-hidden="true">✓</span>{h.promise}</p>
            <div className="cta-row">
              <a href="#join" className="btn btn-sign btn-lg">{h.primary}</a>
              {APP_URL ? <a href={APP_URL} className="btn btn-chalk btn-lg">{h.secondary}</a> : null}
            </div>
            <p className="hero-note">{h.note}</p>
          </div>
        </div>
        <div id="demo" className="hero-phone"><PhoneDemo /></div>
      </div>
    </section>
  );
}

type Moment = (typeof en.day.moments)[number];

function Reply({ m }: { m: Moment }) {
  if (m.kind === "slip") {
    return (
      <div className="slip slip-saved chalk-line">
        <p className="slip-title">{m.title}</p>
        <dl className="slip-rows">
          {slipRows(m.lines).map((r, i) => "label" in r
            ? <div key={i} className="slip-row"><dt>{r.label}</dt><dd>{r.value}</dd></div> : null)}
        </dl>
        {slipRows(m.lines).filter((r) => "note" in r).map((r, i) => <p key={i} className="slip-note">{(r as { note: string }).note}</p>)}
        <p className="stamp stamp-still">{en.demo.saved(m.stamp)}</p>
      </div>
    );
  }
  return <div className="chalk-answer chalk-line"><Rich lines={m.lines} /></div>;
}

/** "Dukaan ka ek din": the day is a real sequence, so the times are the structure, written on the board. */
export function DayStory() {
  const d = en.day;
  return (
    <section id="day" className="band board board-plain" aria-labelledby="day-title">
      <div className="wrap">
        <h2 id="day-title" className="chalk-title">{d.title}</h2>
        <p className="chalk-lede">{d.lede}</p>
        <ol className="day">
          {d.moments.map((m) => (
            <li key={m.time + m.ampm} className="day-moment" data-chalk>
              <p className="day-time chalk-line"><time>{m.time}</time> <span>{m.ampm}</span></p>
              <div className="day-body">
                <p className="day-when chalk-line">{m.when}</p>
                <p className="day-ask chalk-line">“{m.ask}”</p>
                <p className="sr-only">{d.reply}:</p>
                <Reply m={m} />
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

/** What it reads: price tags hung on a string, one string per kind of thing. */
export function Works() {
  const w = en.works;
  return (
    <section id="works" className="band paper" aria-labelledby="works-title">
      <div className="wrap">
        <h2 id="works-title" className="paint-title">{w.title}</h2>
        <p className="section-lede">{w.lede}</p>
        <div className="tag-rows">
          {w.groups.map((g) => (
            <div key={g.head} className="tag-row" data-tags>
              <h3 className="tag-head">{g.head}</h3>
              <ul className="tags">
                {g.items.map((x) => <li key={x} className="tag">{x}</li>)}
              </ul>
            </div>
          ))}
        </div>
        <div className="guides">
          <h3 className="guides-title">{w.guidesTitle}</h3>
          <p className="guides-lede">{w.guidesLede}</p>
          {w.guides.map((g) => (
            <details key={g.app} className="guide">
              <summary>{g.app}</summary>
              <ol>{g.steps.map((x) => <li key={x}>{x}</li>)}</ol>
              <p className="guide-file">{g.file}</p>
            </details>
          ))}
          <p className="fine">{w.guidesFallback}</p>
        </div>
        <p className="works-soon">{w.soon}</p>
        <p className="fine">{w.note}</p>
      </div>
    </section>
  );
}

/** The shop's rules, painted on a board by the counter. */
export function Trust() {
  const tr = en.trust;
  return (
    <section id="trust" className="band paper paper-deep" aria-labelledby="trust-title">
      <div className="wrap trust-grid">
        <div>
          <h2 id="trust-title" className="paint-title">{tr.title}</h2>
          <p className="section-lede">{tr.lede}</p>
        </div>
        <ol className="rules">
          {tr.rows.map((r, i) => (
            <li key={r.head} className="rule">
              <span className="rule-n" aria-hidden="true">{i + 1}</span>
              <div>
                <h3>{r.head}</h3>
                <p>{r.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

export function Faq() {
  const f = en.faq;
  return (
    <section id="faq" className="band board board-plain" aria-labelledby="faq-title">
      <div className="wrap faq-wrap">
        <h2 id="faq-title" className="chalk-title">{f.title}</h2>
        <div className="faq">
          {f.items.map((x) => (
            <details key={x.q} className="faq-item">
              <summary>{x.q}</summary>
              <p>{x.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
