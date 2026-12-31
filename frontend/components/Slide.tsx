// Wraps a screen (or a Records section) so moving between tabs slides it the way you went.
// Only links that say which way (transitionTypes) animate; everything else changes at once, and so
// does desktop (globals.css). Browsers without view transitions simply switch.
import { ViewTransition, type ReactNode } from "react";

const TAB = { "tab-next": "tab-next", "tab-prev": "tab-prev", default: "none" };
const PART = { "part-next": "part-next", "part-prev": "part-prev", default: "none" };

export function Slide({ children, part = false }: { children: ReactNode; part?: boolean }) {
  const way = part ? PART : TAB;
  return <ViewTransition enter={way} exit={way} default="none">{children}</ViewTransition>;
}
