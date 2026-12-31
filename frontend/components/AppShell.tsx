"use client";

// One shell for every screen: the navigation sidebar on desktop, a top bar with
// a navigation drawer below 64rem (DESIGN.md §10, phone rules). Asking is one tap
// away from anywhere; the low-stock count always sits on Records.
import { BookOpen, House, Lightbulb, Menu, MessageSquare, SlidersHorizontal, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { chatText } from "@/lib/strings/hi";
import { DoneToast, UndoToast } from "@/components/UndoToast";
import { useWarmTabs } from "@/lib/shopData";
import { t } from "@/lib/strings/en";
import { accountsEnabled } from "@/lib/supabase";
import { useVisibleHeight } from "@/lib/viewport";
import { useWorkspace } from "@/lib/workspace";

const NAV = [
  { href: "/", label: t.nav.chat, Icon: MessageSquare, match: (p: string) => p === "/" || p.startsWith("/chat") },
  { href: "/today", label: t.nav.today, Icon: House, match: (p: string) => p.startsWith("/today") },
  { href: "/records/stock", label: t.nav.records, Icon: BookOpen, match: (p: string) => p.startsWith("/records") },
  { href: "/insights", label: t.nav.insights, Icon: Lightbulb, match: (p: string) => p.startsWith("/insights") },
  { href: "/settings", label: t.nav.settings, Icon: SlidersHorizontal, match: (p: string) => p.startsWith("/settings") },
];

function titleFor(path: string): string {
  return NAV.find((n) => n.match(path))?.label ?? t.app.name;
}

function NavPanel({ onNavigate, className, closeSlot }: { onNavigate?: () => void; className?: string; closeSlot?: ReactNode }) {
  const path = usePathname();
  const { lowCount, badge, provider, book, account } = useWorkspace();
  return (
    <aside className={`nav-panel ${className ?? ""}`} aria-label={t.app.name}>
      {closeSlot}
      <div className="nav-brand">
        <p className="name brand-row"><span className="brand-coin" aria-hidden="true">₹</span>{t.app.name}</p>
        {book && <p className="meta">{book.business}</p>}
      </div>
      <nav aria-label={t.nav.label}>
        <ul className="nav-list">
          {NAV.map(({ href, label, Icon, match }) => (
            <li key={href}>
              <Link href={href} className="nav-link" aria-current={match(path) ? "page" : undefined} onClick={onNavigate}>
                <Icon aria-hidden="true" strokeWidth={2} />
                <span>{label}</span>
                {href.startsWith("/records") && lowCount > 0 && <span className="nav-count">{t.nav.low(lowCount)}</span>}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <div className="nav-foot">
        {badge && <span className={`badge${provider === "rules" ? "" : " ai"}`}>{badge}</span>}
        {account.status === "signed" ? (
          <p>{account.email ? `${t.account.signedInAs(account.email)}. ` : ""}{t.footer.signed}</p>
        ) : (
          <p>{t.footer.device}</p>
        )}
        {account.status === "guest" && accountsEnabled && <Link href="/signin" className="btn-link" onClick={onNavigate}>{t.account.signIn}</Link>}
        <p>{t.footer.noAdvice}</p>
      </div>
    </aside>
  );
}

/** Phones: a tab bar under the thumb. Tablets and phones held sideways: a slim rail on the left.
 *  Desktop keeps the full sidebar (this is hidden there). Same five places, same order. */
function QuickNav({ onMenu }: { onMenu: () => void }) {
  const path = usePathname();
  const { lowCount } = useWorkspace();
  useWarmTabs();
  // the highlight answers the tap at once; the screen follows
  const [aim, setAim] = useState<string | null>(null);
  useEffect(() => { setAim(null); }, [path]);
  useEffect(() => { if (!aim) return; const id = setTimeout(() => setAim(null), 2500); return () => clearTimeout(id); }, [aim]);
  const at = NAV.findIndex((n) => n.match(path));
  const lit = aim ? NAV.findIndex((n) => n.href === aim) : at;
  return (
    <div className="quick-nav" style={{ "--at": lit } as CSSProperties}>
      <button type="button" className="quick-menu" aria-label={t.nav.menu} title={t.nav.menu} aria-haspopup="dialog" onClick={onMenu}>
        <Menu aria-hidden="true" />
      </button>
      <nav aria-label={t.nav.quick}>
        {lit >= 0 && <div className="quick-pill" aria-hidden="true"><span /></div>}
        <ul>
          {NAV.map(({ href, label, Icon, match }, i) => (
            <li key={href}>
              <Link href={href} aria-current={match(path) ? "page" : undefined} data-lit={i === lit || undefined}
                    transitionTypes={at < 0 || i === at ? undefined : [i > at ? "tab-next" : "tab-prev"]} onClick={() => setAim(href)}>
                <span className="quick-icon"><Icon aria-hidden="true" strokeWidth={2} />
                  {href.startsWith("/records") && lowCount > 0 && <span className="quick-count" aria-hidden="true">{lowCount}</span>}
                </span>
                <span>{label}</span>
                {href.startsWith("/records") && lowCount > 0 && <span className="sr-only">, {t.nav.low(lowCount)}</span>}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { lowCount, announce, undo, closeUndo, done, closeDone, settings } = useWorkspace();
  const drawerRef = useRef<HTMLDialogElement>(null);
  const menuRef = useRef<HTMLButtonElement>(null);
  useVisibleHeight();

  // close the drawer after navigating; native <dialog> gives focus trap + Escape
  useEffect(() => { drawerRef.current?.close(); }, [path]);
  const openDrawer = () => drawerRef.current?.showModal();
  const closeDrawer = () => { drawerRef.current?.close(); menuRef.current?.focus(); };

  return (
    <div className="app">
      <NavPanel className="desktop" />

      <header className="topbar">
        <button ref={menuRef} type="button" className="icon-btn" aria-label={t.nav.menu} aria-haspopup="dialog" onClick={openDrawer}>
          <Menu aria-hidden="true" />
        </button>
        <h1>{titleFor(path)}</h1>
        <Link href="/records/stock" className="btn btn-secondary btn-sm" aria-current={path.startsWith("/records") ? "page" : undefined}>
          <BookOpen aria-hidden="true" />
          {t.nav.records}{lowCount > 0 && <span className="topbar-low"> · {t.nav.low(lowCount)}</span>}
        </Link>
      </header>

      <dialog ref={drawerRef} className="drawer" aria-label={t.nav.label}
              onClick={(e) => { if (e.target === drawerRef.current) closeDrawer(); }}>
        <NavPanel onNavigate={() => drawerRef.current?.close()}
                  closeSlot={(
                    <button type="button" className="icon-round drawer-close" onClick={closeDrawer} aria-label={t.nav.close} title={t.nav.close}>
                      <X aria-hidden="true" />
                    </button>
                  )} />
      </dialog>

      <div className="app-main">{children}</div>
      <QuickNav onMenu={openDrawer} />

      <div className="sr-only" role="status" aria-live="polite">{announce}</div>
      <UndoToast item={undo} onClose={closeUndo} label={chatText(settings.replyLang).undo} />
      {!undo && <DoneToast text={done} onClose={closeDone} />}
    </div>
  );
}
