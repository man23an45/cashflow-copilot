"use client";

// One customer, supplier or item in Records: the row opens to what people usually do next with it.
// "Ask" buttons go straight to Chat; "fill" buttons put the start of the line in the box to be finished.
// Anything that changes the book still comes back as a slip to confirm.
import type { ReactNode } from "react";

import { useWorkspace } from "@/lib/workspace";

export type RowAction = { label: string; ask?: string; fill?: string; href?: string; main?: boolean };

export function RowMenu({ head, open, actions, children }: { head: ReactNode; open: boolean; actions: RowAction[]; children?: ReactNode }) {
  const { ask, prefill, busy } = useWorkspace();
  return (
    <details className="entry" open={open || undefined}>
      <summary className={`ledger-row${open ? " highlight" : ""}`}>{head}</summary>
      <div className="entry-more">
        {children}
        {actions.length > 0 && (
          <div className="next-steps">
            {actions.map((a) => a.href
              ? <a key={a.label} className="btn btn-secondary btn-sm" href={a.href}>{a.label}</a>
              : <button key={a.label} type="button" className={`btn btn-sm ${a.main ? "btn-primary" : "btn-secondary"}`} disabled={busy && !!a.ask}
                        onClick={() => (a.ask ? void ask(a.ask, "suggestion") : prefill(a.fill!))}>{a.label}</button>)}
          </div>
        )}
      </div>
    </details>
  );
}
