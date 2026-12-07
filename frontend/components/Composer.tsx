"use client";

// Message composer: multiline, grows with text, Enter sends, Shift+Enter adds a line.
// It stays editable while an answer is on its way, so the user can draft the next
// question; only Send is disabled.
import { useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";

type Props = {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  busy: boolean;
  disabled?: boolean;
};

export function Composer({ value, onChange, onSubmit, busy, disabled }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Browsers with CSS field-sizing grow the box natively; others get this fallback.
  useEffect(() => {
    const el = ref.current;
    if (!el || CSS.supports?.("field-sizing", "content")) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 192)}px`;
  }, [value]);

  const canSend = !!value.trim() && !busy && !disabled;

  function submit(e?: FormEvent) {
    e?.preventDefault();
    if (canSend) onSubmit();
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <form className="composer" onSubmit={submit} aria-label="Ask Cashflow Copilot">
      <div className="composer-inner">
        <div className="composer-row">
          <label htmlFor="question" className="sr-only">Your question</label>
          <textarea
            id="question"
            ref={ref}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Ask, or record an entry…"
            aria-describedby="composer-hint"
            enterKeyHint="send"
            autoCapitalize="sentences"
            disabled={disabled}
          />
          <button type="submit" className="btn btn-primary" disabled={!canSend}>
            {busy ? "Sending…" : "Send"}
          </button>
        </div>
        <p id="composer-hint" className="composer-hint meta">
          Enter to send · Shift + Enter for a new line
        </p>
      </div>
    </form>
  );
}
