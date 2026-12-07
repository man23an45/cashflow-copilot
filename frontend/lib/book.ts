// Display-only sums over the shop book (the chatbot's answers come from the
// server's tested code). Shared by the records panel and the phone top bar.
import type { Book } from "@/lib/api";

const n = (x: number | string) => Number(x);

export function stockLevels(book: Book) {
  return book.items.map((it) => {
    const qty = book.movements
      .filter((m) => m.sku === it.sku)
      .reduce((t, m) => t + (m.type === "sold" ? -n(m.qty) : n(m.qty)), 0);
    return { ...it, qty, low: qty < n(it.reorder_level) };
  });
}

export function lowCount(book: Book | null): number {
  return book ? stockLevels(book).filter((s) => s.low).length : 0;
}
