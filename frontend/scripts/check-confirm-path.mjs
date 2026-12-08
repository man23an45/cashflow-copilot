// Guard for the non-negotiable rule "confirm before save": the save call
// (confirmEntry) may appear only in lib/api.ts (its definition) and in
// lib/workspace.tsx (called by confirm(), which only the entry slip triggers).
// Today, Records, Settings and the evidence panel must never import it.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const ALLOWED = new Set(["lib/api.ts", "lib/workspace.tsx"]);
const roots = ["app", "components", "lib"];
const offenders = [];
let confirmCallers = [];

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(tsx?|jsx?)$/.test(name)) {
      const src = readFileSync(p, "utf8");
      if (/\bconfirmEntry\b|\/api\/ledger\/confirm/.test(src) && !ALLOWED.has(p)) offenders.push(p);
      if (/\.confirm\(|\bconfirm\(\s*i\b|onConfirm=/.test(src)) confirmCallers.push(p);
    }
  }
}
roots.forEach(walk);
confirmCallers = confirmCallers.filter((p) => !ALLOWED.has(p));
const badCallers = confirmCallers.filter((p) => p !== "components/ChatScreen.tsx" && p !== "components/EntrySlip.tsx");

if (offenders.length || badCallers.length) {
  console.error("Confirm-before-save guard failed.");
  if (offenders.length) console.error("  Save call outside the allowed files:", offenders);
  if (badCallers.length) console.error("  confirm() used outside the chat slip:", badCallers);
  process.exit(1);
}
console.log("Confirm-before-save guard: OK (save path only via the entry slip in Chat).");
