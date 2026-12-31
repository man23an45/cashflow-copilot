"use client";

// Settings: business name, theme, cash alert level, which answers mode is on
// (read only), and the data kept on this device. Changing the business name is
// a setting, not a ledger entry, so it needs no slip.
import { SUPPORT_EMAIL } from "@/lib/config";
import { DELETED_KEY, DeleteAccount } from "@/components/DeleteAccount";
import { BooksSetup } from "@/components/BooksSetup";
import { FeedbackBox } from "@/components/FeedbackBox";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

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
      stay("upi");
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

/** One group of settings: its name on the left of a wide screen, above it on a phone. */
function Group({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section className="settings-group" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <div className="settings-fields">{children}</div>
    </section>
  );
}

/** A short either/or choice as a pair of pills (real radios inside, so keys and screen readers work as usual). */
function Pills<V extends string>({ name, legend, value, options, help, onPick }: {
  name: string; legend: string; value: V; options: (readonly [V, string])[]; help?: string; onPick: (v: V) => void;
}) {
  return (
    <fieldset className="field choice-pills">
      <legend>{legend}</legend>
      {options.map(([v, label]) => (
        <label key={v} className="radio">
          <input type="radio" name={name} value={v} checked={value === v} onChange={() => onPick(v)}
                 aria-describedby={help ? `${name}-help` : undefined} />
          {label}
        </label>
      ))}
      {help && <span id={`${name}-help`} className="meta">{help}</span>}
    </fieldset>
  );
}

/** Save switches itself off once it has worked: a computer's keyboard goes back to the field (a phone's would pop up). */
const stay = (id: string) => { if (window.matchMedia("(pointer: fine)").matches) document.getElementById(id)?.focus(); };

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
            <Group id="acct-h" title={t.settings.groups.account}><div className="field">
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
            </div></Group>
          )}

          <Group id="grp-shop" title={t.settings.groups.shop}>
          {(w.account.status === "guest" || (w.account.status === "signed" && w.account.role === "owner")) && (
          <form className="field" onSubmit={(e) => { e.preventDefault(); setNameError("");
            w.setBusinessName(name).then(() => { setSavedName(true); stay("biz"); }).catch((err: Error) => setNameError(err.message)); }}>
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
          </Group>

          <PeopleSettings />

          <Group id="grp-look" title={t.settings.groups.look}>
            <Pills name="reply" legend={t.settings.replyLang} value={w.settings.replyLang ?? "en"} help={t.settings.replyHelp}
                   options={[["en", "English"], ["hinglish", "Hinglish"]]} onPick={(v) => w.updateSettings({ replyLang: v })} />
            <Pills name="voice" legend={t.voice.setting} value={w.settings.voiceLang ?? "en-IN"} help={t.voice.help}
                   options={[["en-IN", t.voice.english], ["hi-IN", t.voice.hindi]]} onPick={(v) => w.updateSettings({ voiceLang: v })} />
            <Pills name="theme" legend={t.settings.theme} value={w.settings.theme} options={themes} onPick={(v) => w.updateSettings({ theme: v })} />
          </Group>

          <Group id="grp-alerts" title={t.settings.groups.alerts}>
          <form id="alert" className="field" onSubmit={(e) => {
            e.preventDefault();
            const clean = alert.replace(/[,₹\s]/g, "");
            const n = clean === "" ? null : Number(clean);
            if (n !== null && (!/^\d{1,11}(\.\d{1,2})?$/.test(clean) || !Number.isFinite(n))) { setAlertError(t.settings.alertBad); return; }
            w.updateSettings({ minBalance: n });
            setSavedAlert(true);
            stay("alert-in");
          }}>
            <label htmlFor="alert-in">{t.settings.alert} (₹)</label>
            <div className="field-row">
              <input id="alert-in" type="text" inputMode="numeric" value={alert} placeholder={t.settings.alertPlaceholder}
                     aria-describedby="alert-help alert-err" aria-invalid={alertError ? true : undefined}
                     onChange={(e) => { setAlert(e.target.value); setSavedAlert(false); setAlertError(""); }} />
              <button type="submit" className="btn btn-secondary" disabled={alert.replace(/[,₹\s]/g, "") === (w.settings.minBalance === null ? "" : String(w.settings.minBalance))}>{t.settings.save}</button>
            </div>
            <span id="alert-help" className="meta">{t.settings.alertHelp}</span>
            <span id="alert-err" className="status-error" role="alert">{alertError}</span>
            <span className="meta" role="status">{savedAlert ? t.settings.saved : ""}</span>
          </form>
          </Group>

          {w.account.status !== "loading" && (
            <Group id="grp-books" title={t.settings.groups.books}><BooksSetup /></Group>
          )}

          <Group id="grp-data" title={t.settings.groups.data}>
          <div className="field">
            <span className="field-name">{t.settings.ai}</span>
            {w.badge && <span className={`badge${w.provider === "rules" ? "" : " ai"}`}>{w.badge}</span>}
            <span className="meta">{t.settings.aiHelp}</span>
          </div>

          <div className="field">
            <span className="field-name">{t.settings.data}</span>
            <span className="meta">{w.account.status === "signed" ? t.footer.signed : t.footer.device}</span>
            <div className="field-row">
              <button type="button" className="btn btn-secondary" onClick={exportData} disabled={!w.book}>{t.settings.export}</button>
              {w.account.status === "guest" && (
                <button type="button" className="btn btn-secondary" onClick={() => void w.resetBook()}>{t.settings.reset}</button>
              )}
            </div>
          </div>

          <div className="field">
            <span className="field-name">{t.settings.help}</span>
            <span className="meta">{t.settings.helpText} <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a></span>
            <span className="meta"><Link href="/privacy">{t.settings.privacy}</Link> · <Link href="/terms">{t.settings.terms}</Link></span>
          </div>

          <FeedbackBox />
          </Group>
        </div>
      </main>
    </div>
  );
}
