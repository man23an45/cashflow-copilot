"use client";

// People in this shop (Notion #47). The owner invites by email and role; the app
// never sends anything: it gives a message to share on WhatsApp or copy. When the
// person signs in with that email they join with that role.
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ApiError, invitePerson, people, removePerson, revokeInvite, type People } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

import { CopyButton } from "./CopyButton";
import { WhatsAppButton } from "./WhatsAppButton";

export function PeopleSettings() {
  const w = useWorkspace();
  const a = w.account;
  const [data, setData] = useState<People | null>(null);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"staff" | "accountant">("staff");
  const [busy, setBusy] = useState(false);
  const [share, setShare] = useState<{ email: string; text: string } | null>(null);
  const shop = a.status === "signed" ? a.shops.find((s) => s.id === a.shopId)?.name ?? "" : "";
  const s = t.people;

  const load = useCallback(() => {
    people().then(setData).catch(() => setError(s.loadFailed));
  }, [s.loadFailed]);
  useEffect(() => { if (a.status === "signed" && a.shopId) load(); }, [a, load]);
  if (a.status !== "signed" || !a.shopId) return null;
  const owner = a.role === "owner";

  async function invite(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(""); setShare(null);
    try {
      const r = await invitePerson(email.trim(), role);
      const link = `${window.location.origin}/signin`;
      setShare({ email: r.invite.email, text: s.message(shop, s.roleName[role], r.invite.email, link) });
      setEmail("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : s.failed);
    } finally { setBusy(false); }
  }

  const [asking, setAsking] = useState<string | null>(null);      // one check before someone loses access

  async function act(fn: () => Promise<unknown>, done: string) {
    setError("");
    try { await fn(); w.setAnnounce(done); load(); } catch (err) { setError(err instanceof ApiError ? err.message : s.failed); }
  }

  return (
    <section className="field" aria-labelledby="people-h" style={{ gap: "var(--space-3)" }}>
      <h2 id="people-h" style={{ margin: 0, fontSize: "var(--text-section)" }}>{s.title}</h2>
      <p className="meta">{s.help}</p>
      {data && (
        <ul className="ledger">
          {data.members.map((m) => (
            <li key={m.user_id}>
              <div className="ledger-row">
                <span>{m.email || s.unknownEmail}{m.you ? ` ${s.you}` : ""}<span className="sub">{asking === m.user_id ? s.sure(m.email) : s.roleName[m.role]}</span></span>
                {owner && !m.you && m.role !== "owner" && (asking === m.user_id ? (
                  <span className="actions" role="group" aria-label={s.sure(m.email)}>
                    <button type="button" className="btn btn-primary btn-sm" autoFocus
                            onClick={() => { setAsking(null); void act(() => removePerson(m.user_id), s.removed(m.email)); }}
                            aria-label={s.removeLabel(m.email)}>{s.remove}</button>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAsking(null)}>{s.keep}</button>
                  </span>
                ) : (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAsking(m.user_id)}
                          aria-label={s.removeLabel(m.email)}>{s.remove}</button>
                ))}
              </div>
            </li>
          ))}
          {data.invites.map((i) => (
            <li key={i.id}>
              <div className="ledger-row">
                <span>{i.email}<span className="sub">{s.invited(s.roleName[i.role])}</span></span>
                <button type="button" className="btn btn-secondary btn-sm"
                        onClick={() => void act(() => revokeInvite(i.id), s.revoked(i.email))}
                        aria-label={s.revokeLabel(i.email)}>{s.revoke}</button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {owner && (
        <form onSubmit={invite} className="field" style={{ gap: "var(--space-2)" }} noValidate>
          <label htmlFor="inv-email">{s.emailLabel}</label>
          <input id="inv-email" type="email" inputMode="email" autoComplete="off" value={email}
                 onChange={(e) => setEmail(e.target.value)} aria-describedby="inv-help" />
          <fieldset className="field" style={{ gap: "var(--space-1)" }}>
            <legend>{s.roleLabel}</legend>
            {(["staff", "accountant"] as const).map((r) => (
              <label key={r} className="radio">
                <input type="radio" name="inv-role" value={r} checked={role === r} onChange={() => setRole(r)} />
                {s.roleName[r]}<span className="meta">&nbsp;{s.roleHelp[r]}</span>
              </label>
            ))}
          </fieldset>
          <span id="inv-help" className="meta">{s.inviteHelp}</span>
          <div className="field-row">
            <button type="submit" className="btn btn-primary" disabled={busy || !email.trim()}>{busy ? s.inviting : s.invite}</button>
          </div>
        </form>
      )}
      {share && (
        <div className="notice-card" role="status">
          <p>{s.shareNow(share.email)}</p>
          <div className="field-row" style={{ flexWrap: "wrap" }}>
            <WhatsAppButton text={share.text} />
            <CopyButton text={share.text} label={s.copy} />
          </div>
        </div>
      )}
      {error && <p className="status-error" role="alert">{error}</p>}
    </section>
  );
}
