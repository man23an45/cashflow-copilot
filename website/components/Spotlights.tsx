// Two feature moments, drawn rather than told. Motion.tsx animates them as they scroll in;
// without JavaScript or with reduced motion they are simply there, finished.
//   Speak: one spoken question, the same answer in English and in Hinglish, and the figures
//          light up in pairs to show they are identical.
//   Summary: the morning summary card fills in, goes to the owner's own WhatsApp, and a
//          reminder's UPI link opens a pay card.
import QRCode from "qrcode";

import { site, type Lang } from "@/lib/strings";

import { Brace } from "./Brace";
import { Inline } from "./Rich";
import { CatLabel } from "./Sections";

const WAVE = [0.3, 0.55, 0.8, 0.45, 0.95, 0.6, 0.35, 0.7, 1, 0.5, 0.75, 0.4, 0.85, 0.55, 0.3, 0.65, 0.45, 0.25];

/** An answer with its figures marked: odd parts of `line` are figures, numbered in reading order. */
function Answer({ line, order }: { line: string[]; order: string[] }) {
  return (
    <p className="sp-answer-text">
      {line.map((part, i) => i % 2 === 1
        ? <span key={i} className="fig" data-fig={order.indexOf(part)}>{part}</span>
        : <Inline key={i} text={part} />)}
    </p>
  );
}

export function SpeakSpotlight({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const s = en.speak;
  const order = s.en.line.filter((_, i) => i % 2 === 1);        // the figures, as the English reply has them
  return (
    <section id="speak" className="band sp-speak" aria-labelledby="speak-title">
      <div className="wrap sp-grid">
        <div className="sp-copy">
          <Brace>{en.eyebrows.speak}</Brace>
          <h2 id="speak-title" className="h-lg" data-split>{s.title}</h2>
          <p className="lede">{s.lede}</p>
          <ul className="sp-points">{s.points.map((x) => <li key={x}>{x}</li>)}</ul>
        </div>
        <figure className="sp-stage" aria-labelledby="speak-cap">
          <div className="sp-mic-row">
            <span className="sp-mic" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Zm-7 9a7 7 0 0 0 14 0M12 19v3" /></svg></span>
            <span className="sp-wave" aria-hidden="true">{WAVE.map((h, i) => <i key={i} style={{ "--h": h } as React.CSSProperties} />)}</span>
            <span className="sp-listening" aria-hidden="true">{s.listening}</span>
          </div>
          <p className="sp-ask"><span className="sr-only">{s.askLabel}: </span>“{s.ask}”</p>
          <div className="sp-answers">
            <div className="sp-answer sp-en"><p className="sp-tag">{s.en.label}</p><Answer line={s.en.line} order={order} /></div>
            <div className="sp-answer sp-hi"><p className="sp-tag">{s.hi.label}</p><Answer line={s.hi.line} order={order} /></div>
          </div>
          <figcaption id="speak-cap" className="sp-same">{s.same}</figcaption>
        </figure>
      </div>
    </section>
  );
}

export async function SummarySpotlight({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const s = en.summary;
  // decorative QR: it encodes a plain note, never a payment address
  const qr = await QRCode.toString("Cashflow Copilot demo: this QR makes no payment.", {
    type: "svg", margin: 0, errorCorrectionLevel: "M", color: { dark: "#1f1d19", light: "#fffaf0" },
  });
  return (
    <section id="summary" className="band sp-summary" aria-labelledby="summary-title">
      <div className="wrap">
        <div className="sp-head">
          <div>
            <Brace>{en.eyebrows.summary}</Brace>
            <h2 id="summary-title" className="h-lg" data-split>{s.title}</h2>
          </div>
          <p className="lede">{s.lede}</p>
        </div>
        <div className="sum-stage">
          <div className="sum-card" aria-label={s.card}>
            <p className="sum-card-title">{s.card}</p>
            <ul className="sum-parts">
              {s.parts.map((x) => (
                <li key={x.title} className={`sum-part cat-edge-${x.cat}`}>
                  <CatLabel cat={x.cat} lang={lang} />
                  <strong>{x.title}</strong>
                  <span className="muted">{x.line}</span>
                </li>
              ))}
            </ul>
            <span className="sum-send" aria-hidden="true">{s.send}</span>
          </div>
          <svg className="sum-path" viewBox="0 0 120 60" aria-hidden="true"><path pathLength={1} d="M4 30 C 40 4, 80 56, 116 30" /></svg>
          <div className="sum-chat" aria-label={s.chatWho}>
            <p className="sum-chat-head"><span className="sum-dot" aria-hidden="true" />{s.chatWho} · <span className="muted">{s.chatTo}</span></p>
            <p className="sum-bubble">{s.chatText}</p>
          </div>
        </div>

        <div className="pay-row">
          <div className="pay-copy">
            <h3 className="h-sm">{s.payTitle}</h3>
            <p className="muted">{s.payLede}</p>
          </div>
          <div className="pay-demo" aria-label={s.pay.label}>
            <div className="pay-main">
              <p className="pay-small">{s.pay.label}</p>
              <p className="pay-shop">{s.pay.shop}</p>
              <p className="pay-amt">{s.pay.amount}</p>
              <p className="pay-small">{s.pay.note}</p>
              <span className="pay-open" aria-hidden="true">{s.pay.open}</span>
              <p className="pay-id"><span>UPI ID</span> <strong>{s.pay.upi}</strong></p>
            </div>
            <div className="pay-scan">
              <div className="pay-qr" role="img" aria-label={s.pay.qrNote} dangerouslySetInnerHTML={{ __html: qr }} />
              <p className="pay-small">{s.pay.qrNote}</p>
            </div>
          </div>
        </div>
        <p className="muted small">{s.note}</p>
      </div>
    </section>
  );
}
