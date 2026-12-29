// The site in two languages: Hinglish at / and English at /en.
import { english } from "./english";
import { hinglish, type Site } from "./hinglish";

export type Lang = "hi" | "en";
export type { Site };

export function site(lang: Lang = "hi"): Site {
  return lang === "en" ? english : hinglish;
}
