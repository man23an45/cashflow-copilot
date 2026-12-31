import type { Metadata } from "next";

import { SettingsScreen } from "@/components/SettingsScreen";
import { Slide } from "@/components/Slide";

export const metadata: Metadata = { title: "Settings · Cashflow Copilot" };

export default function SettingsPage() {
  return <Slide><SettingsScreen /></Slide>;
}
