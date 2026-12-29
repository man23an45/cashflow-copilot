// Pay page: where a reminder's "To pay by UPI" link lands (on the customer's phone).
// It only turns the link into a UPI payment request for the shop's own UPI ID: a button that opens
// the customer's UPI app, a QR code for paying from another phone, and the UPI ID to copy.
// Nothing is stored and no money passes through Cashflow Copilot. Everything shown comes from the
// link itself, so the page tells the customer to check the name their UPI app shows before paying.
import type { Metadata } from "next";
import QRCode from "qrcode";

import { CopyButton } from "@/components/CopyButton";

export const metadata: Metadata = { title: "Pay by UPI", robots: { index: false, follow: false } };

const UPI = /^[a-z0-9][a-z0-9._-]{1,63}@[a-z][a-z0-9]{1,31}$/;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
const clean = (s: string, n: number) => s.replace(/[\u0000-\u001f<>]/g, "").trim().slice(0, n);

export default async function PayPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const q = await searchParams;
  const pa = one(q.pa).trim().toLowerCase();
  const pn = clean(one(q.pn), 60);
  const am = one(q.am).trim();
  const tn = clean(one(q.tn), 60);
  const amount = /^\d{1,9}(\.\d{1,2})?$/.test(am) && Number(am) > 0 ? Number(am) : null;
  const ok = UPI.test(pa);

  if (!ok) {
    return (
      <main className="pay-page" aria-labelledby="pay-h">
        <div className="pay-card">
          <h1 id="pay-h">This pay link isn&apos;t complete</h1>
          <p className="secondary">Ask the shop to send the reminder again, or pay them the way you usually do.</p>
        </div>
      </main>
    );
  }

  const params = new URLSearchParams({ pa, pn: pn || pa, cu: "INR" });
  if (amount) params.set("am", amount.toFixed(2));
  if (tn) params.set("tn", tn);
  const upi = `upi://pay?${params.toString()}`;
  const qr = await QRCode.toString(upi, { type: "svg", margin: 1, errorCorrectionLevel: "M", color: { dark: "#1f1d19", light: "#fffaf0" } });
  const rupees = amount ? `₹${amount.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : null;

  return (
    <main className="pay-page" aria-labelledby="pay-h">
      <div className="pay-card">
        <p className="meta" style={{ margin: 0 }}>Pay by UPI</p>
        <h1 id="pay-h">{pn || pa}</h1>
        {rupees && <p className="pay-amount num">{rupees}</p>}
        {tn && <p className="secondary" style={{ margin: 0 }}>For {tn}</p>}

        <a className="btn btn-primary pay-open" href={upi}>Pay with a UPI app</a>

        <figure className="pay-qr">
          <div role="img" aria-label={`QR code to pay ${pn || pa}${rupees ? ` ${rupees}` : ""} by UPI`}
               dangerouslySetInnerHTML={{ __html: qr }} />
          <figcaption className="meta">Paying from another phone? Scan this with any UPI app.</figcaption>
        </figure>

        <div className="pay-id">
          <span className="meta">UPI ID</span>
          <strong className="num">{pa}</strong>
          <CopyButton text={pa} label="Copy UPI ID" />
        </div>

        <p className="pay-note">
          Before you pay, check that your UPI app shows <strong>{pn || pa}</strong>. The money goes straight to
          that UPI ID. This page only prepares the request; it keeps nothing.
        </p>
      </div>
    </main>
  );
}
