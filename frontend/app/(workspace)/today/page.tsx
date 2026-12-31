import type { Metadata } from "next";

import { TodayScreen } from "@/components/TodayScreen";
import { Slide } from "@/components/Slide";

export const metadata: Metadata = { title: "Today · Cashflow Copilot" };

export default function TodayPage() {
  return <Slide><TodayScreen /></Slide>;
}
