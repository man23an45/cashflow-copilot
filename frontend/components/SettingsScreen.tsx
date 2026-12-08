"use client";

// Settings: business name, theme, cash alert level, which answers mode is on
// (read only), and the data kept on this device. Changing the business name is
// a setting, not a ledger entry, so it needs no slip.
import { useEffect, useState } from "react";

import { t } from "@/lib/strings/en";
import { useWorkspace, type Theme } from "@/lib/workspace";

export function SettingsScreen() {
  const w = useWorkspace();
  const [name, setName] = useState("");
  const [alert, setAlert] = useState("");
  const [savedName, setSavedName] = useState(false);
  const [savedAlert, setSavedAlert] = useState(false);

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

          <form className="field" onSubmit={(e) => { e.preventDefault(); w.setBusinessName(name); setSavedName(true); }}>
            <label htmlFor="biz">{t.settings.business}</label>
            <div className="field-row">
              <input id="biz" type="text" value={name} maxLength={80} aria-describedby="biz-help"
                     onChange={(e) => { setName(e.target.value); setSavedName(false); }} />
              <button type="submit" className="btn btn-secondary" disabled={!name.trim() || name.trim() === w.book?.business}>{t.settings.save}</button>
            </div>
            <span id="biz-help" className="meta">{t.settings.businessHelp}</span>
            <span className="meta" role="status">{savedName ? t.settings.saved : ""}</span>
          </form>

          <fieldset className="field">
            <legend>{t.settings.theme}</legend>
            {themes.map(([v, label]) => (
              <label key={v} className="radio">
                <input type="radio" name="theme" value={v} checked={w.settings.theme === v} onChange={() => w.updateSettings({ theme: v })} />
                {label}
              </label>
            ))}
          </fieldset>

          <form id="alert" className="field" onSubmit={(e) => {
            e.preventDefault();
            const n = alert.trim() === "" ? null : Number(alert.replace(/[,₹\s]/g, ""));
            if (n !== null && (!Number.isFinite(n) || n < 0)) return;
            w.updateSettings({ minBalance: n });
            setSavedAlert(true);
          }}>
            <label htmlFor="alert-in">{t.settings.alert} (₹)</label>
            <div className="field-row">
              <input id="alert-in" type="text" inputMode="numeric" value={alert} placeholder={t.settings.alertPlaceholder}
                     aria-describedby="alert-help" onChange={(e) => { setAlert(e.target.value); setSavedAlert(false); }} />
              <button type="submit" className="btn btn-secondary">{t.settings.save}</button>
            </div>
            <span id="alert-help" className="meta">{t.settings.alertHelp}</span>
            <span className="meta" role="status">{savedAlert ? t.settings.saved : ""}</span>
          </form>

          <div className="field">
            <span style={{ fontWeight: "var(--weight-strong)" }}>{t.settings.ai}</span>
            {w.badge && <span className={`badge${w.provider === "rules" ? "" : " ai"}`}>{w.badge}</span>}
            <span className="meta">{t.settings.aiHelp}</span>
          </div>

          <div className="field">
            <span style={{ fontWeight: "var(--weight-strong)" }}>{t.settings.data}</span>
            <span className="meta">{t.footer.device}</span>
            <div className="field-row">
              <button type="button" className="btn btn-secondary" onClick={exportData} disabled={!w.book}>{t.settings.export}</button>
              <button type="button" className="btn btn-secondary" onClick={() => void w.resetBook()}>{t.settings.reset}</button>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
