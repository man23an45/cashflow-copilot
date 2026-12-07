// Shows which tools Claude called and what they returned, so every figure
// in an answer can be traced back to the data.
import type { ToolCall } from "@/lib/api";

const LABELS: Record<string, string> = {
  get_data_coverage: "Checked which statements are loaded",
  get_cash_position: "Looked up latest balance",
  get_cashflow_summary: "Summarised cash flow",
  list_transactions: "Listed transactions",
  get_largest_transactions: "Found largest transactions",
  get_recurring_items: "Detected recurring payments",
  get_forecast: "Projected future balance",
  run_what_if: "Ran a what-if scenario",
  get_stock: "Looked up stock",
  get_low_stock: "Checked reorder levels",
  get_balances: "Looked up balances",
  list_stock_movements: "Listed stock movements",
  get_follow_ups: "Listed follow-ups",
  draft_reminder: "Drafted a reminder",
  get_activity_log: "Read the activity log",
  prepare_entry: "Checked the entry (not saved)",
};

function describeInput(input: Record<string, unknown>): string {
  const parts = Object.entries(input)
    .filter(([, v]) => v !== undefined && v !== null && v !== "")
    .map(([k, v]) => `${k.replace(/_/g, " ")}: ${String(v)}`);
  return parts.length ? ` (${parts.join(", ")})` : "";
}

export function ToolCalls({ calls }: { calls: ToolCall[] }) {
  if (!calls.length) return null;
  return (
    <details className="tools">
      <summary>
        Figures from your data · {calls.length} lookup{calls.length > 1 ? "s" : ""}
      </summary>
      <ol>
        {calls.map((c, i) => (
          <li key={i}>
            <div className="tool-name">
              {LABELS[c.name] ?? c.name}
              <span className="secondary">{describeInput(c.input)}</span>
            </div>
            <pre>{JSON.stringify(c.output, (k, v) => (k === "chart" ? undefined : v), 2)}</pre>
          </li>
        ))}
      </ol>
    </details>
  );
}
