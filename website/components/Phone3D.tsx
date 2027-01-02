"use client";

// The hero's phone, in 3D (CSS only): the app's new dark look playing a short scripted moment.
// The owner switches replies to Hinglish, types two entries (each becomes a paper slip, Confirm,
// saved) and asks for a reminder. Every reply is the app's own for these words.
// It isn't interactive (visitors try the app in the section below). The script can be paused
// (WCAG 2.2.2); with reduced motion it shows the finished chat, still and upright-ish.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { site, type Lang, type Site } from "@/lib/strings";

import { isTotal, Rich } from "./Rich";

// the app's own icons (lucide), as plain paths
const ICON = {
  chat: "M22 17a2 2 0 0 1-2 2H6.828a2 2 0 0 0-1.414.586l-2.202 2.202A.71.71 0 0 1 2 21.286V5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2z",
  today: "M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8 M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  records: "M12 5v16 M20.001 19A2 2 0 0 0 22 17V5a2 2 0 0 0-1.999-2L16 3.002A5 5 0 0 0 12 5a5 5 0 0 0-4-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 1.999 2H8a5 5 0 0 1 4 2 5 5 0 0 1 4-2z",
  insights: "M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5 M9 18h6 M10 22h4",
  settings: "M10 5H3 M12 19H3 M14 3v4 M16 17v4 M21 12h-9 M21 19h-5 M21 5h-7 M8 10v4 M8 12H3",
  pen: "M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7 M18.375 2.625a1 1 0 0 1 3 3l-9.013 9.014a2 2 0 0 1-.853.505l-2.873.84a.5.5 0 0 1-.62-.62l.84-2.873a2 2 0 0 1 .506-.852z",
  wa: "M2.992 16.342a2 2 0 0 1 .094 1.167l-1.065 3.29a1 1 0 0 0 1.236 1.168l3.413-.998a2 2 0 0 1 1.099.092 10 10 0 1 0-4.777-4.719",
  clip: "m16 6-8.414 8.586a2 2 0 0 0 2.829 2.829l8.414-8.586a4 4 0 1 0-5.657-5.657l-8.379 8.551a6 6 0 1 0 8.485 8.485l8.379-8.551",
  mic: "M12 19v3 M19 10v2a7 7 0 0 1-14 0v-2 M12 2a3 3 0 0 1 3 3v7a3 3 0 0 1-6 0V5a3 3 0 0 1 3-3Z",
};
const Ico = ({ name }: { name: keyof typeof ICON }) => <svg className="app-ico" viewBox="0 0 24 24"><path d={ICON[name]} /></svg>;
const TABS = ["chat", "today", "records", "insights", "settings"] as const;

type P = Site["phone3d"];
type Step = P["script"][number];
type Bot = { kind: "slip" | "answer"; step: Step; state: "open" | "pressing" | "saved" };
type Msg = { kind: "user"; text: string } | { kind: "typing" } | { kind: "seed"; lines: string[] } | Bot;
type Frame = { msgs: Msg[]; typed: string; hinglish: boolean; tapLang: boolean; fade?: boolean; wait: number };

function frames(p: P): Frame[] {
  const out: Frame[] = [];
  // the morning's question is already answered, so the screen is never empty
  const seed: Msg[] = [{ kind: "user", text: p.seed.ask }, { kind: "seed", lines: p.seed.lines }];
  let msgs: Msg[] = seed;
  const add = (f: Partial<Frame> & { wait: number }) =>
    out.push({ msgs, typed: "", hinglish: p.replyHinglish, tapLang: false, ...f });
  out.push({ msgs: seed, typed: "", hinglish: false, tapLang: false, wait: 2400 });     // the board opens first
  if (p.replyHinglish) {
    out.push({ msgs: seed, typed: "", hinglish: false, tapLang: true, wait: 260 });    // the owner taps "Hinglish"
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
  add({ fade: true, wait: 420 });      // the finished chat fades out before it starts again
  return out;
}

export function Phone3D({ lang = "hi" }: { lang?: Lang }) {
  const p = site(lang).phone3d;
  const all = useRef(frames(p));
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const [still, setStill] = useState(false);
  const [away, setAway] = useState(false);          // scrolled out of sight: rest, to save the battery
  const stage = useRef<HTMLDivElement>(null);
  const phone = useRef<HTMLDivElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const was = useRef(0);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const set = () => { setStill(mq.matches); if (mq.matches) setI(all.current.length - 2); };
    set();
    mq.addEventListener("change", set);
    return () => mq.removeEventListener("change", set);
  }, []);

  useEffect(() => {
    if (paused || still || away) return;
    const id = window.setTimeout(() => setI((n) => (n + 1) % all.current.length), all.current[i].wait);
    return () => window.clearTimeout(id);
  }, [i, paused, still, away]);

  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const io = new IntersectionObserver((es) => setAway(!es[es.length - 1].isIntersecting));
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const f = all.current[i];
  // keep the newest message in view, like the app does: the chat slides up to make room, it doesn't jump
  useLayoutEffect(() => {
    const el = log.current, inner = el?.firstElementChild;
    if (!el || !inner) return;
    el.scrollTop = el.scrollHeight;
    const by = el.scrollTop - was.current;
    was.current = el.scrollTop;
    if (by && !still && !f.fade && i > 0) {
      inner.animate([{ transform: `translateY(${by}px)` }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.2,.7,.1,1)" });
    }
  }, [f.msgs]); // eslint-disable-line react-hooks/exhaustive-deps

  // a gentle tilt toward the pointer, only while it is over the hero, never more than a few degrees.
  // (Measuring against a phone that has scrolled off screen gave huge angles that stuck on return.)
  useEffect(() => {
    const el = phone.current;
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

  // typing redraws only the box it types in: the chat above is rebuilt when a message arrives, not per letter
  const thread = useMemo(() => f.msgs.map((m, k) => m.kind === "user" ? <p key={k} className="app-me">{m.text}</p>
        : m.kind === "typing" ? <p key={k} className="app-typing"><span /><span /><span /></p>
        : m.kind === "seed" ? <div key={k} className="app-answer"><Rich lines={m.lines} /></div>
        : m.kind === "slip" && m.step.kind === "slip" ? <AppSlip key={k} s={m.step} state={m.state} p={p} />
        : m.step.kind === "answer" ? (
          <div key={k} className="app-answer">
            <Rich lines={m.step.lines.slice(0, 1)} />
            <div className="app-draft"><Rich lines={m.step.lines.slice(1)} /></div>
            <div className="app-actions">
              <span className="app-wa"><Ico name="wa" />{m.step.actions[0]}</span><span className="app-quiet">{m.step.actions[1]}</span>
            </div>
          </div>
        ) : null), [f.msgs, p]);

  return (
    <div className="p3d-stage" ref={stage}>
      <div className="p3d-turn">
      <div className="p3d" ref={phone} role="img" aria-label={p.label}>
        <div className="p3d-edge" aria-hidden="true">{[2, 4, 6, 8].map((k) => <span key={k} style={{ "--k": k } as React.CSSProperties} />)}</div>
        <div className="p3d-btn p3d-btn-a" aria-hidden="true" /><div className="p3d-btn p3d-btn-b" aria-hidden="true" />
        <div className="p3d-face" aria-hidden="true">
          <div className="p3d-screen">
            <div className="app-status"><span>{p.time}</span><span className="app-island" /><span className="app-signal"><i /><i /><i /><b /></span></div>
            <div className="app-top">
              <span className="app-burger"><i /><i /><i /></span>
              <span className="app-title">{p.screen}</span>
              <span className="app-lang">
                <span className={`app-pill${f.hinglish ? "" : " is-on"}`}>{p.english}</span>
                <span className={`app-pill${f.hinglish ? " is-on" : ""}${f.tapLang ? " is-tap" : ""}`}>{p.hinglish}</span>
              </span>
              <Ico name="pen" />
            </div>
            <div className={`app-thread${f.fade ? " is-fading" : ""}`} ref={log}>
              <div className="app-thread-in">{thread}</div>
            </div>
            <div className="app-composer">
              <div className="app-box">
                <Ico name="clip" />
                <span className={`app-input${f.typed ? " has-text" : ""}`}>{f.typed || p.placeholder}{f.typed && <i className="app-caret" />}</span>
                <Ico name="mic" />
                <span className={`app-send${f.typed ? " is-ready" : ""}`}><svg viewBox="0 0 24 24"><path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" /></svg></span>
              </div>
            </div>
            <div className="app-tabs">
              {TABS.map((k, n) => (
                <span key={k} className={n === 0 ? "is-on" : undefined}><i><Ico name={k} />{k === "records" && <b>{p.lowCount}</b>}</i>{p.tabs[n]}</span>
              ))}
            </div>
          </div>
          <div className="p3d-glare" />
        </div>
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
      <dl>{s.rows.map(([k, v]) => <div key={k} className={isTotal(v) ? "is-total" : undefined}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {state === "saved" ? <div className="app-saved"><p className="saved-note">{p.savedLine}</p><span className="app-link">{p.wrong}</span></div> : (
        <>
          <p className="app-slip-check">{p.check} <span className="app-link">{p.change}</span></p>
          <div className="app-slip-actions">
            <span className={`app-confirm${state === "pressing" ? " is-pressed" : ""}`}>{p.confirm}</span>
            <span className="app-cancel">{p.cancel}</span>
          </div>
        </>
      )}
    </div>
  );
}
