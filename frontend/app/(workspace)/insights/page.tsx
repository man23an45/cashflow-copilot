import type { Metadata } from "next";

import { InsightsScreen } from "@/components/InsightsScreen";
import { Slide } from "@/components/Slide";

export const metadata: Metadata = { title: "Insights · Cashflow Copilot" };

export default function InsightsPage() {
  return <Slide><InsightsScreen /></Slide>;
}
