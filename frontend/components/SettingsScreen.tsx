"use client";

// Settings: business name, theme, cash alert level, which answers mode is on
// (read only), and the data kept on this device. Changing the business name is
// a setting, not a ledger entry, so it needs no slip.
import { SUPPORT_EMAIL } from "@/lib/config";
import { DELETED_KEY, DeleteAccount } from "@/components/DeleteAccount";
import { BooksSetup } from "@/components/BooksSetup";
import { FeedbackBox } from "@/components/FeedbackBox";
import Link from "next/link";
import { useEffect, useState } from "react";

import { accountsEnabled } from "@/lib/supabase";

import { t } from "@/lib/strings/en";
import { useWorkspace, type Theme } from "@/lib/workspace";
import { PeopleSettings } from "@/components/PeopleSettings";

const UPI = /^[a-zA-Z0-9][a-zA-Z0-9._-]{1,63}@[a-zA-Z][a-zA-Z0-9]{1,31}$/;

/** The shop's own UPI ID: reminder drafts then carry a pay link that opens the customer's UPI app. */
function UpiField() {
  const w = useWorkspace();
  const current = w.book?.setup?.upi_id ?? "";
  const [v, setV] = useState(current);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => { setV(current); }, [current]);
  const s = t.settings.upi;

  async function save(value: string) {
    setMsg(""); setErr("");
    const clean = value.trim();
    if (clean && !UPI.test(clean)) { setErr(s.invalid); return; }
    try {
      await w.setBooks({ software: w.book?.setup?.software ?? "none", mode: w.book?.setup?.mode ?? "copilot", upi_id: clean || null });
      setMsg(clean ? s.saved : s.removed);
    } catch (e) { setErr((e as Error).message); }
  }

  return (
    <form className="field" onSubmit={(e) => { e.preventDefault(); void save(v); }}>
      <label htmlFor="upi">{s.label}</label>
      <div className="field-row">
        <input id="upi" type="text" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false}
               value={v} maxLength={80} placeholder="shopname@okaxis" aria-describedby="upi-help upi-err"
               aria-invalid={err ? true : undefined} onChange={(e) => { setV(e.target.value); setMsg(""); setErr(""); }} />
        <button type="submit" className="btn btn-secondary" disabled={v.trim() === current}>{t.settings.save}</button>
        {current && <button type="button" className="btn btn-quiet" onClick={() => { setV(""); void save(""); }}>{s.remove}</button>}
      </div>
      <span id="upi-help" className="meta">{s.help}</span>
      <span id="upi-err" className="status-error" role="alert">{err}</span>
      <span className="meta" role="status">{msg}</span>
    </form>
  );
}

export function SettingsScreen() {
  const w = useWorkspace();
  const [deletedNote, setDeletedNote] = useState("");
  useEffect(() => {
    try {
      const note = sessionStorage.getItem(DELETED_KEY);
      if (note) { setDeletedNote(note); sessionStorage.removeItem(DELETED_KEY); }
    } catch { /* private mode */ }
  }, [w.account.status]);
  const [name, setName] = useState("");
  const [alert, setAlert] = useState("");
  const [savedName, setSavedName] = useState(false);
  const [savedAlert, setSavedAlert] = useState(false);
  const [nameError, setNameError] = useState("");
  const [alertError, setAlertError] = useState("");

  useEffect(() => { if (w.book) setName(w.book.business); }, [w.book]);
  useEffect(() => { setAlert(w.settings.minBalance === null ? "" : String(w.settings.minBalance)); }, [w.settings.minBalance]);

  function exportData() {
    const blob = new Blob([JSON.stringify({ book: w.book, statements: w.statements.map((s) => ({ name: s.name, text: s.text })) }, null, 2)],
                          { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "cashflow-copilot-records.json";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const themes: [Theme, string][] = [["system", t.settings.themeSystem], ["light", t.settings.themeLight], ["dark", t.settings.themeDark]];

  return (
    <div className="screen">
      <main className="page" aria-labelledby="settings-h">
        <div className="page-inner">
          <h1 id="settings-h" className="page-title">{t.settings.title}</h1>

          {w.account.status === "loading" && <p className="meta" role="status">{t.today.loading}</p>}
          {w.account.status !== "loading" && (w.account.status === "signed" || accountsEnabled) && (
            <section className="field" aria-labelledby="acct-h">
              <h2 id="acct-h" style={{ margin: 0, fontSize: "var(--text-section)" }}>{t.account.title}</h2>
              {w.account.status === "signed" ? (
                <>
                  <span>{t.account.signedInAs(w.account.email)}</span>
                  {w.account.role && <span className="meta">{t.account.shop}: {w.book?.business} · {t.account.role[w.account.role]}</span>}
                  {w.account.shops.length > 1 && (
                    <div className="field">
                      <label htmlFor="shop-switch">{t.account.switchShop}</label>
                      <select id="shop-switch" value={w.account.shopId ?? ""} onChange={(e) => w.switchShop(e.target.value)}>
                        {w.account.shops.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                      </select>
                    </div>
                  )}
                  <div className="field-row">
                    <button type="button" className="btn btn-secondary" onClick={() => void w.signOut()}>{t.account.signOut}</button>
                  </div>
                  <DeleteAccount />
                </>
              ) : (
                <>
                  {deletedNote && <p className="notice-card" role="status">{deletedNote}</p>}
                  <span className="meta">{t.account.guestNote}</span>
                  <div className="field-row"><Link className="btn btn-secondary" href="/signin">{t.account.signIn}</Link></div>
                </>
              )}
            </section>
          )}

          <PeopleSettings />

          {w.account.status !== "loading" && (
            <section className="field" aria-label="Where you keep your books"><BooksSetup level={2} /></section>
          )}

          {(w.account.status === "guest" || (w.account.status === "signed" && w.account.role === "owner")) && (
          <form className="field" onSubmit={(e) => { e.preventDefault(); setNameError("");
            w.setBusinessName(name).then(() => setSavedName(true)).catch((err: Error) => setNameError(err.message)); }}>
            <label htmlFor="biz">{t.settings.business}</label>
            <div className="field-row">
              <input id="biz" type="text" value={name} maxLength={80} aria-describedby="biz-help"
                     onChange={(e) => { setName(e.target.value); setSavedName(false); }} />
              <button type="submit" className="btn btn-secondary" disabled={!name.trim() || name.trim() === w.book?.business}>{t.settings.save}</button>
            </div>
            <span id="biz-help" className="meta">{t.settings.businessHelp}</span>
            <span className="status-error" role="alert">{nameError}</span>
            <span className="meta" role="status">{savedName ? t.settings.saved : ""}</span>
          </form>
          )}

          {w.canChangeBooks && w.book && <UpiField />}

          <fieldset className="field">
            <legend>{t.settings.theme}</legend>
            {themes.map(([v, label]) => (
              <label key={v} className="radio">
                <input type="radio" name="theme" value={v} checked={w.settings.theme === v} onChange={() => w.updateSettings({ theme: v })} />
                {label}
              </label>
            ))}
          </fieldset>

          <fieldset className="field">
            <legend>Reply language</legend>
            {([["en", "English"], ["hinglish", "Hinglish"]] as const).map(([v, label]) => (
              <label key={v} className="radio">
                <input type="radio" name="reply" value={v} checked={(w.settings.replyLang ?? "en") === v}
                       onChange={() => w.updateSettings({ replyLang: v })} aria-describedby="reply-help" />
                {label}
              </label>
            ))}
            <span id="reply-help" className="meta">The bot&apos;s answers and entry slips in Chat, in simple, respectful Hinglish
              (&ldquo;aap&rdquo;). Figures stay exactly the same. Your book, exports and the CA&apos;s files stay in English.</span>
          </fieldset>

          <fieldset className="field">
            <legend>{t.voice.setting}</legend>
            {([["en-IN", t.voice.english], ["hi-IN", t.voice.hindi]] as const).map(([v, label]) => (
              <label key={v} className="radio">
                <input type="radio" name="voice" value={v} checked={(w.settings.voiceLang ?? "en-IN") === v}
                       onChange={() => w.updateSettings({ voiceLang: v })} aria-describedby="voice-help" />
                {label}
              </label>
            ))}
            <span id="voice-help" className="meta">{t.voice.help}</span>
          </fieldset>

          <form id="alert" className="field" onSubmit={(e) => {
            e.preventDefault();
            const clean = alert.replace(/[,₹\s]/g, "");
            const n = clean === "" ? null : Number(clean);
            if (n !== null && (!/^\d{1,11}(\.\d{1,2})?$/.test(clean) || !Number.isFinite(n))) { setAlertError(t.settings.alertBad); return; }
            w.updateSettings({ minBalance: n });
            setSavedAlert(true);
          }}>
            <label htmlFor="alert-in">{t.settings.alert} (₹)</label>
            <div className="field-row">
              <input id="alert-in" type="text" inputMode="numeric" value={alert} placeholder={t.settings.alertPlaceholder}
                     aria-describedby="alert-help alert-err" aria-invalid={alertError ? true : undefined}
                     onChange={(e) => { setAlert(e.target.value); setSavedAlert(false); setAlertError(""); }} />
              <button type="submit" className="btn btn-secondary">{t.settings.save}</button>
            </div>
            <span id="alert-help" className="meta">{t.settings.alertHelp}</span>
            <span id="alert-err" className="status-error" role="alert">{alertError}</span>
            <span className="meta" role="status">{savedAlert ? t.settings.saved : ""}</span>
          </form>

          <div className="field">
            <span style={{ fontWeight: "var(--weight-strong)" }}>{t.settings.ai}</span>
            {w.badge && <span className={`badge${w.provider === "rules" ? "" : " ai"}`}>{w.badge}</span>}
            <span className="meta">{t.settings.aiHelp}</span>
          </div>

          <div className="field">
            <span style={{ fontWeight: "var(--weight-strong)" }}>{t.settings.data}</span>
            <span className="meta">{w.account.status === "signed" ? t.footer.signed : t.footer.device}</span>
            <div className="field-row">
              <button type="button" className="btn btn-secondary" onClick={exportData} disabled={!w.book}>{t.settings.export}</button>
              {w.account.status === "guest" && (
                <button type="button" className="btn btn-secondary" onClick={() => void w.resetBook()}>{t.settings.reset}</button>
              )}
            </div>
          </div>

          <div className="field">
            <span style={{ fontWeight: "var(--weight-strong)" }}>{t.settings.help}</span>
            <span className="meta">{t.settings.helpText} <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a></span>
            <span className="meta"><Link href="/privacy">{t.settings.privacy}</Link> · <Link href="/terms">{t.settings.terms}</Link></span>
          </div>

          <FeedbackBox />
        </div>
      </main>
    </div>
  );
}
