"use client";

// "Where do you keep your books?" One book per shop: either this app is the main book, or the
// shop's other app stays the main book and this one only reads its reports (no entries saved here).
import { useEffect, useState } from "react";

import type { BooksMode, Software } from "@/lib/api";
import { appName, setupOf, SOFTWARE } from "@/lib/books";
import { useWorkspace } from "@/lib/workspace";

export function BooksSetup({ compact = false, onSaved, level = 3 }: { compact?: boolean; onSaved?: () => void; level?: 2 | 3 }) {
  const H = level === 2 ? "h2" : "h3";
  const w = useWorkspace();
  const current = setupOf(w.book);
  const [software, setSoftware] = useState<Software>(current.software);
  const [mode, setMode] = useState<BooksMode>(current.mode);
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [error, setError] = useState("");
  // the book arrives after the first paint: show the choice that is really saved, not the default
  useEffect(() => { setSoftware(current.software); setMode(current.mode); }, [current.software, current.mode]);
  const app = appName(software);
  const effectiveMode: BooksMode = software === "none" ? "copilot" : mode;
  const changed = software !== current.software || effectiveMode !== current.mode;

  if (!w.canChangeBooks) {
    return (
      <div className="field">
        <H className="books-h">Where the shop keeps its books</H>
        <p className="meta">{current.mode === "mirror"
          ? `Main book: ${appName(current.software)}. This app reads its reports; record sales and udhaar there.`
          : "Main book: this app."} Only the shop's owner can change this.</p>
      </div>
    );
  }

  async function save() {
    setState("saving"); setError("");
    try {
      if (changed) await w.setBooks({ software, mode: effectiveMode });
      setState("saved");
      onSaved?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save. Please try again.");
      setState("error");
    }
  }

  return (
    <form className="books-setup field" onSubmit={(e) => { e.preventDefault(); void save(); }} aria-labelledby="books-h">
      <H id="books-h" className="books-h">Where do you keep your books today?</H>
      {!compact && <p className="meta">So we never end up with two books that say different things.</p>}
      <fieldset className="field">
        <legend>App you use now</legend>
        <div className="choice-grid">
          {SOFTWARE.map((s) => (
            <label key={s.value} className="radio">
              <input type="radio" name="books-software" value={s.value} checked={software === s.value}
                     onChange={() => { setSoftware(s.value); setState("idle"); }} />
              {s.label}
            </label>
          ))}
        </div>
      </fieldset>
      {software !== "none" && (
        <fieldset className="field">
          <legend>Which one is your main book?</legend>
          <label className="radio">
            <input type="radio" name="books-mode" value="copilot" checked={mode === "copilot"}
                   onChange={() => { setMode("copilot"); setState("idle"); }} aria-describedby="mode-copilot" />
            <span>This app, from now on
              <span id="mode-copilot" className="sub">Move your old balances here once, then record at the counter here.
                {software === "tally" || software === "zoho" ? ` Download entries for ${app} for your CA.` : ""} Stop entering the same things in {app}.</span>
            </span>
          </label>
          <label className="radio">
            <input type="radio" name="books-mode" value="mirror" checked={mode === "mirror"}
                   onChange={() => { setMode("mirror"); setState("idle"); }} aria-describedby="mode-mirror" />
            <span>Keep {app} as my main book
              <span id="mode-mirror" className="sub">This app reads {app}'s reports for answers, reminders and forecasts.
                It won't save sales, udhaar or payments, so you record those only in {app} and share a fresh report every few days.</span>
            </span>
          </label>
        </fieldset>
      )}
      <div className="field-row">
        <button type="submit" className={`btn ${onSaved ? "btn-primary" : "btn-secondary"}`} disabled={(!changed && !onSaved) || state === "saving"} aria-busy={state === "saving"}>
          {state === "saving" ? "Saving…" : onSaved ? "Save and continue" : "Save"}
        </button>
        <span className="meta" role="status">{state === "saved" ? "Saved." : ""}</span>
      </div>
      {state === "error" && <p className="status-error" role="alert">{error}</p>}
    </form>
  );
}


// Asked once per device: until the owner answers (or the shop already has entries or chose software),
// the books question shows on the first screen they see, Chat or Today.
export const BOOKS_ASKED = "cashflow-copilot:books-asked";
export function booksAlreadyChosen(entryCount: number, software?: string): boolean {
  let asked = false;
  try { asked = localStorage.getItem(BOOKS_ASKED) === "1"; } catch { /* storage unavailable */ }
  return asked || entryCount > 0 || Boolean(software && software !== "none");
}
export function markBooksAsked() {
  try { localStorage.setItem(BOOKS_ASKED, "1"); } catch { /* storage unavailable */ }
}
