import Link from "next/link";

import type { LegalDoc } from "@/lib/legal";

/** A plain reading page for the privacy notice and the pilot terms. */
export function LegalPage({ doc, other }: { doc: LegalDoc; other: { href: string; label: string } }) {
  return (
    <main className="legal" aria-labelledby="legal-h">
      <article className="legal-sheet">
        <p className="signin-name"><Link href="/">Cashflow Copilot</Link></p>
        <h1 id="legal-h">{doc.title}</h1>
        <p className="meta">Last updated {doc.updated}</p>
        <p className="legal-lead">{doc.lead}</p>
        {doc.sections.map((s) => (
          <section key={s.heading}>
            <h2>{s.heading}</h2>
            {s.body.length === 1 ? <p>{s.body[0]}</p> : <ul>{s.body.map((b) => <li key={b}>{b}</li>)}</ul>}
          </section>
        ))}
        <p className="legal-foot"><Link href={other.href}>{other.label}</Link> · <Link href="/">Back to the app</Link></p>
      </article>
    </main>
  );
}
