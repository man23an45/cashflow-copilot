import type { Metadata } from "next";

import { LegalPage } from "@/components/LegalPage";
import { terms } from "@/lib/legal";

export const metadata: Metadata = { title: "Pilot terms · Cashflow Copilot" };

export default function TermsPage() {
  return <LegalPage doc={terms} other={{ href: "/privacy", label: "Privacy notice" }} />;
}
