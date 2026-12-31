"use client";

// The section menu for phones and tablets, where the header has no room for the links.
// A button and a panel under the header; closes on a choice, Escape or a tap outside.
import { useEffect, useRef, useState } from "react";

export function SiteMenu({ label, links }: { label: string; links: { href: string; text: string; out?: boolean }[] }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", esc); };
  }, [open]);

  return (
    <div className="site-menu" ref={box}>
      <button ref={button} type="button" className="site-menu-btn" aria-label={label} aria-expanded={open} aria-controls="site-menu-panel"
              onClick={() => setOpen((x) => !x)}>
        <span aria-hidden="true" /><span aria-hidden="true" />
      </button>
      <nav id="site-menu-panel" className="site-menu-panel" aria-label={label} hidden={!open}>
        <ul className="wrap">
          {links.map((l) => (
            <li key={l.href}><a href={l.href} className={l.out ? "is-out" : undefined} onClick={() => setOpen(false)}>{l.text}</a></li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
