import type { Metadata } from "next";

import { SITE_URL } from "@/lib/config";
import { site, type Lang } from "@/lib/strings";

/** Title, description and the picture people see when the link is sent on WhatsApp. */
export function pageMetadata(lang: Lang): Metadata {
  const s = site(lang);
  const picture = { url: `/share-${lang}.jpg`, width: 1200, height: 630, alt: s.meta.title };
  return {
    metadataBase: new URL(SITE_URL),
    title: s.meta.title, description: s.meta.description,
    alternates: { canonical: s.base, languages: { "hi-Latn": "/", en: "/en", "x-default": "/" } },
    openGraph: { type: "website", siteName: s.brand.name, url: s.base, title: s.meta.title, description: s.meta.description,
                 locale: lang === "en" ? "en_IN" : "hi_IN", images: [picture] },
    twitter: { card: "summary_large_image", title: s.meta.title, description: s.meta.description, images: [picture.url] },
  };
}
