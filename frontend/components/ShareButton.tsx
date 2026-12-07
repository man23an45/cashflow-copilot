"use client";

// Opens the phone's share sheet (WhatsApp, SMS, email…) with a reminder draft.
// The owner picks the app and presses send there; Cashflow Copilot never sends
// anything itself. Shown only where the browser supports sharing.
import { useEffect, useState } from "react";

export function ShareButton({ text, label = "Share" }: { text: string; label?: string }) {
  const [supported, setSupported] = useState(false);
  const [status, setStatus] = useState("");
  useEffect(() => { setSupported(typeof navigator !== "undefined" && typeof navigator.share === "function"); }, []);
  if (!supported) return null;

  async function share() {
    try {
      await navigator.share({ text });
      setStatus("");
    } catch (e) {
      // AbortError = the owner closed the sheet; that's not a failure.
      setStatus((e as Error).name === "AbortError" ? "" : "Couldn't open sharing");
    }
  }

  return (
    <>
      <button type="button" className="btn btn-quiet" onClick={() => void share()}>{label}</button>
      <span className="sr-only" aria-live="polite">{status}</span>
      {status && <span className="meta" aria-hidden="true">{status}</span>}
    </>
  );
}
