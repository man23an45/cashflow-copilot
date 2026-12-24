"use client";

import { useState, type FormEvent } from "react";
import { sendFeedback } from "@/lib/api";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

/** Settings: a plain "tell us" box for the pilot review (#44). Signed-in shops only. */
export function FeedbackBox() {
  const w = useWorkspace();
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  if (w.account.status !== "signed") return null;

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    setState("sending");
    try {
      await sendFeedback(text.trim());
      setText("");
      setState("sent");
    } catch {
      setState("error");
    }
  }

  return (
    <form className="field" onSubmit={send} aria-labelledby="fb-h">
      <span id="fb-h" style={{ fontWeight: "var(--weight-strong)" }}>{t.settings.feedback.title}</span>
      <label htmlFor="fb-text" className="meta">{t.settings.feedback.help}</label>
      <textarea id="fb-text" rows={3} maxLength={2000} value={text}
                onChange={(e) => { setText(e.target.value); if (state !== "sending") setState("idle"); }} />
      <div className="field-row">
        <button type="submit" className="btn btn-secondary" disabled={state === "sending" || !text.trim()}>
          {state === "sending" ? t.settings.feedback.sending : t.settings.feedback.send}
        </button>
      </div>
      {state === "sent" && <p className="meta" role="status">{t.settings.feedback.sent}</p>}
      {state === "error" && <p className="status-error" role="alert">{t.settings.feedback.error}</p>}
    </form>
  );
}
