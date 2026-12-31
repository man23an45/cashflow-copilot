// Renders the app's answer text: **bold** and "- " bullet lines. Nothing else.
import { Fragment } from "react";

export function Inline({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return <>{parts.map((p, i) => p.startsWith("**") && p.endsWith("**")
    ? <strong key={i}>{p.slice(2, -2)}</strong> : <Fragment key={i}>{p}</Fragment>)}</>;
}

export function Rich({ lines }: { lines: string[] }) {
  const blocks: { list: boolean; items: string[] }[] = [];
  for (const raw of lines) {
    const line = raw.trimEnd();
    if (!line.trim()) continue;
    const isItem = /^\s*-\s+/.test(line);
    const text = line.replace(/^\s*-\s+/, "");
    const last = blocks[blocks.length - 1];
    if (last && last.list === isItem && isItem) last.items.push(text);
    else blocks.push({ list: isItem, items: [text] });
  }
  return (
    <div className="rich">
      {blocks.map((b, i) => b.list
        ? <ul key={i}>{b.items.map((x, j) => <li key={j}><Inline text={x} /></li>)}</ul>
        : <p key={i}><Inline text={b.items[0]} /></p>)}
    </div>
  );
}

export type SlipRow = { label: string; value: string } | { note: string; warn: boolean };

/** "Label: value" lines become slip rows; anything else is a note. */
export function slipRows(lines: string[]): SlipRow[] {
  return lines.flatMap((line): SlipRow[] => {
    if (line.startsWith("Date:") || line.startsWith("Tareekh:")) return [];
    const i = line.indexOf(": ");
    if (line.startsWith("⚠") || i < 0) return [{ note: line.replace(/^⚠\s*/, ""), warn: line.startsWith("⚠") }];
    const label = line.slice(0, i), value = line.slice(i + 2);
    const m = label.match(/^Payment (received from|made to) (.+)$/);
    if (m) return [{ label: m[1] === "received from" ? "From" : "To", value: m[2] }, { label: "Amount", value }];
    const h = label.match(/^(.+) (se payment aaya|ko payment kiya)$/);          // Hinglish replies
    if (h) return [{ label: h[2].startsWith("se") ? "Kisse" : "Kisko", value: h[1] }, { label: "Rakam", value }];
    if (["Maal aaya", "Maal becha", "Goods received", "Goods sold"].includes(label)) return [{ label: "Item", value }];
    return [{ label, value }];
  });
}

/** What the entry is worth ("₹2,300.00"): shown large, as in the app. */
export const isTotal = (value: string) => /^₹[\d,]+(\.\d\d)?$/.test(value) || / = ₹[\d,]+\.\d\d/.test(value);
