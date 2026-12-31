// Supabase browser client. Only the public URL and the anon key are used here.
// The service_role key must never appear in this website's code.
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

import { anonKey, supabaseConfigured, url } from "@/lib/supabase-config";

let client: SupabaseClient | null = null;

export function getSupabase(): SupabaseClient {
  if (!supabaseConfigured) throw new Error("Supabase is not configured");
  if (!client) {
    client = createClient(url, anonKey, {
      auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },   // the app keeps the session, not this site
    });
  }
  return client;
}
