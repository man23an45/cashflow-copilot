"use client";

// The hero's phone, in 3D (CSS only): the app's new dark look playing a short scripted moment.
// The owner switches replies to Hinglish, types two entries (each becomes a paper slip, Confirm,
// saved) and asks for a reminder. Every reply is the app's own for these words.
// It isn't interactive (visitors try the app in the section below). The script can be paused
// (WCAG 2.2.2); with reduced motion it shows the finished chat, still and upright-ish.
import { useEffect, useRef, useState } from "react";

import { site, type Lang, type Site } from "@/lib/strings";

import { Rich } from "./Rich";

type P = Site["phone3d"];
type Step = P["script"][number];
type Bot = { kind: "slip" | "answer"; step: Step; state: "open" | "pressing" | "saved" };
type Msg = { kind: "user"; text: string } | { kind: "typing" } | Bot;
type Frame = { msgs: Msg[]; typed: string; hinglish: boolean; tapLang: boolean; wait: number };

function frames(p: P): Frame[] {
  const out: Frame[] = [];
  let msgs: Msg[] = [];
  const add = (f: Partial<Frame> & { wait: number }) =>
    out.push({ msgs, typed: "", hinglish: p.replyHinglish, tapLang: false, ...f });
  out.push({ msgs: [], typed: "", hinglish: false, tapLang: false, wait: 900 });
  if (p.replyHinglish) {
    out.push({ msgs: [], typed: "", hinglish: false, tapLang: true, wait: 260 });    // the owner taps "Hinglish"
    add({ wait: 500 });
  }
  for (const s of p.script) {
    for (let n = 2; n <= s.ask.length; n += 2) add({ typed: s.ask.slice(0, n), wait: 42 });
    add({ typed: s.ask, wait: 380 });
    msgs = [...msgs, { kind: "user", text: s.ask }];
    add({ wait: 260 });
    add({ msgs: [...msgs, { kind: "typing" }], wait: 700 });
    if (s.kind === "slip") {
      add({ msgs: [...msgs, { kind: "slip", step: s, state: "open" }], wait: 1700 });
      add({ msgs: [...msgs, { kind: "slip", step: s, state: "pressing" }], wait: 420 });
      msgs = [...msgs, { kind: "slip", step: s, state: "saved" }];
      add({ wait: 1500 });
    } else {
      msgs = [...msgs, { kind: "answer", step: s, state: "open" }];
      add({ wait: 4200 });
    }
  }
  add({ wait: 1600 });
  return out;
}

export function Phone3D({ lang = "hi" }: { lang?: Lang }) {
  const p = site(lang).phone3d;
  const all = useRef(frames(p));
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const [still, setStill] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const set = () => { setStill(mq.matches); if (mq.matches) setI(all.current.length - 1); };
    set();
    mq.addEventListener("change", set);
    return () => mq.removeEventListener("change", set);
  }, []);

  useEffect(() => {
    if (paused || still) return;
    const id = window.setTimeout(() => setI((n) => (n + 1) % all.current.length), all.current[i].wait);
    return () => window.clearTimeout(id);
  }, [i, paused, still]);

  // keep the newest message in view, like the app does
  useEffect(() => { const el = log.current; if (el) el.scrollTop = el.scrollHeight; }, [i]);

  // a gentle tilt toward the pointer, only while it is over the hero, never more than a few degrees.
  // (Measuring against a phone that has scrolled off screen gave huge angles that stuck on return.)
  useEffect(() => {
    const el = stage.current;
    const hero = el?.closest<HTMLElement>(".hero");
    if (!el || !hero || still || !window.matchMedia("(pointer: fine)").matches) return;
    let raf = 0;
    const clamp = (v: number) => Math.max(-0.5, Math.min(0.5, v));
    const set = (tx: number, ty: number) => {
      el.style.setProperty("--tx", `${tx.toFixed(2)}deg`);
      el.style.setProperty("--ty", `${ty.toFixed(2)}deg`);
    };
    const move = (e: PointerEvent) => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const r = el.getBoundingClientRect();
        const x = clamp((e.clientX - (r.left + r.width / 2)) / window.innerWidth);
        const y = clamp((e.clientY - (r.top + r.height / 2)) / window.innerHeight);
        set(x * 10, -y * 6);
      });
    };
    const reset = () => { cancelAnimationFrame(raf); set(0, 0); };
    hero.addEventListener("pointermove", move, { passive: true });
    hero.addEventListener("pointerleave", reset);
    window.addEventListener("scroll", reset, { passive: true });
    return () => {
      hero.removeEventListener("pointermove", move); hero.removeEventListener("pointerleave", reset);
      window.removeEventListener("scroll", reset); cancelAnimationFrame(raf);
    };
  }, [still]);

  const f = all.current[i];
  return (
    <div className="p3d-stage" ref={stage}>
      <div className="p3d" role="img" aria-label={p.label}>
        <div className="p3d-edge" aria-hidden="true">{[1, 2, 3, 4, 5, 6, 7, 8].map((k) => <span key={k} style={{ "--k": k } as React.CSSProperties} />)}</div>
        <div className="p3d-btn p3d-btn-a" aria-hidden="true" /><div className="p3d-btn p3d-btn-b" aria-hidden="true" />
        <div className="p3d-face" aria-hidden="true">
          <div className="p3d-screen">
            <div className="app-status"><span>{p.time}</span><span className="app-island" /><span className="app-signal"><i /><i /><i /><b /></span></div>
            <div className="app-top">
              <span className="app-burger"><i /><i /><i /></span>
              <span className="app-title">{p.screen}</span>
              <span className="app-records">{p.records}<em> · {p.low}</em></span>
            </div>
            <div className="app-bar">
              <span className="app-bar-label">{p.langLabel}</span>
              <span className={`app-pill${f.hinglish ? "" : " is-on"}`}>{p.english}</span>
              <span className={`app-pill${f.hinglish ? " is-on" : ""}${f.tapLang ? " is-tap" : ""}`}>{p.hinglish}</span>
              <span className="app-new">{p.newChat}</span>
            </div>
            <div className="app-thread" ref={log}>
              {f.msgs.map((m, k) => m.kind === "user" ? <p key={k} className="app-me">{m.text}</p>
                : m.kind === "typing" ? <p key={k} className="app-typing"><span /><span /><span /></p>
                : m.kind === "slip" && m.step.kind === "slip" ? <AppSlip key={k} s={m.step} state={m.state} p={p} />
                : m.step.kind === "answer" ? (
                  <div key={k} className="app-answer">
                    <Rich lines={m.step.lines} />
                    <div className="app-actions">
                      <span className="app-wa">{m.step.actions[0]}</span><span className="app-quiet">{m.step.actions[1]}</span>
                    </div>
                  </div>
                ) : null)}
            </div>
            <div className="app-composer">
              <span className="app-attach">{p.statement}</span>
              <span className={`app-input${f.typed ? " has-text" : ""}`}>{f.typed || p.placeholder}{f.typed && <i className="app-caret" />}</span>
              <span className={`app-send${f.typed ? " is-ready" : ""}`}>{p.send}</span>
            </div>
          </div>
          <div className="p3d-glare" />
        </div>
      </div>
      <div className="p3d-ground" aria-hidden="true" />
      {!still && (
        <button type="button" className="p3d-pause" onClick={() => setPaused((x) => !x)} aria-pressed={paused}
                aria-label={paused ? p.play : p.pause}>
          <span aria-hidden="true">{paused ? "▶" : "❚❚"}</span>
        </button>
      )}
    </div>
  );
}

function AppSlip({ s, state, p }: { s: Extract<Step, { kind: "slip" }>; state: Bot["state"]; p: P }) {
  return (
    <div className={`app-slip is-${state}`}>
      <div className="app-slip-head"><b>{s.title}</b>{state !== "saved" && <span>{p.open}</span>}</div>
      <dl>{s.rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {state === "saved" ? <p className="saved-note">{p.savedLine}</p> : (
        <>
          <p className="app-slip-check">{p.check}</p>
          <div className="app-slip-actions">
            <span className={`app-confirm${state === "pressing" ? " is-pressed" : ""}`}>{p.confirm}</span>
            <span className="app-cancel">{p.cancel}</span>
          </div>
        </>
      )}
    </div>
  );
}
