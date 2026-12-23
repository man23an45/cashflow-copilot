// Environment-based configuration. Nothing secret lives here: these are public URLs.
// NEXT_PUBLIC_APP_URL: where "Open Cashflow Copilot" points (set in Vercel per environment).
// NEXT_PUBLIC_CONTACT_EMAIL: support address in the footer and Privacy section.
export const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "";
export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || "manan.nagar1507@gmail.com";
