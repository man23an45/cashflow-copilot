import type { Metadata, Viewport } from "next";
// Mukta (Latin + Devanagari, self-hosted; Devanagari loads only when used).
import "@fontsource/mukta/400.css";
import "@fontsource/mukta/600.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Cashflow Copilot",
  description: "Manage stock and payments by simply asking.",
};

// viewport-fit=cover lets the composer respect phone safe areas (notch, home bar).
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
