import type { Metadata } from "next";

import { Landing } from "@/components/Landing";
import { pageMetadata } from "@/lib/share";

export const metadata: Metadata = pageMetadata("hi");

export default function HomePage() {
  return <Landing lang="hi" />;
}
