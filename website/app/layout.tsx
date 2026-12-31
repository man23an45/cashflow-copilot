import type { Metadata, Viewport } from "next";
// DM Sans (variable, with optical sizes) for everything you read, from 14px labels to the
// display headline. The chalk letters on the board are Cabin Sketch, cut down to the characters
// a page uses (app/fonts, declared in globals.css).
import "@fontsource-variable/dm-sans/opsz.css";
import "./globals.css";

import { site } from "@/lib/strings";

const en = site("hi");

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
    { media: "(prefers-color-scheme: light)", color: "#0e100f" },
    { media: "(prefers-color-scheme: dark)", color: "#0e100f" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
