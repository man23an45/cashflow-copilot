"use client";

// Morning summary on Today: everything that needs the owner today in one message, worded in the
// reply language. Figures come from POST /api/brief (the same tested code as the rest of Today).
// The owner can send it to their own WhatsApp, share it, or copy it. The app never sends it.
import { useEffect, useState } from "react";

import { CopyButton } from "@/components/CopyButton";
import { ShareButton } from "@/components/ShareButton";
import { whatsappLink } from "@/components/WhatsAppButton";
import { brief as fetchBrief, type Brief } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

export function MorningBrief() {
  const w = useWorkspace();
  const lang = w.settings.replyLang ?? "en";
  const [b, setB] = useState<Brief | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!w.ready || (!w.book && !w.statements.length)) return;
    let live = true;
    const id = setTimeout(() => {
      fetchBrief({ book: w.book, statements: w.statements, min_balance: w.settings.minBalance })
        .then((r) => { if (live) { setB(r); setFailed(false); } })
        .catch(() => { if (live) setFailed(true); });
    }, 150);
    return () => { live = false; clearTimeout(id); };
  }, [w.ready, w.book, w.statements, w.settings.minBalance, lang]);

  const s = t.brief;
  if (failed && !b) return null;          // Today's own sections still show everything
  return (
    <section className="section brief" aria-labelledby="brief-h">
      <div className="section-head">
        <h2 id="brief-h">{s.title}</h2>
        <span className="meta">{s.help}</span>
      </div>
      {!b ? <p className="meta" role="status">{s.loading}</p> : (
        <>
          <ul className="brief-parts">
            {b.parts.map((p) => (
              <li key={p.key} className={`brief-${p.key}`}>
                <strong>{p.title}</strong>
                {p.lines.length > 0 && <span className="secondary"> {p.lines[0]}{p.lines.length > (p.stale ? 2 : 1) ? ` ${s.more(p.lines.length - (p.stale ? 2 : 1))}` : ""}</span>}
                {p.stale && <span className="status-warning brief-stale">{p.lines[p.lines.length - 1]}</span>}
              </li>
            ))}
          </ul>
          <div className="msg-footer" style={{ marginTop: 0 }}>
            <a className="btn btn-primary btn-sm" href={whatsappLink(b.text)} target="_blank" rel="noopener noreferrer">{s.whatsapp}</a>
            <ShareButton text={b.text} />
            <CopyButton text={b.text} />
          </div>
          <details className="brief-full">
            <summary>{s.show}</summary>
            <pre className="brief-text">{b.text}</pre>
          </details>
        </>
      )}
    </section>
  );
}
