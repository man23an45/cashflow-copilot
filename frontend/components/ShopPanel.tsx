"use client";

// Sidebar summary of the business records: stock (low items flagged), who owes what,
// and the activity log of entries saved through the chat. All figures computed here are
// simple sums for display; the chatbot's answers come from the server's tested code.
import type { Book } from "@/lib/api";

const n = (x: number | string) => Number(x);
const rupees = (x: number) => "₹" + x.toLocaleString("en-IN", { maximumFractionDigits: 2 });

export function ShopPanel({ book, onAsk, onReset }: {
  book: Book; onAsk: (q: string) => void; onReset: () => void;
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

  return (
    <section className="shop">
      <h2>Shop records</h2>
      <p className="shop-name">{book.business}</p>
      <ul className="stock">
        {stock.map((it) => (
          <li key={it.sku} className={it.low ? "low" : ""}>
            <button className="linklike" onClick={() => onAsk(`How much ${it.name} is left?`)}>
              {it.name}
            </button>
            <span>{it.qty} {it.unit}{it.low ? " ⚠" : ""}</span>
          </li>
        ))}
      </ul>
      <div className="owed">
        <button className="linklike" onClick={() => onAsk("Who has unpaid invoices?")}>
          Customers owe you <strong>{rupees(owed)}</strong>
        </button>
        <span className="muted small">You owe suppliers {rupees(owe)}</span>
      </div>
      <h2 className="sub">Activity log</h2>
      {recent.length === 0 ? (
        <p className="muted small">No entries saved yet. Try “Record 20 cartons received from Patel Traders”.</p>
      ) : (
        <ul className="log">
          {recent.map((e) => (
            <li key={e.id}>
              <span className="muted small">{e.id} · {new Date(e.at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</span>
              <span className="small">{e.summary.split(";")[0]}</span>
            </li>
          ))}
        </ul>
      )}
      <button className="link" onClick={onReset}>Reset sample records</button>
    </section>
  );
}
