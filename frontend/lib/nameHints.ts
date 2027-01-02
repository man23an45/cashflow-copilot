// The shop's own names, offered while one is being typed: "sold 2 to far" → Farida Aunty.
// Only a way to type less. Choosing one changes the message box, nothing else.
import type { Book } from "@/lib/api";

const PLAIN = new Set(("a an the and or aur ya to from for of at on in by is are was were my me i we who what which when how much many show sold sell sale gave took "
  + "bought paid pay received receive record add new item customer supplier cancel stock low due dues cash upi card each today yesterday last month week day days "
  + "ko ne se ka ki ke kya kitna kitne kitni kaun hai hain tha diya diye liya liye aaya aaye becha mein par bhi nahi aaj kal udhaar baaki kilo kg gram dozen pack packs "
  + "packet packets box boxes bag bags bottle bottles tin tins carton cartons litre litres piece pieces make change no yes not wrong draft reminder owe owes").split(" "));

export type NameHints = { at: number; names: string[] };

export function nameHints(text: string, book: Book | null): NameHints {
  const none = { at: 0, names: [] };
  if (!book || text.length > 300 || !text.trim() || /\s$/.test(text)) return none;
  const words = [...text.matchAll(/\S+/g)].slice(-3);
  const people = book.parties.map((p) => p.name), goods = book.items.map((i) => i.name);
  const ahead = (n: number) => text.slice(0, n).toLowerCase();
  for (let i = 0; i < words.length; i++) {                 // the longest piece that starts a name wins: "farida au" before "au"
    const at = words[i].index, piece = text.slice(at).toLowerCase();
    if (piece.length < 2 || !/^[\p{L}]/u.test(piece) || (i === words.length - 1 && PLAIN.has(piece))) continue;
    if (i < words.length - 1 && PLAIN.has(words[i][0].toLowerCase())) continue;
    const starts = (n: string) => n.toLowerCase().startsWith(piece);
    const inside = (n: string) => n.toLowerCase().split(/[\s(]+/).some((w) => w.startsWith(piece));
    if ([...people, ...goods].some((n) => n.toLowerCase() === piece)) return none;       // already said in full
    // after "to" or "from" comes a person; after a count, goods
    const first = /\b(to|from|for|does|did)\s+$/.test(ahead(at)) ? [people, goods] : [goods, people];
    const fits = [...first.flatMap((x) => x.filter(starts)), ...(i === words.length - 1 && piece.length > 2 ? first.flatMap((x) => x.filter((n) => !starts(n) && inside(n))) : [])];
    if (fits.length) return { at, names: [...new Set(fits)].slice(0, 4) };
  }
  return none;
}
