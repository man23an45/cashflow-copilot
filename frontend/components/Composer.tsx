"use client";

// Message composer: multiline, grows with text, Enter sends, Shift+Enter adds a line.
// It stays editable while an answer is on its way, so the user can draft the next
// question; only Send is disabled. The statement upload (CSV) sits beside it.
import { ArrowUp, Loader2, Paperclip } from "lucide-react";
import { useEffect, useMemo, useRef, ViewTransition, type FormEvent, type KeyboardEvent } from "react";

import { nameHints } from "@/lib/nameHints";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

import { VoiceButton } from "./VoiceButton";

type Props = {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  busy: boolean;
  disabled?: boolean;
  onFiles?: (files: FileList | null) => void;
  uploading?: boolean;
  focusKey?: number;          // bump to move focus into the composer
  id?: string;
  rows?: number;
  placeholder?: string;
  hint?: string;
};

export function Composer({ value, onChange, onSubmit, busy, disabled, onFiles, uploading, focusKey, id = "question", rows = 1, placeholder, hint }: Props) {
  const { settings, markVoice, book } = useWorkspace();
  const voiceLang = settings.voiceLang ?? "en-IN";
  const ref = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  // Browsers with CSS field-sizing grow the box natively; others get this fallback.
  useEffect(() => {
    const el = ref.current;
    if (!el || CSS.supports?.("field-sizing", "content")) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 192)}px`;
  }, [value]);

  useEffect(() => {
    if (!focusKey) return;
    const el = ref.current;
    if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
  }, [focusKey]);

  const over = value.trim().length - 2000;                  // the server's limit: said, never cut off silently
  const canSend = !!value.trim() && over <= 0 && !busy && !disabled;

  const hints = useMemo(() => nameHints(value, book), [value, book]);
  function pickName(name: string) {
    onChange(`${value.slice(0, hints.at)}${name} `);
    requestAnimationFrame(() => { const el = ref.current; if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } });
  }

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
    <ViewTransition name="composer" share="morph" default="none">
      <form className="composer" onSubmit={submit} aria-label={t.composer.form}>
        <div className="composer-inner">
          {/* the shop's own names while one is being typed; the keyboard stays up */}
          {hints.names.length > 0 && (
            <div className="name-hints" role="group" aria-label={t.composer.names}>
              {hints.names.map((n) => <button key={n} type="button" className="btn btn-secondary btn-sm" onPointerDown={(e) => e.preventDefault()} onClick={() => pickName(n)}>{n}</button>)}
            </div>
          )}
          {/* one rounded box: attach on the left, the message in the middle, voice and send on the right */}
          <div className="composer-row composer-box">
            {onFiles && (
              <label className={`round-btn attach${uploading ? " busy" : ""}`} aria-busy={uploading}
                     title={uploading ? t.composer.importing : t.composer.attachLabel}>
                <input ref={fileRef} type="file" accept=".csv,.xlsx,.pdf,text/csv,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" multiple className="sr-only"
                       disabled={uploading} aria-label={t.composer.attachLabel}
                       onChange={(e) => { onFiles(e.target.files); if (fileRef.current) fileRef.current.value = ""; }} />
                {uploading ? <Loader2 aria-hidden="true" className="spin" /> : <Paperclip aria-hidden="true" />}
                <span className="label sr-only">{uploading ? t.composer.importing : t.composer.attach}</span>
              </label>
            )}
            <label htmlFor={id} className="sr-only">{t.composer.label}</label>
            <textarea
              id={id}
              ref={ref}
              rows={rows}
              value={value}
              aria-invalid={over > 0 || undefined}
              onChange={(e) => onChange(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={placeholder ?? t.composer.placeholder}
              aria-describedby={`${id}-hint`}
              enterKeyHint="send"
              autoCapitalize="sentences"
              disabled={disabled}
            />
            <VoiceButton lang={voiceLang} base={value} onText={(said) => { markVoice(); onChange(said); }} disabled={disabled || busy} />
            <button type="submit" className="round-btn send" disabled={!canSend} title={t.composer.send}>
              {busy ? <Loader2 aria-hidden="true" className="spin" /> : <ArrowUp aria-hidden="true" />}
              <span className="sr-only">{busy ? t.composer.sending : t.composer.send}</span>
            </button>
          </div>
          {over > 0 ? <p id={`${id}-hint`} className="status-error meta" role="alert">{t.composer.tooLong(over)}</p>
            : <p id={`${id}-hint`} className="composer-hint meta">{hint ?? t.composer.hint}</p>}
        </div>
      </form>
    </ViewTransition>
  );
}
