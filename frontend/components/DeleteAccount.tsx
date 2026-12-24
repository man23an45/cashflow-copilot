"use client";

import { useState } from "react";
import { deleteAccount } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

export const DELETED_KEY = "cc_account_deleted";

/** Settings: delete the signed-in person's account (privacy review). Typed confirmation, no undo. */
export function DeleteAccount() {
  const w = useWorkspace();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (w.account.status !== "signed") return null;
  const owner = w.account.role === "owner";
  const shop = w.book?.business || t.account.shop;

  async function run() {
    setBusy(true);
    setError("");
    try {
      const r = await deleteAccount();
      try { sessionStorage.setItem(DELETED_KEY, r.login_removed ? t.account.del.done : t.account.del.doneLoginLeft); } catch { /* private mode */ }
      await w.signOut();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <div className="field-row">
        <button type="button" className="btn btn-quiet btn-sm danger-text" onClick={() => setOpen(true)}>{t.account.del.open}</button>
      </div>
    );
  }
  return (
    <div className="field danger-box" role="group" aria-labelledby="del-h">
      <h3 id="del-h" style={{ margin: 0, fontSize: "var(--text-body)" }}>{t.account.del.title}</h3>
      <p style={{ margin: 0 }}>{owner ? t.account.del.ownerWhat(shop) : t.account.del.memberWhat(shop)}</p>
      {owner && <p className="meta" style={{ margin: 0 }}>{t.account.del.exportFirst}</p>}
      <label htmlFor="del-type">{t.account.del.typeLabel}</label>
      <input id="del-type" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off"
             autoCapitalize="characters" spellCheck={false} aria-invalid={error ? true : undefined} />
      {error && <p className="status-error" role="alert">{error}</p>}
      <div className="field-row">
        <button type="button" className="btn btn-danger" disabled={busy || typed.trim() !== "DELETE"} onClick={() => void run()}>
          {busy ? t.account.del.deleting : t.account.del.confirm}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => { setOpen(false); setTyped(""); setError(""); }}>
          {t.account.del.cancel}
        </button>
      </div>
    </div>
  );
}
