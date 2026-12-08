"use client";

// Sign-in design (phone + OTP, Google), shipped behind NEXT_PUBLIC_AUTH_ENABLED.
// It opens like the shop's book: paper, ink, one ruled line. Nothing here talks
// to a backend yet; the buttons say so instead of pretending to work.
import Link from "next/link";
import { useState } from "react";

import { t } from "@/lib/strings/en";

export function SignInScreen() {
  const [phone, setPhone] = useState("");
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");

  return (
    <main className="signin" aria-labelledby="signin-h">
      <div className="signin-sheet">
        <p className="signin-name">{t.app.name}</p>
        <h1 id="signin-h">{t.auth.title}</h1>
        <p className="secondary">{t.auth.line}</p>
        <hr className="signin-rule" />
        {step === "phone" ? (
          <form className="field" onSubmit={(e) => { e.preventDefault(); setMsg(t.auth.notReady); }}>
            <label htmlFor="phone">{t.auth.phone}</label>
            <input id="phone" type="tel" inputMode="tel" autoComplete="tel" value={phone} placeholder="+91"
                   aria-describedby="phone-help" onChange={(e) => setPhone(e.target.value)} />
            <span id="phone-help" className="meta">{t.auth.phoneHelp}</span>
            <button type="submit" className="btn btn-primary" disabled={phone.replace(/\D/g, "").length < 10}>{t.auth.sendCode}</button>
          </form>
        ) : (
          <form className="field" onSubmit={(e) => { e.preventDefault(); setMsg(t.auth.notReady); }}>
            <label htmlFor="code">{t.auth.code}</label>
            <input id="code" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
                   onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            <button type="submit" className="btn btn-primary" disabled={code.length !== 6}>{t.auth.verify}</button>
            <button type="button" className="btn-link" onClick={() => setStep("phone")}>{t.auth.phone}</button>
          </form>
        )}
        <button type="button" className="btn btn-secondary" onClick={() => setMsg(t.auth.notReady)}>{t.auth.google}</button>
        <p className="meta" role="status">{msg}</p>
        <Link href="/" className="btn-link">{t.auth.guest}</Link>
      </div>
    </main>
  );
}
