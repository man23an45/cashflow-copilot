"use client";

// Import items, or customers and suppliers, from a CSV or Excel file. The file is
// checked first and every row is shown with what will happen to it; nothing is
// saved here. "Review and confirm" hands one slip to Chat, where it is confirmed
// like any other entry, and it can be undone later as one correction.
import { FileUp } from "lucide-react";
import { useRef, useState } from "react";

import { ExportGuides } from "@/components/ExportGuides";
import { ApiError, importPreview, type ImportPreview } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1] ?? "");
    r.onerror = () => reject(new Error("read"));
    r.readAsDataURL(file);
  });
}

export function ImportSheet({ kind, move = false, title, help }:
    { kind: "items" | "parties"; move?: boolean; title?: string; help?: string }) {
  const w = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [file, setFile] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const s = t.importer;

  async function pick(files: FileList | null) {
    const f = files?.[0];
    if (!f) return;
    setBusy(true); setError(""); setPreview(null); setFile(f.name);
    try {
      setPreview(await importPreview(w.book, f.name, await toBase64(f), move));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : s.failed);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  if (!w.canSave) return null;
  const word = (st: string) => (st === "new" ? s.statusNew : st === "update" ? (preview?.kind === "items" ? s.statusStock : s.statusUpdate) : st === "skip" ? s.statusSkip : s.statusError);
  const toSave = preview ? preview.counts.new + (preview.counts.update ?? 0) : 0;
  return (
    <div className="import-sheet">
      <h3 id={`imp-${kind}${move ? "-move" : ""}`}>{title ?? (kind === "items" ? s.titleItems : s.titleParties)}</h3>
      <p className="secondary">{help ?? (kind === "items" ? s.helpItems : s.helpParties)}{" "}
        <a href={kind === "items" ? "/templates/items-template.csv" : "/templates/people-template.csv"} download>{s.template}</a>
      </p>
      <label className={`btn btn-secondary btn-sm file-btn${busy ? " busy" : ""}`} aria-busy={busy}>
        <input ref={input} type="file" accept=".csv,.xlsx,.pdf,text/csv,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
               className="sr-only" disabled={busy} onChange={(e) => void pick(e.target.files)} />
        <FileUp aria-hidden="true" />{busy ? s.checking : s.choose}
      </label>
      <ExportGuides target={kind === "items" ? "items" : "parties"} />
      {error && <p className="status-error" role="alert">{error}</p>}
      <p className="sr-only" role="status">
        {preview ? s.summary(preview.counts.new, preview.counts.skip, preview.counts.error, preview.counts.update, preview.kind === "items") : busy ? s.checking : ""}</p>
      {preview && (
        <div className="import-preview" role="region" aria-label={s.previewLabel(file)}>
          <p>{s.summary(preview.counts.new, preview.counts.skip, preview.counts.error, preview.counts.update, preview.kind === "items")}</p>
          {preview.kind !== kind && <p className="secondary">{s.otherKind(preview.kind === "items")}</p>}
          <div className="table-wrap" tabIndex={0} role="group" aria-label={s.rowsLabel}>
            <table className="import-table">
              <thead><tr><th scope="col">{s.row}</th><th scope="col">{s.name}</th><th scope="col">{s.what}</th></tr></thead>
              <tbody>
                {preview.rows.map((r) => (
                  <tr key={r.row} className={`is-${r.status}`}>
                    <td>{r.row}</td>
                    <td>{r.name || "—"}</td>
                    <td><strong>{word(r.status)}</strong>{r.detail ? `: ${r.detail}` : ""}{r.reason ? `: ${r.reason}` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.pending ? (
            <button type="button" className="btn btn-primary" onClick={() => w.stageImport(preview)}>{s.review(toSave)}</button>
          ) : (
            <p className="secondary">{s.nothingNew}</p>
          )}
        </div>
      )}
    </div>
  );
}
