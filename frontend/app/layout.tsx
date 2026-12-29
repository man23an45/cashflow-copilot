import type { Metadata, Viewport } from "next";
// Mukta (Latin + Devanagari, self-hosted; Devanagari loads only when used).
import "@fontsource-variable/dm-sans/opsz.css";
import "@fontsource/mukta/400.css";   /* Devanagari only (unicode-range), e.g. from Hindi voice input */
import "./globals.css";

export const metadata: Metadata = {
  title: "Cashflow Copilot",
  description: "Manage stock and payments by simply asking.",
  applicationName: "Cashflow Copilot",
  // Added to the home screen, it opens full screen like an app.
  appleWebApp: { capable: true, title: "Cashflow", statusBarStyle: "default" },
  formatDetection: { telephone: false },  // don't turn amounts into phone links
};

// viewport-fit=cover lets the composer respect phone safe areas (notch, home bar).
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  // Android Chrome: shrink the layout (not just the view) when the keyboard opens,
  // so the composer stays above it. iOS is handled in lib/viewport.ts.
  interactiveWidget: "resizes-content",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf8f5" },
    { media: "(prefers-color-scheme: dark)", color: "#1c1b18" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
