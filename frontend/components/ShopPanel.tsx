"use client";

// Sidebar summary of the business records: stock (low items flagged in words and
// colour), who owes what, and the activity log. These are display sums only; the
// chatbot's answers come from the server's tested code.
import type { Book } from "@/lib/api";

const n = (x: number | string) => Number(x);
const rupees = (x: number) => "₹" + x.toLocaleString("en-IN", { maximumFractionDigits: 2 });

export function ShopPanel({ book, onAsk, onReset, disabled }: {
  book: Book; onAsk: (q: string) => void; onReset: () => void; disabled?: boolean;
}) {
  const stock = book.items.map((it) => {
    const qty = book.movements
      .filter((m) => m.sku === it.sku)
      .reduce((t, m) => t + (m.type === "sold" ? -n(m.qty) : n(m.qty)), 0);
    return { ...it, qty, low: qty < n(it.reorder_level) };
  });
  const paid = (id: string) => book.payments.flatMap((p) => p.allocations)
    .filter((a) => a.invoice === id).reduce((t, a) => t + n(a.amount), 0);
  const owed = book.invoices.filter((i) => i.kind === "sale")
    .reduce((t, i) => t + Math.max(n(i.amount) - paid(i.id), 0), 0);
  const owe = book.invoices.filter((i) => i.kind === "purchase")
    .reduce((t, i) => t + Math.max(n(i.amount) - paid(i.id), 0), 0);
  const recent = [...book.log].reverse().slice(0, 5);
  const lowCount = stock.filter((s) => s.low).length;

  return (
    <section className="panel-section" aria-labelledby="records-heading">
      <h2 id="records-heading">Shop records</h2>
      <p className="secondary" style={{ margin: 0 }}>{book.business}</p>

      <h3 id="stock-heading">
        Stock{lowCount > 0 && <span className="status-warning"> · {lowCount} low</span>}
      </h3>
      <ul className="stock-list" aria-labelledby="stock-heading">
        {stock.map((it) => (
          <li key={it.sku}>
            <button type="button" className="stock-row" disabled={disabled}
                    onClick={() => onAsk(`How much ${it.name} is left?`)}>
              <span>{it.name}</span>
              <span className={`stock-qty${it.low ? " low" : ""}`}>
                {it.qty} {it.unit}{it.low ? " · low" : ""}
              </span>
              <span className="sr-only">, ask about it</span>
            </button>
          </li>
        ))}
      </ul>

      <h3>Payments</h3>
      <div className="owed">
        <span>Customers owe you <strong>{rupees(owed)}</strong></span>
        <span className="secondary">You owe suppliers {rupees(owe)}</span>
        <button type="button" className="btn-link" disabled={disabled} onClick={() => onAsk("Who has unpaid invoices?")}>
          See unpaid invoices
        </button>
      </div>

      <h3 id="log-heading">Activity log</h3>
      {recent.length === 0 ? (
        <p className="meta" style={{ margin: 0 }}>No entries saved yet. Entries appear here after you press Confirm.</p>
      ) : (
        <ul className="log-list" aria-labelledby="log-heading">
          {recent.map((e) => (
            <li key={e.id}>
              <span>{e.summary.split(";")[0]}</span>
              <span className="meta">
                {e.id} · {new Date(e.at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}
              </span>
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="btn-link" onClick={onReset}>Reset sample records</button>
    </section>
  );
}
