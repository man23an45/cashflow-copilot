import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";

import { LiveDemo } from "./LiveDemo";

export function Hero() {
  const h = en.hero;
  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="wrap hero-grid">
        <div className="hero-copy">
          <h1 id="hero-title" className="hero-title">{h.title}</h1>
          <p className="hero-lede">{h.lede}</p>
          <div className="cta-row">
            <a href="#join" className="btn btn-marigold btn-lg">{h.primary}</a>
            {APP_URL ? <a href={APP_URL} className="btn btn-ghost btn-lg">{h.secondary}</a> : null}
          </div>
          <p className="hero-note">{h.note}</p>
        </div>
        <div id="demo" className="hero-demo"><LiveDemo /></div>
      </div>
    </section>
  );
}

export function Trust() {
  const tr = en.trust;
  return (
    <section id="trust" className="band band-lagoon" aria-labelledby="trust-title">
      <div className="wrap">
        <h2 id="trust-title" className="section-title">{tr.title}</h2>
        <div className="trust-rows">
          {tr.rows.map((r) => (
            <div key={r.head} className="trust-row">
              <h3>{r.head}</h3>
              <p>{r.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function Works() {
  const w = en.works;
  return (
    <section className="band band-paper" aria-labelledby="works-title">
      <div className="wrap">
        <h2 id="works-title" className="section-title">{w.title}</h2>
        <p className="section-lede">{w.lede}</p>
        <div className="works-grid">
          <div>
            <h3 className="works-head">{w.now}</h3>
            <ul className="works-list">{w.nowItems.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
          <div>
            <h3 className="works-head works-head-next">{w.next}</h3>
            <ul className="works-list works-list-next">{w.nextItems.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        </div>
      </div>
    </section>
  );
}
