import Link from "next/link";

import { APP_URL } from "@/lib/config";
import { en } from "@/lib/strings/en";

// Header: a small painted wordmark, section links, and the two ways in.
export function SiteHeader() {
  return (
    <header className="site-header">
      <div className="wrap site-header-inner">
        <Link href="/" className="wordmark" aria-label={en.brand.name}>
          <span className="wordmark-coin" aria-hidden="true">₹</span>
          <span className="wordmark-long">{en.brand.name}</span><span className="wordmark-short" aria-hidden="true">{en.brand.short}</span>
        </Link>
        <nav aria-label={en.nav.label} className="site-nav">
          <a href="/#demo">{en.nav.demo}</a>
          <a href="/#day">{en.nav.day}</a>
          <a href="/#works">{en.nav.works}</a>
          <a href="/#trust">{en.nav.trust}</a>
          <a href="/#faq">{en.nav.faq}</a>
        </nav>
        <div className="site-header-actions">
          {APP_URL ? <a className="btn btn-chalk btn-sm hide-sm" href={APP_URL}>{en.nav.openApp}</a> : null}
          <Link href="/#join" className="btn btn-sign btn-sm">{en.nav.join}</Link>
        </div>
      </div>
    </header>
  );
}
