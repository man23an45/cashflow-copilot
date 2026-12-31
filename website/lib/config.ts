// Environment-based configuration. Nothing secret lives here: these are public URLs.
// NEXT_PUBLIC_APP_URL: where "Open Cashflow Copilot" points (set in Vercel per environment).
// NEXT_PUBLIC_CONTACT_EMAIL: support address in the footer and Privacy section.
export const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "";
export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || "manan.nagar1507@gmail.com";
// NEXT_PUBLIC_SITE_URL: this site's own address, for link previews (WhatsApp needs a full picture URL).
// On Vercel it falls back to the project's production address.
const vercel = process.env.VERCEL_PROJECT_PRODUCTION_URL;
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || (vercel ? `https://${vercel}` : "http://localhost:3100");
