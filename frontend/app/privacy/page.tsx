import type { Metadata } from "next";

import { LegalPage } from "@/components/LegalPage";
import { privacy } from "@/lib/legal";

export const metadata: Metadata = { title: "Privacy notice · Cashflow Copilot" };

export default function PrivacyPage() {
  return <LegalPage doc={privacy} other={{ href: "/terms", label: "Pilot terms" }} />;
}
