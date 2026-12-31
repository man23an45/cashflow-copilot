// The example lines on Chat and Today: in a real shop they name its own goods and people, and each
// carries the colour of its job (stock, udhaar, vasooli, galla, bank), as on the website.
import type { Book, Overview } from "@/lib/api";

export type Job = "stock" | "udhaar" | "vasooli" | "galla" | "upi";
export type Line = { text: string; job: Job };

export const CHECK_JOBS: Job[] = ["stock", "stock", "udhaar", "vasooli"];
export const RECORD_JOBS: Job[] = ["stock", "galla"];
export const SETUP_CHECK_JOBS: Job[] = ["galla", "stock"];
export const SETUP_RECORD_JOBS: Job[] = ["stock", "udhaar", "udhaar"];

export const isNewShop = (book: Book | null) => !!book && (book.items.length === 0 || book.parties.length === 0);

type Own = { stockIn: (qty: string, unit: string, item: string, from: string) => string; paid: (rupees: string, from: string) => string };
/** The two lines to record, taken from the shop's own last delivery and the customer most behind on payment,
 *  so a tap gives a slip that makes sense: never an amount they don't owe. Falls back to the general lines. */
export function recordLines(texts: string[], jobs: Job[], own: Own, book: Book | null, overview: Overview | null): Line[] {
  const usual = lines(texts, jobs, book);
  if (!book || isNewShop(book)) return usual;
  const from = new Set(book.parties.filter((p) => p.kind === "supplier").map((p) => p.name));
  const last = [...book.movements].reverse().find((m) => m.type === "received" && m.party && from.has(m.party));
  const item = last && book.items.find((i) => i.sku === last.sku);
  const owes = overview?.attention?.follow_ups[0];
  const top = owes ? { party: owes.party, due: owes.outstanding } : (([x]) => x && { party: x.party, due: x.owes_you })(overview?.attention?.dues.largest_customer_dues ?? []);
  return [
    item ? { text: own.stockIn(String(Number(last.qty)), item.unit, item.name, last.party!), job: jobs[0] } : usual[0],
    top ? { text: own.paid(top.due.display.replace(/\.00$/, ""), top.party), job: jobs[1] } : usual[1],
  ].filter(Boolean);
}

export function lines(texts: string[], jobs: Job[], book: Book | null): Line[] {
  const sold = [...(book?.movements ?? [])].reverse().find((m) => m.type === "sold")?.sku;
  const known = book?.items.find((i) => i.sku === sold) ?? book?.items[0];
  const swap = book && !isNewShop(book) ? ([["Basmati rice", book.items.some((x) => x.name === "Basmati rice") ? book.items : known ? [known] : []], ["Patel Traders", book.parties.filter((p) => p.kind === "supplier")],
    ["Sharma Stores", book.parties.filter((p) => p.kind === "customer")]] as [string, { name: string }[]][])
    .filter(([n, from]) => from.length > 0 && !from.some((x) => x.name === n)).map(([n, from]) => [n, from[0].name] as const) : [];
  const unit = swap.some(([n]) => n === "Basmati rice") ? known?.unit : null;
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
