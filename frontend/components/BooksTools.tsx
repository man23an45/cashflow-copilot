"use client";

// What follows from where the shop keeps its books:
// - PartiesImport: the one-time "Move my balances here", or "Update balances" when the other app is the book.
// - ItemsImport: add items, or "Update stock" when the other app is the book.
// - ExportForCA: entries as a file for TallyPrime or Zoho Books (only if the shop chose one and keeps its book here).
import { useState } from "react";

import { ImportSheet } from "@/components/ImportSheet";
import { ApiError, exportBooks } from "@/lib/api";
import { appName, capital, balancesMoved, exportTarget, setupOf } from "@/lib/books";
import { useWorkspace } from "@/lib/workspace";

export function PartiesImport() {
  const w = useWorkspace();
  const setup = setupOf(w.book);
  const app = appName(setup.software);
  if (setup.mode === "mirror") {
    return <ImportSheet kind="parties" title={`Update balances from ${app}`}
                        help={`${capital(app)} is your main book. Share or upload its latest customer report here every few days: new customers are added and changed balances are brought in line, after you confirm. A CSV, Excel or PDF report.`} />;
  }
  if (setup.software === "none") return <ImportSheet kind="parties" />;
  const moved = balancesMoved(w.book);
  return (
    <>
      {moved ? (
        <div className="import-sheet">
          <h3>Balances moved from {app}</h3>
          <p className="secondary">Done in entry {moved.id}. From now on, record sales and udhaar here, not in {app}.
            To move them again, undo {moved.id} first (Entries log), so nothing is counted twice.</p>
        </div>
      ) : (
        <ImportSheet kind="parties" move title={`Move my balances from ${app} (one time)`}
                     help={`Upload ${app}'s customer report once: everyone it lists comes in with what they owe today. After this, keep your book here so the two don't drift apart.`} />
      )}
      <details className="export-guides">
        <summary>Add more customers from a spreadsheet</summary>
        <ImportSheet kind="parties" />
      </details>
    </>
  );
}

export function ItemsImport() {
  const setup = setupOf(useWorkspace().book);
  const app = appName(setup.software);
  if (setup.mode !== "mirror") return <ImportSheet kind="items" />;
  return <ImportSheet kind="items" title={`Update stock from ${app}`}
                      help={`${capital(app)} is your main book. Share or upload its latest stock report here every few days: new items are added and changed stock is brought in line, up or down, after you confirm. A CSV, Excel or PDF report.`} />;
}

function monthStart() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
}
function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function ExportForCA() {
  const w = useWorkspace();
  const target = exportTarget(setupOf(w.book));
  const [start, setStart] = useState(monthStart);
  const [end, setEnd] = useState(today);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  if (!target) return null;
  const app = target === "tally" ? "TallyPrime" : "Zoho Books";

  async function download() {
    setBusy(true); setError(""); setMsg("");
    try {
      const r = await exportBooks(w.book, target!, start, end);
      const bytes = Uint8Array.from(atob(r.content_b64), (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
      const a = document.createElement("a");
      a.href = url; a.download = r.filename; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setMsg(`Downloaded ${r.filename}. The README inside says how to import it.`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't make the file. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="import-sheet" aria-labelledby="export-h" onSubmit={(e) => { e.preventDefault(); void download(); }}>
      <h3 id="export-h">Entries for {app}</h3>
      <p className="secondary">For your CA: confirmed entries between these dates as a file {app} can import.
        Undone entries are left out. Export each period once, or the entries will be added twice.</p>
      <div className="field-row">
        <label className="field">From<input type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} /></label>
        <label className="field">To<input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} /></label>
      </div>
      <button type="submit" className="btn btn-secondary btn-sm" disabled={busy || !start || !end} aria-busy={busy}>
        {busy ? "Making the file…" : `Download for ${app}`}
      </button>
      <p className="meta" role="status">{msg}</p>
      {error && <p className="status-error" role="alert">{error}</p>}
    </form>
  );
}
