import type { Metadata, Viewport } from "next";
// Inter, self-hosted. Hindi will need a Devanagari face added later.
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/inter/900.css";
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
    { media: "(prefers-color-scheme: light)", color: "#fefdfb" },

  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
