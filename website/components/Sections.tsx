import { site, type Lang } from "@/lib/strings";

import { Brace } from "./Brace";
import { ChalkTrail } from "./ChalkTrail";
import { DayMore } from "./DayMore";
import { Phone3D } from "./Phone3D";
import { Rich, slipRows } from "./Rich";
import { ShopScene } from "./ShopScene";

type Cat = keyof ReturnType<typeof site>["cats"];

export function CatLabel({ cat, lang = "hi" }: { cat: Cat; lang?: Lang }) {
  return <span className={`cat cat-${cat}`}>{site(lang).cats[cat]}</span>;
}

/** The roughness that makes a stroke read as chalk: torn edges and a grainy fill. Defined once. */
function ChalkFilter() {
  return (
    <svg width="0" height="0" className="sr-only" aria-hidden="true" focusable="false">
      <filter id="chalk" x="-10%" y="-10%" width="120%" height="120%">
        <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="4" result="grain" />
        <feDisplacementMap in="SourceGraphic" in2="grain" scale="2.2" xChannelSelector="R" yChannelSelector="G" result="rough" />
        <feColorMatrix in="grain" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 -1.6 1.25" result="holes" />
        <feComposite in="rough" in2="holes" operator="in" />
      </filter>
    </svg>
  );
}

/** Hero: the wall is a chalkboard. Big cream type, chalk marks drawn around it, the shop's udhaar
 *  khata in chalk (Gupta's line is struck and rewritten when his UPI comes in), and the phone. */
export function Hero({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const h = en.hero;
  return (
    <section className="hero" aria-labelledby="hero-title">
      <ChalkFilter />
      <div className="board-dust" aria-hidden="true" />
      <ChalkTrail />
      <div className="wrap hero-grid">
        <div className="hero-copy">
          <Brace>{h.strip}</Brace>
          <h1 id="hero-title" className="display">
            <span className="line"><span className="line-in">{h.titleA}</span></span>
            <span className="line">
              <span className="line-in">
                {h.titleB.split(" ")[0]}{" "}
                <span className="circled">
                  {h.titleB.split(" ").slice(1).join(" ")}
                  <svg className="chalk-svg circle-mark" viewBox="0 0 400 140" preserveAspectRatio="none" aria-hidden="true">
                    <path pathLength={1} d="M30 78 C 22 30, 150 10, 250 16 C 350 22, 392 52, 380 88 C 366 128, 210 136, 120 126 C 52 118, 16 100, 34 64 C 46 40, 110 26, 170 24" />
                  </svg>
                </span>
              </span>
            </span>
          </h1>
          <p className="hero-lede" data-rise>{h.lede}</p>
          <div className="cta-row" data-rise>
            <a href="#join" className="btn btn-solid btn-lg">{h.primary}</a>
            <a href="#try" className="btn btn-ghost btn-lg">{h.secondary}</a>
          </div>
          <p className="hero-promise" data-rise>
            <svg className="chalk-svg tick" viewBox="0 0 40 32" aria-hidden="true"><path pathLength={1} d="M4 18 L15 27 L36 4" /></svg>
            {h.promise}
          </p>
          <ul className="hero-facts" data-rise aria-label={h.factsLabel}>{h.facts.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
        <div id="demo" className="hero-phone">
          <div className="blob blob-a" aria-hidden="true" />
          <div className="blob blob-b" aria-hidden="true" />
          <p className="phone-arrow chalk-text" aria-hidden="true">
            {h.arrow}
            <svg className="chalk-svg arrow" viewBox="0 0 120 70" aria-hidden="true">
              <path pathLength={1} d="M6 10 C 40 6, 84 18, 104 52" /><path pathLength={1} d="M88 46 L105 56 L110 36" />
            </svg>
          </p>
          <Phone3D lang={lang} />
        </div>
        <figure className="khata" aria-labelledby="khata-cap">
          <figcaption id="khata-cap" className="khata-title chalk-text">{h.khata.title}</figcaption>
          <svg className="chalk-svg khata-rule" viewBox="0 0 300 8" preserveAspectRatio="none" aria-hidden="true"><path pathLength={1} d="M2 5 C 80 2, 200 7, 298 3" /></svg>
          <ul>
            {h.khata.rows.map((r) => (
              <li key={r.name} className="khata-row chalk-text">
                <span className="khata-name">{r.name}</span>
                {"after" in r ? (
                  <span className="khata-amt">
                    <del className="khata-old">₹{r.amount}
                      <svg className="chalk-svg strike" viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true"><path pathLength={1} d="M2 14 L98 6" /></svg>
                    </del>
                    <ins className="khata-new">₹{r.after}<span className="khata-why"> {r.why}</span></ins>
                  </span>
                ) : <span className="khata-amt">₹{r.amount}</span>}
              </li>
            ))}
          </ul>
        </figure>
      </div>
    </section>
  );
}

type Moment = ReturnType<typeof site>["day"]["moments"][number];

function Reply({ m, saved }: { m: Moment; saved: string }) {
  if (m.kind === "slip") {
    return (
      <div className="slip slip-saved">
        <p className="slip-title">{m.title}</p>
        <dl className="slip-rows">
          {slipRows(m.lines).map((r, i) => "label" in r
            ? <div key={i} className="slip-row"><dt>{r.label}</dt><dd>{r.value}</dd></div> : null)}
        </dl>
        {slipRows(m.lines).filter((r) => "note" in r).map((r, i) => <p key={i} className="slip-note">{(r as { note: string }).note}</p>)}
        <p className="saved-note">{saved}</p>
      </div>
    );
  }
  return <div className="day-answer"><Rich lines={m.lines} /></div>;
}

/** "Dukaan ka ek din": a real sequence, so the times are the structure. On wide screens the shop and
 *  a clock stay beside you and change with the moment you're reading; otherwise it's a plain list. */
export function DayStory({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const d = en.day;
  return (
    <section id="day" className="band day-sec" aria-labelledby="day-title">
      <div className="wrap">
        <Brace>{en.eyebrows.day}</Brace>
        <h2 id="day-title" className="h-lg" data-split>{d.title}</h2>
        <p className="lede">{d.lede}</p>
        <ShopScene id="m" name={en.tryit.sign} className="shop-small" />
      </div>
      <div className="wrap day-flow">
        <div className="day-clock" aria-hidden="true">
          <ShopScene id="d" name={en.tryit.sign} className="shop-day" />
          <p className="day-clock-time chalk-text">{d.moments[0].time} <span>{d.moments[0].ampm}</span></p>
          <p className="day-clock-when">{d.moments[0].when}</p>
          <ol className="day-dots">
            {d.moments.map((m) => <li key={m.time + m.ampm} className={`cat-edge-${m.cat}`}><i />{m.time}</li>)}
          </ol>
        </div>
        <div className="day-rail" aria-hidden="true"><span /></div>
        <div>
        <ol className="day-list" id="day-list">
          {d.moments.map((m, i) => (
            <li key={m.time + m.ampm} tabIndex={i === 2 ? -1 : undefined} className={`day-card cat-edge-${m.cat}`} data-cat={m.cat} data-time={m.time} data-ampm={m.ampm} data-when={m.when}>
              <div className="day-head">
                <p className="day-time chalk-text"><time>{m.time}</time> <span>{m.ampm}</span></p>
                <CatLabel cat={m.cat} lang={lang} />
              </div>
              <p className="day-when">{m.when}</p>
              <p className="day-ask">“{m.ask}”</p>
              <p className="sr-only">{d.reply}:</p>
              <Reply m={m} saved={en.demo.savedLine} />
            </li>
          ))}
        </ol>
        <DayMore list="day-list" label={d.more(d.moments.length - 2)} />
        </div>
      </div>
    </section>
  );
}

export function Works({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const w = en.works;
  return (
    <section id="works" className="band" aria-labelledby="works-title">
      <div className="wrap split-wrap">
        <div>
          <Brace>{en.eyebrows.works}</Brace>
          <h2 id="works-title" className="h-lg h-side" data-split>{w.title}</h2>
          <p className="lede">{w.lede}</p>
          <p className="muted works-help">{w.guides}</p>
        </div>
        <div>
          <div className="tag-rows">
            {w.groups.map((g) => (
              <div key={g.head} className="tag-row" data-tags>
                <h3 className="tag-head">{g.head}</h3>
                <ul className="tags">{g.items.map((x) => <li key={x} className="tag">{x}</li>)}</ul>
              </div>
            ))}
          </div>
          <p className="muted small works-note">{w.soon} {w.note}</p>
        </div>
      </div>
    </section>
  );
}

/** The shop's rules, on a page of the khata: ruled paper, a red margin, and each rule ticked in pen as
 *  you read down. Not a sequence, so no numbers. */
export function Trust({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const tr = en.trust;
  return (
    <section id="trust" className="band khata-page" aria-labelledby="trust-title">
      <div className="wrap">
        <Brace>{en.eyebrows.trust}</Brace>
        <h2 id="trust-title" className="h-lg" data-split>{tr.title}</h2>
        <p className="lede">{tr.lede}</p>
        <ul className="rules">
          {tr.rows.map((r) => (
            <li key={r.head} className="rule">
              <svg className="rule-tick" viewBox="0 0 40 32" aria-hidden="true"><path pathLength={1} d="M4 18 L15 27 L36 4" /></svg>
              <h3 className="rule-head">{r.head}</h3>
              <p className="rule-body">{r.body}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Faq({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const f = en.faq;
  return (
    <section id="faq" className="band" aria-labelledby="faq-title">
      <div className="wrap split-wrap">
        <div>
          <Brace>{en.eyebrows.faq}</Brace>
          <h2 id="faq-title" className="h-lg" data-split>{f.title}</h2>
        </div>
        <div className="faq">
          {f.items.map((x) => (
            <details key={x.q} className="faq-item">
              <summary><span>{x.q}</span><span className="plus" aria-hidden="true" /></summary>
              <p>{x.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
