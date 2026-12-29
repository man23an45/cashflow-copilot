import type { Metadata } from "next";

import { Landing } from "@/components/Landing";
import { site } from "@/lib/strings";

const s = site("en");
export const metadata: Metadata = {
  title: s.meta.title, description: s.meta.description,
  alternates: { canonical: "/en", languages: { "hi-Latn": "/", en: "/en" } },
};

// The same site in English.
export default function EnglishHomePage() {
  return <Landing lang="en" />;
}
