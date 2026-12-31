"use client";
import { t } from "@/lib/strings/en";

// Opens the phone's share sheet (WhatsApp, SMS, email…) with a reminder draft.
// The owner picks the app and presses send there; Cashflow Copilot never sends
// anything itself. Shown only where the browser supports sharing.
import { Share2 } from "lucide-react";
import { useEffect, useState } from "react";

export function ShareButton({ text, label = t.common.share }: { text: string; label?: string }) {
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
      setStatus((e as Error).name === "AbortError" ? "" : t.common.shareFailed);
    }
  }

  return (
    <>
      <button type="button" className="btn btn-quiet btn-sm" onClick={() => void share()}><Share2 aria-hidden="true" />{label}</button>
      <span className="sr-only" aria-live="polite">{status}</span>
      {status && <span className="meta" aria-hidden="true">{status}</span>}
    </>
  );
}
