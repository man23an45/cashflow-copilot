"use client";

// Pilot sign-up: just an account (email + one-time code). Then the session is
// handed to the app in the URL fragment (#cc_at=…&cc_rt=…; a fragment never
// reaches a server), and the app asks for the shop's name. While accounts are
// switched off, this says so plainly and points to the demo shop instead.
import { useEffect, useRef, useState, type FormEvent } from "react";

import { APP_URL } from "@/lib/config";
import { site, type Lang, type Site } from "@/lib/strings";
import { Brace } from "@/components/Brace";
import { supabaseConfigured } from "@/lib/supabase-config";

// the account library is only fetched when someone really signs up, not with the page
const supabase = () => import("@/lib/supabase").then((m) => m.getSupabase());

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function friendly(e: unknown, j: Site["join"], step: "email" | "code"): string {
  if (typeof navigator !== "undefined" && !navigator.onLine) return j.errors.offline;
  const msg = (e as { message?: string })?.message?.toLowerCase() ?? "";
  const status = (e as { status?: number })?.status;
  if (status === 429 || msg.includes("rate") || msg.includes("too many")) return j.errors.rate;
  if (step === "email") return msg.includes("email") && (msg.includes("invalid") || msg.includes("validate")) ? j.errors.email : j.errors.generic;
  if (msg.includes("expired") || msg.includes("invalid") || msg.includes("token")) return j.errors.expired;
  return j.errors.generic;
}

export function JoinPilot({ standalone = false, lang = "hi" }: { standalone?: boolean; lang?: Lang }) {
  const en = site(lang);
  const j = en.join;
  const [step, setStep] = useState<"email" | "code" | "done">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);          // "a new code is on its way", after a resend
  const [wait, setWait] = useState(0);              // seconds until another code can be asked for
  const codeRef = useRef<HTMLInputElement>(null);
  const Heading = standalone ? "h1" : "h2", CardHeading = standalone ? "h2" : "h3";
  useEffect(() => { if (step === "code") codeRef.current?.focus(); }, [step]);
  useEffect(() => {
    if (wait <= 0) return;
    const id = window.setTimeout(() => setWait((n) => n - 1), 1000);
    return () => window.clearTimeout(id);
  }, [wait]);

  async function sendCode(e?: FormEvent) {
    e?.preventDefault();
    if (!EMAIL.test(email.trim())) { setError(j.errors.email); return; }
    const again = step === "code";
    setBusy(true); setError(""); setSent(false);
    try {
      const { error: err } = await (await supabase()).auth.signInWithOtp({ email: email.trim(), options: { shouldCreateUser: true } });
      if (err) throw err;
      setStep("code"); setCode(""); setSent(again); setWait(60);
    } catch (err) { setError(friendly(err, j, "email")); } finally { setBusy(false); }
  }

  async function verify(e: FormEvent) {
    e.preventDefault();
    if (!/^\d{6,10}$/.test(code.trim())) { setError(j.errors.code); return; }
    setBusy(true); setError("");
    try {
      const { data, error: err } = await (await supabase()).auth.verifyOtp({ email: email.trim(), token: code.trim(), type: "email" });
      if (err || !data.session) throw err ?? new Error("invalid");
      setStep("done");
      if (APP_URL) {
        const f = new URLSearchParams({ cc_at: data.session.access_token, cc_rt: data.session.refresh_token });
        window.location.assign(`${APP_URL.replace(/\/$/, "")}/signin#${f.toString()}`);
      }
    } catch (err) { setError(friendly(err, j, "code")); } finally { setBusy(false); }
  }

  return (
    <section id="join" className="band join-band" aria-labelledby="join-title">
      {/* the shop's shutter: only Motion.tsx ever lowers it, so without motion the form is simply there */}
      {!standalone && <div className="shutter" aria-hidden="true"><p className="shutter-sign">{j.shutter}</p></div>}
      <div className="wrap join-grid">
        <div>
          {!standalone && <Brace>{en.eyebrows.join}</Brace>}
          <Heading id="join-title" className="h-lg">{j.title}</Heading>
          <p className="lede">{j.lede}</p>
          <ul className="join-points">{j.points.map((p) => <li key={p}>{p}</li>)}</ul>
        </div>
        <div className="join-card">
          {!supabaseConfigured ? (
            <>
              <CardHeading className="join-card-title">{j.closedTitle}</CardHeading>
              <p role="status">{j.closed}</p>
              {APP_URL ? <a href={APP_URL} className="btn btn-solid btn-lg">{j.closedAction}</a> : null}
            </>
          ) : step === "email" ? (
            <form onSubmit={sendCode} noValidate>
              <label htmlFor="join-email" className="field-label">{j.emailLabel}</label>
              <input id="join-email" type="email" inputMode="email" autoComplete="email" value={email}
                     onChange={(e) => { setEmail(e.target.value); setError(""); }} aria-describedby="join-email-help join-error"
                     aria-invalid={Boolean(error)} />
              <p id="join-email-help" className="field-help">{j.emailHelp}</p>
              {APP_URL ? (
                <p className="field-help">{j.agreeA}<a href={`${APP_URL}/terms`}>{j.terms}</a>{j.agreeB}<a href={`${APP_URL}/privacy`}>{j.privacy}</a>{j.agreeC}.</p>
              ) : null}
              <button type="submit" className="btn btn-solid btn-lg btn-block" disabled={busy}>{busy ? j.sending : j.sendCode}</button>
            </form>
          ) : step === "code" ? (
            <form onSubmit={verify} noValidate>
              <label htmlFor="join-code" className="field-label">{j.codeLabel(email.trim())}</label>
              <input id="join-code" ref={codeRef} inputMode="numeric" autoComplete="one-time-code" maxLength={10} value={code}
                     onChange={(e) => { setCode(e.target.value.replace(/\D/g, "")); setError(""); }} aria-describedby="join-code-help join-error"
                     aria-invalid={Boolean(error)} className="code-input" />
              <p id="join-code-help" className="field-help">{j.codeHelp}</p>
              <button type="submit" className="btn btn-solid btn-lg btn-block" disabled={busy}>{busy ? j.verifying : j.verify}</button>
              <div className="join-alt">
                <button type="button" className="text-link" onClick={() => sendCode()} disabled={busy || wait > 0}>{wait > 0 ? j.resendIn(wait) : j.resend}</button>
                <button type="button" className="text-link" onClick={() => { setStep("email"); setError(""); }}>{j.changeEmail}</button>
              </div>
              <p className="field-help" role="status">{sent ? j.resent : ""}</p>
            </form>
          ) : (
            <p role="status" className="join-done">{APP_URL ? j.done : j.doneNoApp}</p>
          )}
          <p id="join-error" className="field-error" role={error ? "alert" : undefined}>{error}</p>
        </div>
      </div>
    </section>
  );
}
