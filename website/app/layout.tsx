import type { Metadata, Viewport } from "next";
// Anek Latin (EK Type, variable width + weight) for display; Mukta (EK Type,
// the app's own face, Latin + Devanagari) for reading text.
import "@fontsource-variable/anek-latin/standard.css";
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
    { media: "(prefers-color-scheme: light)", color: "#0f3a3c" },
    { media: "(prefers-color-scheme: dark)", color: "#0f3a3c" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
