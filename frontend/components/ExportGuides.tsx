// "How do I get this file?" One closed disclosure per app, so the upload area stays short.
import { GUIDE_FALLBACK, guidesFor, type GuideTarget } from "@/lib/exportGuides";

export function ExportGuides({ target }: { target: GuideTarget }) {
  const guides = guidesFor(target);
  return (
    <details className="export-guides">
      <summary>{target === "statement" ? "How to download a statement" : "How to get this file from Khatabook, Tally, Zoho and others"}</summary>
      <ul className="guide-list">
        {guides.map((g) => (
          <li key={g.app}>
            <details className="guide">
              <summary><strong>{g.app}</strong> <span className="sub">{g.report}</span></summary>
              <ol>{g.steps.map((s) => <li key={s}>{s}</li>)}</ol>
              <p className="meta">{g.file}</p>
            </details>
          </li>
        ))}
      </ul>
      <p className="meta">{GUIDE_FALLBACK} These apps are not connected to Cashflow Copilot; you upload the file yourself.</p>
    </details>
  );
}
