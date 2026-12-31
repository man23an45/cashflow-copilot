import type { Metadata } from "next";

import { JoinPilot } from "@/components/JoinPilot";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { SITE_URL } from "@/lib/config";
import { site } from "@/lib/strings";

const en = site("hi");

export const metadata: Metadata = { title: `${en.join.title} · ${en.brand.name}`, description: en.join.lede,
                                  metadataBase: new URL(SITE_URL), alternates: { canonical: "/" } };

// Kept so older links to /register still work: the same pilot sign-up, on its own.
export default function RegisterPage() {
  return (
    <>
      <a href="#main" className="skip-link">{en.skip}</a>
      <SiteHeader />
      <main id="main"><JoinPilot standalone /></main>
      <SiteFooter />
    </>
  );
}
