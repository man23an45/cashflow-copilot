import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { SignInScreen } from "@/components/SignInScreen";

export const metadata: Metadata = { title: "Sign in · Cashflow Copilot" };

// Off until Supabase is connected (DESIGN.md decisions log, 2026-12-08).
// Set NEXT_PUBLIC_AUTH_ENABLED=true only once the backend verifies sessions.
export default function SignInPage() {
  if (process.env.NEXT_PUBLIC_AUTH_ENABLED !== "true") notFound();
  return <SignInScreen />;
}
