"use client";

// Signed in but with no shop to show yet: name the first shop, sign in again, or try again.
// Every screen sits behind it, so a new owner is asked wherever the app opens.
import { useState, type ReactNode } from "react";

import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

/** Signed in but no shop yet (or the book couldn't load): one short step, nothing else. */
export function AccountGate() {
  const w = useWorkspace();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const a = w.account;
  if (a.status === "loading") return <p className="meta" role="status">{t.today.loading}</p>;
  if (a.status !== "signed") return null;
  if (a.error) {
    const ended = /401|expired|sign in|sign-in/i.test(a.error);
    return (
      <div className="empty-state" role="alert">
        <p>{t.account.loadError}</p>
        <p className="secondary">{ended ? t.account.expired : a.error}</p>
        <div className="field-row">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => (ended ? void w.signInAgain() : window.location.reload())}>
            {ended ? t.account.signInAgain : t.account.retry}</button>
          <button type="button" className="btn-link" onClick={() => void w.signOut()}>{t.account.signOut}</button>
        </div>
      </div>
    );
  }
  return (
    <form className="empty-state field" style={{ maxWidth: "none" }} onSubmit={async (e) => {
      e.preventDefault();
      if (!name.trim()) return;
      setBusy(true); setError("");
      try { await w.createShop(name); } catch (err) { setError((err as Error).message); setBusy(false); }
    }}>
      <h2 style={{ margin: 0, fontSize: "var(--text-heading-sm)" }}>{t.account.noShopTitle}</h2>
      <p className="secondary">{t.account.noShopHelp}</p>
      <label htmlFor="shop-name">{t.account.shopName}</label>
      <div className="field-row">
        <input id="shop-name" type="text" value={name} maxLength={120} autoComplete="organization"
               onChange={(e) => setName(e.target.value)} />
        <button type="submit" className="btn btn-primary" disabled={busy || !name.trim()}>{busy ? t.account.creating : t.account.create}</button>
      </div>
      {error && <p className="status-error" role="alert">{error}</p>}
    </form>
  );
}

export function Gate({ label, children }: { label: string; children: ReactNode }) {
  const { account: a } = useWorkspace();
  if (a.status === "loading" || (a.status === "signed" && (!a.shopId || !!a.error))) {
    return (
      <div className="screen">
        <main className="page" aria-label={label}>
          <div className="page-inner"><AccountGate /></div>
        </main>
      </div>
    );
  }
  return <>{children}</>;
}
