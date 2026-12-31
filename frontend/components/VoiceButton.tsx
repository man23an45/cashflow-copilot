"use client";

// Speak instead of typing. Uses the browser's own speech recognition (Chrome, Edge,
// Safari on iPhone); where there is none, the button isn't shown. The words go into
// the message box for the owner to check, edit and send: nothing is sent on its own.
import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { t } from "@/lib/strings/en";

type Rec = {
  lang: string; interimResults: boolean; continuous: boolean; maxAlternatives: number;
  start: () => void; stop: () => void; abort: () => void;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};
type RecCtor = new () => Rec;

function getRec(): RecCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecCtor; webkitSpeechRecognition?: RecCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function VoiceButton({ lang, base, onText, disabled }: {
  lang: string; base: string; onText: (text: string) => void; disabled?: boolean;
}) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [status, setStatus] = useState("");
  const rec = useRef<Rec | null>(null);
  const start = useRef("");

  useEffect(() => { setSupported(getRec() !== null); return () => rec.current?.abort(); }, []);
  if (!supported) return null;

  function toggle() {
    if (listening) { rec.current?.stop(); return; }
    const Ctor = getRec();
    if (!Ctor) return;
    const r = new Ctor();
    r.lang = lang; r.interimResults = true; r.continuous = false; r.maxAlternatives = 1;
    start.current = base.trim() ? `${base.trim()} ` : "";
    r.onresult = (e) => {
      let said = "";
      for (let i = 0; i < e.results.length; i++) said += e.results[i][0].transcript;
      onText(start.current + said.trim());
    };
    r.onerror = (e) => {
      setStatus(e.error === "not-allowed" || e.error === "service-not-allowed" ? t.voice.denied
        : e.error === "no-speech" ? t.voice.noSpeech : e.error === "network" ? t.voice.offline : t.voice.failed);
    };
    r.onend = () => { setListening(false); rec.current = null; };
    rec.current = r;
    setStatus("");
    try { r.start(); setListening(true); } catch { setStatus(t.voice.failed); }
  }

  return (
    <>
      <button type="button" className={`round-btn mic${listening ? " is-listening" : ""}`} onClick={toggle}
              disabled={disabled} aria-pressed={listening} aria-label={listening ? t.voice.stop : t.voice.start}
              title={listening ? t.voice.stop : t.voice.start}>
        {listening ? <Square aria-hidden="true" /> : <Mic aria-hidden="true" />}
      </button>
      <span className="sr-only" aria-live="polite">{listening ? t.voice.listening : status}</span>
      {(listening || status) && <span className="voice-status meta" aria-hidden="true">{listening ? t.voice.listening : status}</span>}
    </>
  );
}
