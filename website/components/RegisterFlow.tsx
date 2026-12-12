"use client";

// Registration and onboarding, saved to Supabase under row-level security.
// Sign-in is by email one-time code for now; phone sign-in comes back later.
// Each step writes only the signed-in owner's rows. Nothing is shown as saved
// until Supabase confirms the write.
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";
import { getSupabase } from "@/lib/supabase";

const t = en.flow;
type Step = "account" | "code" | "business" | "financial" | "done";
const STEP_NUMBER: Record<Step, number> = { account: 1, code: 1, business: 2, financial: 3, done: 3 };

const REVENUE = ["Under ₹1 lakh", "₹1 to 5 lakh", "₹5 to 20 lakh", "Over ₹20 lakh"];
const DELAY = ["Paid on delivery", "Within 15 days", "15 to 45 days", "More than 45 days"];
const RECORDS = ["Notebook or khata", "Phone or spreadsheet", "Accounting software", "Nothing written down yet"];
const TYPES = ["Sole proprietor", "Partnership", "Private limited", "Other"];
const CATEGORIES = ["Retail shop", "Wholesale or distribution", "Both", "Services"];

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function Select({ id, label, options, value, onChange }: {
  id: string; label: string; options: string[]; value: string; onChange: (v: string) => void;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{t.option.choose}</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </div>
  );
}

export function RegisterFlow() {
  const [step, setStep] = useState<Step>("account");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [bizName, setBizName] = useState("");
  const [category, setCategory] = useState("");
  const [bizType, setBizType] = useState("");
  const [city, setCity] = useState("");
  const [revenue, setRevenue] = useState("");
  const [delay, setDelay] = useState("");
  const [records, setRecords] = useState("");
  const [businessId, setBusinessId] = useState<string | null>(null);

  // Resume: if already signed in, continue from the saved step.
  useEffect(() => {
    (async () => {
      try {
        const supabase = getSupabase();
        const { data } = await supabase.auth.getSession();
        if (!data.session) return;
        const { data: prog } = await supabase
          .from("onboarding_progress").select("step").maybeSingle();
        const { data: biz } = await supabase
          .from("businesses").select("id, name").order("created_at").limit(1).maybeSingle();
        if (biz) { setBusinessId(biz.id); setBizName(biz.name); }
        if (prog?.step === "done") setStep("done");
        else if (biz) setStep("financial");
        else setStep("business");
      } catch {
        setError(t.error.network);
      }
    })();
  }, []);

  async function run(fn: () => Promise<void>, fallback: string) {
    setBusy(true); setError("");
    try { await fn(); }
    catch (e) { setError(e instanceof TypeError ? t.error.network : fallback); }
    finally { setBusy(false); }
  }

  async function sendCode(e: FormEvent) {
    e.preventDefault();
    const address = email.trim();
    if (!name.trim() || !EMAIL_PATTERN.test(address)) return;
    await run(async () => {
      const { error: err } = await getSupabase().auth.signInWithOtp({
        email: address,
        options: { data: { full_name: name.trim() }, shouldCreateUser: true },
      });
      if (err) throw new Error(err.message);
      setStep("code");
    }, t.error.sendCode);
  }

  async function verify(e: FormEvent) {
    e.preventDefault();
    if (code.length !== 6) return;
    await run(async () => {
      const supabase = getSupabase();
      const { error: err } = await supabase.auth.verifyOtp({
        email: email.trim(), token: code, type: "email",
      });
      if (err) throw new Error(err.message);
      const { data } = await supabase.auth.getUser();
      if (!data.user) throw new Error("no user");
      const { error: ownerErr } = await supabase.from("owners")
        .update({ full_name: name.trim() }).eq("id", data.user.id);
      if (ownerErr) throw new Error(ownerErr.message);
      setStep("business");
    }, t.error.verify);
  }

  async function saveBusiness(e: FormEvent) {
    e.preventDefault();
    if (!bizName.trim()) return;
    await run(async () => {
      const supabase = getSupabase();
      const { data: userData } = await supabase.auth.getUser();
      if (!userData.user) throw new Error("no session");
      const { data, error: err } = await supabase.from("businesses").insert({
        owner_id: userData.user.id,
        name: bizName.trim(),
        category: category || null,
        business_type: bizType || null,
        city: city.trim() || null,
      }).select("id").single();
      if (err) throw new Error(err.message);
      setBusinessId(data.id);
      await supabase.from("onboarding_progress").update({ step: "financial" }).eq("owner_id", userData.user.id);
      setStep("financial");
    }, t.error.save);
  }

  async function saveFinancial(e: FormEvent) {
    e.preventDefault();
    await run(async () => {
      const supabase = getSupabase();
      const { data: userData } = await supabase.auth.getUser();
      if (!userData.user || !businessId) throw new Error("no business");
      const { error: err } = await supabase.from("financial_profiles").upsert({
        business_id: businessId,
        revenue_range: revenue || null,
        typical_payment_delay: delay || null,
        record_keeping_today: records || null,
      });
      if (err) throw new Error(err.message);
      await supabase.from("onboarding_progress").update({ step: "done" }).eq("owner_id", userData.user.id);
      setStep("done");
    }, t.error.save);
  }

  async function skipFinancial() {
    await run(async () => {
      const { data: userData } = await getSupabase().auth.getUser();
      if (!userData.user) throw new Error("no session");
      const { error: err } = await getSupabase().from("onboarding_progress")
        .update({ step: "done" }).eq("owner_id", userData.user.id);
      if (err) throw new Error(err.message);
      setStep("done");
    }, t.error.save);
  }

  const n = STEP_NUMBER[step];
  return (
    <div className="flow">
      {step !== "done" ? <p className="meta">{t.stepOf(n, 3)}</p> : null}
      {error ? <p className="status status-error" role="alert">{error}</p> : null}

      {step === "account" ? (
        <form className="flow-form" onSubmit={sendCode}>
          <h1>{t.account.title}</h1>
          <p className="lede">{t.account.lede}</p>
          <div className="field">
            <label htmlFor="name">{t.account.name}</label>
            <input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="email">{t.account.email}</label>
            <input id="email" type="email" inputMode="email" autoComplete="email" aria-describedby="email-help"
                   value={email} onChange={(e) => setEmail(e.target.value)} required />
            <span id="email-help" className="meta">{t.account.emailHelp}</span>
          </div>
          <button className="btn btn-primary" type="submit"
                  disabled={busy || !name.trim() || !EMAIL_PATTERN.test(email.trim())}>
            {t.account.sendCode}
          </button>
        </form>
      ) : null}

      {step === "code" ? (
        <form className="flow-form" onSubmit={verify}>
          <h1>{t.account.title}</h1>
          <div className="field">
            <label htmlFor="code">{t.account.code}</label>
            <input id="code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
                   aria-describedby="code-help" onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required />
            <span id="code-help" className="meta">{t.account.codeHelp}</span>
          </div>
          <button className="btn btn-primary" type="submit" disabled={busy || code.length !== 6}>{t.account.verify}</button>
          <button className="btn-link" type="button" onClick={() => setStep("account")}>{t.account.changeEmail}</button>
        </form>
      ) : null}

      {step === "business" ? (
        <form className="flow-form" onSubmit={saveBusiness}>
          <h1>{t.business.title}</h1>
          <p className="lede">{t.business.lede}</p>
          <div className="field">
            <label htmlFor="biz">{t.business.name}</label>
            <input id="biz" value={bizName} onChange={(e) => setBizName(e.target.value)} required maxLength={120} />
          </div>
          <Select id="category" label={t.business.category} options={CATEGORIES} value={category} onChange={setCategory} />
          <Select id="type" label={t.business.type} options={TYPES} value={bizType} onChange={setBizType} />
          <div className="field">
            <label htmlFor="city">{t.business.city}</label>
            <input id="city" autoComplete="address-level2" value={city} onChange={(e) => setCity(e.target.value)} />
          </div>
          <button className="btn btn-primary" type="submit" disabled={busy || !bizName.trim()}>{t.business.save}</button>
        </form>
      ) : null}

      {step === "financial" ? (
        <form className="flow-form" onSubmit={saveFinancial}>
          <h1>{t.financial.title}</h1>
          <p className="lede">{t.financial.lede}</p>
          <Select id="revenue" label={t.financial.revenue} options={REVENUE} value={revenue} onChange={setRevenue} />
          <Select id="delay" label={t.financial.delay} options={DELAY} value={delay} onChange={setDelay} />
          <Select id="records" label={t.financial.records} options={RECORDS} value={records} onChange={setRecords} />
          <button className="btn btn-primary" type="submit" disabled={busy}>{t.financial.save}</button>
          <button className="btn-link" type="button" onClick={skipFinancial} disabled={busy}>{t.financial.skip}</button>
        </form>
      ) : null}

      {step === "done" ? (
        <section className="flow-form" aria-labelledby="done-title">
          <h1 id="done-title">{t.done.title}</h1>
          <p className="lede">{t.done.lede}</p>
          {APP_URL ? (
            <a className="btn btn-primary" href={APP_URL}>{t.done.open}</a>
          ) : (
            <p className="status status-warning" role="status">{t.done.missingApp}</p>
          )}
          <Link href="/" className="btn-link">{en.register.back}</Link>
        </section>
      ) : null}
    </div>
  );
}
