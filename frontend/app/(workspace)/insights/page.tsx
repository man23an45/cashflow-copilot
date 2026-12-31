import type { Metadata } from "next";

import { Gate } from "@/components/AccountGate";
import { InsightsScreen } from "@/components/InsightsScreen";
import { Slide } from "@/components/Slide";

export const metadata: Metadata = { title: "Insights · Cashflow Copilot" };

export default function InsightsPage() {
  return <Gate label="Insights"><Slide><InsightsScreen /></Slide></Gate>;
}
