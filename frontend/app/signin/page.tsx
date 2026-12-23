import type { Metadata } from "next";

import { SignInScreen } from "@/components/SignInScreen";

export const metadata: Metadata = { title: "Sign in · Cashflow Copilot" };

// Works once NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY (or NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY) are set;
// until then the screen says sign-in isn't switched on and guest mode continues.
export default function SignInPage() {
  return <SignInScreen />;
}
