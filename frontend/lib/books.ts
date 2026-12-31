// Where the shop keeps its books, and what follows from it (mirrors app/ledger/book.py).
import type { Book, BookSetup, Software } from "@/lib/api";

export const SOFTWARE: { value: Software; label: string }[] = [
  { value: "none", label: "No app: paper khata, notebook or nothing yet" },
  { value: "khatabook", label: "Khatabook" },
  { value: "vyapar", label: "Vyapar" },
  { value: "mybillbook", label: "myBillBook" },
  { value: "tally", label: "TallyPrime" },
  { value: "zoho", label: "Zoho Books" },
  { value: "other", label: "Another app or Excel" },
];

export const appName = (s: Software) =>
  s === "none" || s === "other" ? "your other app" : SOFTWARE.find((x) => x.value === s)!.label;

export const setupOf = (book: Book | null): BookSetup => book?.setup ?? { software: "none", mode: "copilot" };

/** The one-time move of old balances, if done and not undone. */
export function balancesMoved(book: Book | null) {
  if (!book) return null;
  const gone = new Set((book.reversals ?? []).map((r) => r.reverses));
  return book.log.find((e) => e.action === "import_rows" && e.summary.startsWith("Moved balances from") && !gone.has(e.id)) ?? null;
}

export const exportTarget = (s: BookSetup): "tally" | "zoho" | null =>
  s.mode === "copilot" && (s.software === "tally" || s.software === "zoho") ? s.software : null;

/** The shop's other app is its main book: nothing is recorded here, so the screens offer its reports instead of entries. */
export const isMirror = (book: Book | null) => book?.setup?.mode === "mirror";
export const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
