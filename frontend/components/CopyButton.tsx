"use client";
import { t } from "@/lib/strings/en";

// Copies plain text and confirms with a visible (and announced) "Copied".
import { Check, Copy } from "lucide-react";
import { useState } from "react";

export function CopyButton({ text, label = t.common.copy, copied = t.common.copied, failed = t.common.copyFailed }: {
  text: string; label?: string; copied?: string; failed?: string;
}) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      // fallback for browsers that block the async clipboard API
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      setState(ok ? "copied" : "failed");
    }
    setTimeout(() => setState("idle"), 2000);
  }

  return (
    <button type="button" className="btn btn-quiet btn-sm" onClick={() => void copy()}>
      {state === "copied" ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
      <span aria-live="polite">
        {state === "copied" ? copied : state === "failed" ? failed : label}
      </span>
    </button>
  );
}

/** Message text without Markdown markers, for copying. */
export function plainText(md: string): string {
  return md.replace(/\*\*([^*]+)\*\*/g, "$1").replace(/^[-*•]\s+/gm, "• ").trim();
}
