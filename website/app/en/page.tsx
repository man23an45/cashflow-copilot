import type { Metadata } from "next";

import { Landing } from "@/components/Landing";
import { pageMetadata } from "@/lib/share";

export const metadata: Metadata = pageMetadata("en");

// The same site in English.
export default function EnglishHomePage() {
  return <Landing lang="en" />;
}
