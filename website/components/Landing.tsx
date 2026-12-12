import Link from "next/link";

import { en } from "@/lib/strings/en";

const s = en;

// Hero: the value proposition, two CTAs, and an illustrative entry slip (not live data).
export function Hero() {
  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="hero-copy">
        <p className="eyebrow">{s.hero.eyebrow}</p>
        <h1 id="hero-title">{s.hero.title}</h1>
        <p className="lede">{s.hero.lede}</p>
        <div className="cta-row">
          <Link href="/register" className="btn btn-primary">{s.hero.primary}</Link>
          <a href="#how-it-works" className="btn btn-secondary">{s.hero.secondary}</a>
        </div>
      </div>
      <figure className="hero-figure">
        <div className="slip" role="img" aria-label={s.preview.slipTitle}>
          <p className="slip-title">{s.preview.slipTitle}</p>
          <ul className="slip-rows">
            {s.preview.slipRows.map((r) => (
              <li key={r.label}><span>{r.label}</span><span className="num">{r.value}</span></li>
            ))}
          </ul>
          <p className="slip-status"><span className="status-dot" aria-hidden="true" />{s.preview.slipStatus}</p>
          <div className="slip-actions" aria-hidden="true">
            <span className="btn btn-secondary">{s.preview.slipCancel}</span>
            <span className="btn btn-primary">{s.preview.slipConfirm}</span>
          </div>
        </div>
        <figcaption className="meta">{s.hero.previewCaption}</figcaption>
      </figure>
    </section>
  );
}

// Problems: ruled rows the owner will recognise.
export function Problems() {
  return (
    <section className="section" aria-labelledby="problems-title">
      <p className="eyebrow">{s.problems.eyebrow}</p>
      <h2 id="problems-title">{s.problems.title}</h2>
      <ol className="ledger">
        {s.problems.items.map((item) => (
          <li key={item.title} className="ledger-row">
            <h3>{item.title}</h3>
            <p className="secondary">{item.body}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

// Solution: practical outcomes, not features.
export function Solution() {
  return (
    <section className="section section-tint" aria-labelledby="solution-title">
      <p className="eyebrow">{s.solution.eyebrow}</p>
      <h2 id="solution-title">{s.solution.title}</h2>
      <p className="lede">{s.solution.lede}</p>
      <ul className="points">
        {s.solution.points.map((p) => <li key={p}>{p}</li>)}
      </ul>
    </section>
  );
}

// How it works: four numbered steps.
export function HowItWorks() {
  return (
    <section className="section" id="how-it-works" aria-labelledby="how-title">
      <p className="eyebrow">{s.how.eyebrow}</p>
      <h2 id="how-title">{s.how.title}</h2>
      <p className="lede">{s.how.lede}</p>
      <ol className="steps">
        {s.how.steps.map((step) => (
          <li key={step.title} className="step">
            <h3>{step.title}</h3>
            <p className="secondary">{step.body}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

// Features: every item carries a text status; planned items are never shown as available.
export function Features() {
  return (
    <section className="section section-tint" id="features" aria-labelledby="features-title">
      <p className="eyebrow">{s.features.eyebrow}</p>
      <h2 id="features-title">{s.features.title}</h2>
      <p className="lede">{s.features.lede}</p>
      <ul className="feature-grid">
        {s.features.items.map((f) => (
          <li key={f.title} className="feature">
            <p className={f.status === "available" ? "status status-available" : "status status-planned"}>
              {f.status === "available" ? s.features.available : s.features.planned}
            </p>
            <h3>{f.title}</h3>
            <p className="secondary">{f.body}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Product preview: illustrative screens with made-up figures, clearly labelled.
export function ProductPreview() {
  return (
    <section className="section" aria-labelledby="preview-title">
      <p className="eyebrow">{s.preview.eyebrow}</p>
      <h2 id="preview-title">{s.preview.title}</h2>
      <p className="lede">{s.preview.lede}</p>
      <div className="preview-grid">
        <figure className="screen" aria-labelledby="today-label">
          <figcaption id="today-label" className="meta">{s.preview.todayLabel} · sample</figcaption>
          <div className="screen-card">
            <p className="screen-title">{s.preview.cashTitle}</p>
            <ul className="ledger-list">
              {s.preview.cashRows.map((r) => (
                <li key={r.label}><span>{r.label}</span><span className="num">{r.value}</span></li>
              ))}
            </ul>
            <p className="screen-title">{s.preview.stockTitle}</p>
            <p className="status status-low"><span className="num">{s.preview.stockLow}</span></p>
          </div>
        </figure>
        <figure className="screen" aria-labelledby="chat-label">
          <figcaption id="chat-label" className="meta">{s.preview.chatLabel} · sample</figcaption>
          <div className="screen-card">
            <p className="question">{s.preview.chatQuestion}</p>
            <p className="answer">{s.preview.chatAnswer}</p>
            <p className="meta">{s.preview.chatTag}</p>
          </div>
        </figure>
      </div>
    </section>
  );
}

// Trust: privacy, limits and contact (no testimonials are invented).
export function Trust() {
  return (
    <section className="section section-tint" id="privacy" aria-labelledby="trust-title">
      <p className="eyebrow">{s.trust.eyebrow}</p>
      <h2 id="trust-title">{s.trust.title}</h2>
      <ul className="trust-list">
        {s.trust.items.map((item) => (
          <li key={item.title} className="ledger-row">
            <h3>{item.title}</h3>
            <p className="secondary">{item.body}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Final CTA: one registration action.
export function FinalCta() {
  return (
    <section className="final-cta" aria-labelledby="final-title">
      <h2 id="final-title">{s.finalCta.title}</h2>
      <p className="lede">{s.finalCta.lede}</p>
      <Link href="/register" className="btn btn-primary">{s.finalCta.primary}</Link>
    </section>
  );
}
