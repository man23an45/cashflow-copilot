"use client";

import type { Line } from "@/lib/suggest";

/** Example lines to tap: small cards with the edge of their job's colour. */
export function Suggestions({ items, onAsk, disabled, labelledby, label }: {
  items: Line[]; onAsk: (q: string) => void; disabled?: boolean; labelledby?: string; label?: string;
}) {
  return (
    <ul className="suggestions" aria-labelledby={labelledby} aria-label={label}>
      {items.map((q) => (
        <li key={q.text}>
          <button type="button" className={`chip job-${q.job}`} disabled={disabled} onClick={() => onAsk(q.text)}>{q.text}</button>
        </li>
      ))}
    </ul>
  );
}
