// Supabase browser client for sign-in (the same project the marketing website
// uses, so one account works on both). Only the public URL and anon key are
// used here; the service key never reaches the browser.
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || "";

/** Accounts are on only when the project is configured; otherwise the app is guest-only, as before. */
export const accountsEnabled = Boolean(url && anonKey);
export const googleEnabled = process.env.NEXT_PUBLIC_GOOGLE_SIGNIN === "true";
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "";

let client: SupabaseClient | null = null;
export function getSupabase(): SupabaseClient {
  if (!accountsEnabled) throw new Error("Accounts are not configured");
  if (!client) {
    client = createClient(url, anonKey, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } });
  }
  return client;
}
