import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { RecordsScreen } from "@/components/RecordsScreen";
import { Slide } from "@/components/Slide";
import { SECTIONS, type Section } from "@/lib/sections";

export const metadata: Metadata = { title: "Records · Cashflow Copilot" };

export function generateStaticParams() {
  return SECTIONS.map((section) => ({ section }));
}

export default async function RecordsPage({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  if (!(SECTIONS as readonly string[]).includes(section)) notFound();
  return (
    <Suspense>
      <Slide part><RecordsScreen key={section} section={section as Section} /></Slide>
    </Suspense>
  );
}
