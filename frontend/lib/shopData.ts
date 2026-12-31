"use client";

// Read-only figures for a screen (Records, Insights, the morning summary), remembered between visits
// so coming back to a screen shows it whole at once instead of "Loading…" and a jump.
//   - An answer is only reused for the very same book, statements, alert, language, shop and day.
//     Save an entry and the old figures are never shown again.
//   - Every visit still asks the backend again, quietly, and shows the new answer if it differs.
import { useEffect, useMemo, useState } from "react";

import { brief, insights, records, type Brief, type Insights, type Records } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";

type Kinds = { records: Records; insights: Insights; brief: Brief };
type Work = ReturnType<typeof useWorkspace>;
const READ: { [K in keyof Kinds]: (b: Parameters<typeof records>[0]) => Promise<Kinds[K]> } = { records, insights, brief };

const kept = new Map<keyof Kinds, { of: unknown[]; value: unknown }>();
const same = (a: unknown[], b: unknown[]) => a.length === b.length && a.every((x, i) => x === b[i]);
const ofWork = (w: Work): unknown[] =>
  [w.book, w.statements, w.settings.minBalance, w.settings.replyLang, w.account.status === "signed" ? w.account.shopId : "", new Date().toDateString()];
function recall<K extends keyof Kinds>(kind: K, of: unknown[]): Kinds[K] | null {
  const k = kept.get(kind);
  return k && same(k.of, of) ? (k.value as Kinds[K]) : null;
}
async function read<K extends keyof Kinds>(kind: K, w: Work): Promise<Kinds[K]> {
  const of = ofWork(w);
  const value = await READ[kind]({ book: w.book, statements: w.statements, min_balance: w.settings.minBalance });
  const old = recall(kind, of);
  if (old && JSON.stringify(old) === JSON.stringify(value)) return old;      // nothing changed: nothing re-renders
  kept.set(kind, { of, value });
  return value;
}

export function useShopData<K extends keyof Kinds>(kind: K, delay = 0):
    { data: Kinds[K] | null; error: boolean; retry: () => void } {
  const w = useWorkspace();
  const of = ofWork(w);
  const [got, setGot] = useState<{ of: unknown[]; data: Kinds[K] } | null>(null);
  const [error, setError] = useState(false);
  const [tries, setTries] = useState(0);
  const wanted = w.ready && (kind !== "brief" || !!w.book || w.statements.length > 0);

  useEffect(() => {
    if (!wanted) return;
    let live = true;
    setError(false);
    const id = setTimeout(() => {
      const asked = ofWork(w);
      read(kind, w).then((data) => { if (live) setGot({ of: asked, data }); }).catch(() => { if (live) setError(true); });
    }, delay);
    return () => { live = false; clearTimeout(id); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, wanted, tries, ...of]);

  // the figures couldn't be fetched: ask again by itself when the signal is back
  useEffect(() => {
    if (!error) return;
    const again = () => setTries((n) => n + 1);
    window.addEventListener("online", again);
    return () => window.removeEventListener("online", again);
  }, [error]);

  const data = got && same(got.of, of) ? got.data : wanted ? recall(kind, of) : null;
  return { data, error: error && !data, retry: () => setTries((n) => n + 1) };
}

/** Phones and tablets: fetch what the other tabs need while the owner is still reading this one. */
export function useWarmTabs() {
  const w = useWorkspace();
  const of = ofWork(w);
  const ready = w.ready && !!w.book;
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const now = useMemo(() => w, [ready, ...of]);
  useEffect(() => {
    if (!ready || !window.matchMedia("(max-width: 64rem)").matches) return;
    const id = setTimeout(() => {
      for (const kind of ["records", "insights", "brief"] as const)
        if (!recall(kind, ofWork(now))) void read(kind, now).catch(() => undefined);
    }, 900);
    return () => clearTimeout(id);
  }, [ready, now]);
}
