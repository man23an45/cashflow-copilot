// Is sign-up switched on? Kept apart from lib/supabase.ts so the page can ask without loading that library.
export const url = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
export const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || "";
export const supabaseConfigured = Boolean(url && anonKey);
