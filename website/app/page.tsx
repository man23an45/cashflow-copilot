import type { Metadata } from "next";

import { Landing } from "@/components/Landing";
import { site } from "@/lib/strings";

const s = site("hi");
export const metadata: Metadata = {
  title: s.meta.title, description: s.meta.description,
  alternates: { canonical: "/", languages: { "hi-Latn": "/", en: "/en" } },
};

export default function HomePage() {
  return <Landing lang="hi" />;
}
