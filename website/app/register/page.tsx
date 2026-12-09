import type { Metadata } from "next";
import Link from "next/link";

import { RegisterFlow } from "@/components/RegisterFlow";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { APP_URL } from "@/lib/config";
import { supabaseConfigured } from "@/lib/supabase";
import { en } from "@/lib/strings/en";

export const metadata: Metadata = { title: `${en.flow.account.title} · ${en.brand.name}` };

// Registration needs Supabase. Until its keys are set, the page says so instead
// of showing a form that pretends to save (brief §8: no mock registration success).
export default function RegisterPage() {
  return (
    <>
      <SiteHeader />
      <main id="main" className="narrow">
        {supabaseConfigured ? (
          <RegisterFlow />
        ) : (
          <>
            <h1>{en.register.title}</h1>
            <p className="lede">{en.register.lede}</p>
            {APP_URL ? (
              <>
                <p className="meta">{en.register.guestNote}</p>
                <a className="btn btn-primary" href={APP_URL}>{en.register.tryApp}</a>
              </>
            ) : (
              <p className="status status-warning" role="status">{en.register.appMissing}</p>
            )}
            <p><Link href="/" className="btn-link">{en.register.back}</Link></p>
          </>
        )}
      </main>
      <SiteFooter />
    </>
  );
}
