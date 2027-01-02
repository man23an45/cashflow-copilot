"use client";

// On a phone the day at the shop shows two moments; this opens the rest. Bigger screens, and browsers
// without scripting, show all of them from the start (globals.css).
import { useState } from "react";

export function DayMore({ list, label }: { list: string; label: string }) {
  const [open, setOpen] = useState(false);
  if (open) return null;
  return (
    <button type="button" className="btn btn-block day-more" aria-controls={list} aria-expanded="false" onClick={() => {
      const el = document.getElementById(list);
      el?.setAttribute("data-open", "");
      setOpen(true);
      // the third moment takes the button's place: the keyboard and the screen reader go to it
      (el?.children[2] as HTMLElement | undefined)?.focus({ preventScroll: true });
      void import("gsap/ScrollTrigger").then((m) => m.ScrollTrigger.refresh()).catch(() => undefined);
    }}>{label}</button>
  );
}
