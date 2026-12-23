import type { Metadata } from "next";

import { InsightsScreen } from "@/components/InsightsScreen";

export const metadata: Metadata = { title: "Insights · Cashflow Copilot" };

export default function InsightsPage() {
  return <InsightsScreen />;
}
