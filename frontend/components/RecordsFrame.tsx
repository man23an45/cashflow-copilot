"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { SECTION_LABEL } from "@/components/RecordsScreen";
import { SECTIONS, type Section } from "@/lib/sections";
import { t } from "@/lib/strings/en";
import { useWorkspace } from "@/lib/workspace";

const useIsoLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;

export function RecordsFrame({ children }: { children: ReactNode }) {
  const w = useWorkspace();
  const path = usePathname();
  const section = (SECTIONS.find((s) => path.endsWith(`/${s}`)) ?? "stock") as Section;
  const page = useRef<HTMLElement>(null);
  const tabs = useRef<HTMLUListElement>(null);
  // the tapped tab lights up at once; the section follows
  const [aim, setAim] = useState<Section | null>(null);
  useEffect(() => { setAim(null); }, [section]);
  useEffect(() => { if (!aim) return; const id = setTimeout(() => setAim(null), 2500); return () => clearTimeout(id); }, [aim]);
  const lit = aim ?? section;
  const at = SECTIONS.indexOf(section);

  // a new section starts at its top (before any "show me this item" scroll)
  const was = useRef(section);
  useIsoLayoutEffect(() => { if (was.current !== section) { was.current = section; page.current?.scrollTo(0, 0); } }, [section]);

  // phones and tablets: one marker glides between the tabs
  const [mark, setMark] = useState<CSSProperties | null>(null);
  useIsoLayoutEffect(() => {
    const ul = tabs.current;
    if (!ul) return;
    const measure = () => {
      const el = ul.querySelector<HTMLElement>(`[data-tab="${lit}"]`);
      if (el) setMark({ width: el.offsetWidth, height: el.offsetHeight, transform: `translate(${el.offsetLeft}px, ${el.offsetTop}px)` });
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(ul);
    return () => ro.disconnect();
  }, [lit, w.lowCount]);

  return (
    <div className="screen">
      <main className="page" aria-labelledby="records-h" ref={page}>
        <div className="page-inner">
          <div className="section">
            <h1 id="records-h" className="page-title">{t.records.title}</h1>
            <nav aria-label={t.records.tabs}>
              <ul className={`tabs${mark ? " has-mark" : ""}`} ref={tabs}>
                {SECTIONS.map((s, i) => (
                  <li key={s}><Link className="tab" href={`/records/${s}`} data-tab={s} data-lit={s === lit || undefined}
                                    aria-label={`${SECTION_LABEL[s]}${s === "stock" && w.lowCount > 0 ? `, ${t.nav.low(w.lowCount)}` : ""}`}
                                    aria-current={s === section ? "page" : undefined}
                                    transitionTypes={i === at ? undefined : [i > at ? "part-next" : "part-prev"]}
                                    onClick={() => setAim(s)}>
                    <span className="tab-full">{SECTION_LABEL[s]}</span><span className="tab-short" aria-hidden="true">{t.records.short[s]}</span>{s === "stock" && w.lowCount > 0 ? <span className="soon">&nbsp;· {t.nav.low(w.lowCount)}</span> : null}
                  </Link></li>
                ))}
                {mark && <li className={`tab-mark `} style={mark} aria-hidden="true" />}
              </ul>
            </nav>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
