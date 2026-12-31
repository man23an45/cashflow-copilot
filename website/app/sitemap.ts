import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/config";

export default function sitemap(): MetadataRoute.Sitemap {
  const at = (p: string) => new URL(p, SITE_URL).toString();
  const languages = { "hi-Latn": at("/"), en: at("/en") };
  return [{ url: at("/"), alternates: { languages } }, { url: at("/en"), alternates: { languages } }];
}
