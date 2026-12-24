import type { Metadata, Viewport } from "next";
// Yatra One (painted signboard lettering, Latin + Devanagari) for the signs; Kalam
// (Indian handwriting, Latin + Devanagari) for chalk; Mukta (the app's own face) for reading.
import "@fontsource/yatra-one/400.css";
import "@fontsource/kalam/400.css";
import "@fontsource/kalam/700.css";
import "@fontsource/mukta/400.css";
import "@fontsource/mukta/500.css";
import "@fontsource/mukta/700.css";
import "./globals.css";

import { en } from "@/lib/strings/en";

export const metadata: Metadata = {
  title: en.meta.title,
  description: en.meta.description,
  applicationName: en.brand.name,
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#1b2621" },
    { media: "(prefers-color-scheme: dark)", color: "#1b2621" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
