// The example lines on Chat and Today: in a real shop they name its own goods and people, and each
// carries the colour of its job (stock, udhaar, vasooli, galla, bank), as on the website.
import type { Book } from "@/lib/api";

export type Job = "stock" | "udhaar" | "vasooli" | "galla" | "upi";
export type Line = { text: string; job: Job };

export const CHECK_JOBS: Job[] = ["stock", "stock", "udhaar", "vasooli"];
export const RECORD_JOBS: Job[] = ["stock", "galla"];
export const SETUP_CHECK_JOBS: Job[] = ["galla", "stock"];
export const SETUP_RECORD_JOBS: Job[] = ["stock", "udhaar", "udhaar"];

export const isNewShop = (book: Book | null) => !!book && (book.items.length === 0 || book.parties.length === 0);

export function lines(texts: string[], jobs: Job[], book: Book | null): Line[] {
  const swap = book && !isNewShop(book) ? ([["Basmati rice", book.items], ["Patel Traders", book.parties.filter((p) => p.kind === "supplier")],
    ["Sharma Stores", book.parties.filter((p) => p.kind === "customer")]] as [string, { name: string }[]][])
    .filter(([n, from]) => from.length > 0 && !from.some((x) => x.name === n)).map(([n, from]) => [n, from[0].name] as const) : [];
  const unit = swap.some(([n]) => n === "Basmati rice") ? book?.items[0].unit : null;
  return texts.map((q, i) => ({
    text: swap.reduce((x, [a, b]) => x.replace(a, b), unit ? q.replace("cartons", unit) : q),
    job: jobs[i] ?? "upi",
  }));
}

type Miss = { forecast: string; spent: string; cancelLast: string; owes: (p: string) => string; remind: (p: string) => string };
export const aboutCash = (q: string) => /\b(cash|pais[ae]|balance|money|bank|spen[dt]|khatam)\b/i.test(q);
/** For a question that wasn't understood: lines close to its words first, then the usual ones. Only offers; the owner taps. */
export function didYouMean(q: string, miss: Miss, usual: Line[], book: Book | null, hasStatement: boolean): Line[] {
  const said = new Set(q.toLowerCase().split(/[^\p{L}\p{N}]+/u));
  const who = book?.parties.find((p) => p.kind === "customer" && said.has(p.name.toLowerCase().split(" ")[0]));
  const near: Line[] = [
    ...(who ? [{ text: miss.owes(who.name), job: "udhaar" as const }, { text: miss.remind(who.name), job: "vasooli" as const }] : []),
    ...(!who && hasStatement && aboutCash(q) ? [{ text: miss.forecast, job: "upi" as const }, { text: miss.spent, job: "upi" as const }] : []),
    ...(book?.log.length && /\b(galat|galti|cancel|wrong|mistake|undo)\b/i.test(q) ? [{ text: miss.cancelLast, job: "galla" as const }] : []),
  ];
  return [...near, ...usual.filter((u) => !near.some((n) => n.text === u.text))].slice(0, 4);
}
