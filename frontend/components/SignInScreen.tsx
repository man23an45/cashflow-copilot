"use client";

// Sign in to the shop's book with the same Supabase account the website creates.
// Email one-time code first (no per-message cost); Google when it is configured;
// phone OTP once an Indian SMS provider with a DLT template is set up.
// What the person typed is never cleared on an error.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { t } from "@/lib/strings/en";
import { SITE_URL, accountsEnabled, getSupabase, googleEnabled } from "@/lib/supabase";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function friendly(e: unknown): string {
  if (typeof navigator !== "undefined" && !navigator.onLine) return t.auth.errors.offline;
  const msg = (e as { message?: string; status?: number })?.message?.toLowerCase() ?? "";
  const status = (e as { status?: number })?.status;
  if (status === 429 || msg.includes("rate") || msg.includes("too many")) return t.auth.errors.rate;
  if (msg.includes("expired") || msg.includes("invalid") || msg.includes("token")) return t.auth.errors.expired;
  if (e instanceof TypeError) return t.auth.errors.offline;
  return t.auth.errors.generic;
}

export function SignInScreen() {
  const router = useRouter();
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [resent, setResent] = useState(false);
  const codeRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if (step === "code") codeRef.current?.focus(); }, [step]);

  // already signed in (e.g. came back from Google): go straight to Today.
  // Coming from the website's sign-up, the session arrives in the URL fragment
  // (#cc_at=…&cc_rt=…; a fragment never reaches any server). It is stored by
  // Supabase, wiped from the address bar, and the person lands on Today.
  const [handoff, setHandoff] = useState(false);
  useEffect(() => {
    if (!accountsEnabled) return;
    const h = new URLSearchParams(window.location.hash.slice(1));
    const at = h.get("cc_at"), rt = h.get("cc_rt");
    if (at && rt) {
      setHandoff(true);
      window.history.replaceState(null, "", window.location.pathname);
      void getSupabase().auth.setSession({ access_token: at, refresh_token: rt }).then(({ error: err }) => {
        if (err) { setHandoff(false); setError(t.auth.errors.expired); return; }
        router.replace("/");
      });
      return;
    }
    void getSupabase().auth.getSession().then(({ data }) => { if (data.session) router.replace("/"); });
  }, [router]);

  if (!accountsEnabled) {
    return (
      <main className="signin" aria-labelledby="signin-h">
        <div className="signin-sheet">
          <p className="signin-name brand-row"><span className="brand-coin" aria-hidden="true">₹</span>{t.app.name}</p>
          <h1 id="signin-h">{t.auth.title}</h1>
          <p className="secondary" role="status">{t.auth.notReady}</p>
          <Link href="/" className="btn btn-secondary">{t.auth.guest}</Link>
        </div>
      </main>
    );
  }

  if (handoff) {
    return (
      <main className="signin" aria-labelledby="signin-h">
        <div className="signin-sheet">
          <p className="signin-name brand-row"><span className="brand-coin" aria-hidden="true">₹</span>{t.app.name}</p>
          <h1 id="signin-h">{t.auth.opening}</h1>
          <p className="secondary" role="status">{t.auth.openingHelp}</p>
        </div>
      </main>
    );
  }

  async function sendCode(e?: FormEvent) {
    e?.preventDefault();
    if (!EMAIL.test(email.trim())) { setError(t.auth.errors.invalidEmail); return; }
    const again = step === "code";
    setBusy(true); setError(""); setResent(false);
    try {
      const { error: err } = await getSupabase().auth.signInWithOtp({ email: email.trim(), options: { shouldCreateUser: true } });
      if (err) throw err;
      setStep("code"); setResent(again);
    } catch (err) { setError(friendly(err)); }
    finally { setBusy(false); }
  }

  async function verify(e: FormEvent) {
    e.preventDefault();
    if (!/^\d{6,10}$/.test(code)) return;
    setBusy(true); setError("");
    try {
      const { error: err } = await getSupabase().auth.verifyOtp({ email: email.trim(), token: code, type: "email" });
      if (err) throw err;
      router.replace("/");          // the workspace picks up the session and opens the shop's book
    } catch (err) { setError(friendly(err)); setBusy(false); }
  }

  async function google() {
    setBusy(true); setError("");
    const { error: err } = await getSupabase().auth.signInWithOAuth({
      provider: "google", options: { redirectTo: `${window.location.origin}/signin` },
    });
    if (err) { setError(friendly(err)); setBusy(false); }
  }

  return (
    <main className="signin" aria-labelledby="signin-h">
      <div className="signin-sheet">
        <p className="signin-name brand-row"><span className="brand-coin" aria-hidden="true">₹</span>{t.app.name}</p>
        <h1 id="signin-h">{t.auth.title}</h1>
        <p className="secondary">{t.auth.line}</p>
        <hr className="signin-rule" />
        {error && <p className="status-error" role="alert" style={{ margin: 0 }}>{error}</p>}

        {step === "email" ? (
          <form className="field" onSubmit={sendCode} noValidate>
            <label htmlFor="email">{t.auth.email}</label>
            <input id="email" type="email" inputMode="email" autoComplete="email" value={email}
                   aria-describedby="email-help" onChange={(e) => setEmail(e.target.value)} />
            <span id="email-help" className="meta">{t.auth.emailHelp}</span>
            <span className="meta agree">{t.auth.agreeA}<Link href="/terms">{t.auth.terms}</Link>{t.auth.agreeB}<Link href="/privacy">{t.auth.privacy}</Link>.</span>
            <button type="submit" className="btn btn-primary" disabled={busy || !email.trim()}>
              {busy ? t.auth.sending : t.auth.sendCode}
            </button>
          </form>
        ) : (
          <form className="field" onSubmit={verify}>
            <label htmlFor="code">{t.auth.code}</label>
            <input id="code" ref={codeRef} type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={10} value={code}
                   aria-describedby="code-help" onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            <span id="code-help" className="meta">{t.auth.codeHelp(email.trim())}</span>
            <span className="meta" role="status">{resent ? t.auth.resent : ""}</span>
            <button type="submit" className="btn btn-primary" disabled={busy || !/^\d{6,10}$/.test(code)}>
              {busy ? t.auth.verifying : t.auth.verify}
            </button>
            <div className="field-row">
              <button type="button" className="btn-link" disabled={busy} onClick={() => void sendCode()}>{t.auth.resend}</button>
              <button type="button" className="btn-link" disabled={busy} onClick={() => { setStep("email"); setCode(""); setError(""); }}>
                {t.auth.changeEmail}
              </button>
            </div>
          </form>
        )}

        {googleEnabled && step === "email" && (
          <>
            <p className="meta" style={{ margin: 0, textAlign: "center" }}>{t.auth.or}</p>
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void google()}>{t.auth.google}</button>
          </>
        )}

        {SITE_URL && (
          <p className="meta" style={{ margin: 0 }}>{t.auth.newHere} <a href={`${SITE_URL.replace(/\/$/, "")}/register`}>{t.auth.signUp}</a></p>
        )}
        <Link href="/" className="btn-link">{t.auth.guest}</Link>
      </div>
    </main>
  );
}
