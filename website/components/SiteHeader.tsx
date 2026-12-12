import Link from "next/link";

import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";

// Header: brand, anchors to the page sections, and the primary CTA.
export function SiteHeader() {
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link href="/" className="brand" aria-label={en.brand.name}>
          <span className="brand-mark" aria-hidden="true">₹</span>
          <span className="brand-name">{en.brand.short}</span>
        </Link>
        <nav aria-label={en.nav.label} className="site-nav">
          <a href="#how-it-works">{en.nav.how}</a>
          <a href="#features">{en.nav.features}</a>
          <a href="#privacy">{en.nav.trust}</a>
        </nav>
        <div className="site-header-actions">
          {APP_URL ? (
            <a className="btn btn-link-quiet" href={APP_URL}>{en.nav.signIn}</a>
          ) : null}
          <Link href="/register" className="btn btn-primary">{en.nav.getStarted}</Link>
        </div>
      </div>
    </header>
  );
}
