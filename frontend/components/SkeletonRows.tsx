"use client";

// While a page's figures are on their way: blank ruled rows in the shape of what comes, so nothing jumps.
// Still, on purpose (no shimmer), and only after a moment, so a quick answer never flashes them.
export function SkeletonRows({ label, rows = 5 }: { label: string; rows?: number }) {
  return (
    <div className="skeleton">
      <p className="sr-only" role="status">{label}</p>
      <ul className="ledger" aria-hidden="true">
        {Array.from({ length: rows }, (_, i) => <li key={i}><span /><span /></li>)}
      </ul>
    </div>
  );
}
