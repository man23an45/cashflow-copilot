import Link from "next/link";

import { APP_URL } from "@/lib/config";
import { site, type Lang } from "@/lib/strings";

// Header: a small painted wordmark, section links, the site-language switch, and the two ways in.
// Hinglish lives at / and English at /en; the switch is two links, so each page has its own address.
export function SiteHeader({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  const home = en.base === "/" ? "/" : `${en.base}`;
  const at = (hash: string) => `${home === "/" ? "" : home}/#${hash}`.replace("//#", "/#");
  const sw = en.switcher;
  return (
    <header className="site-header">
      <div className="wrap site-header-inner">
        <Link href={home} className="wordmark" aria-label={en.brand.name}>
          <span className="wordmark-coin" aria-hidden="true">₹</span>
          <span className="wordmark-long">{en.brand.name}</span><span className="wordmark-short" aria-hidden="true">{en.brand.short}</span>
        </Link>
        <nav aria-label={en.nav.label} className="site-nav">
          <a href={at("try")}>{en.nav.demo}</a>
          <a href={at("day")}>{en.nav.day}</a>
          <a href={at("works")}>{en.nav.works}</a>
          <a href={at("trust")}>{en.nav.trust}</a>
          <a href={at("faq")}>{en.nav.faq}</a>
        </nav>
        <div className="site-header-actions">
          <nav className="lang-switch" aria-label={sw.label}>
            {/* plain links: a full page load, so the scroll animations start fresh in the other language */}
            <a href={sw.hiHref} hrefLang="hi-Latn" lang="hi-Latn" aria-current={lang === "hi" ? "page" : undefined}>{sw.hinglish}</a>
            <a href={sw.enHref} hrefLang="en" lang="en" aria-current={lang === "en" ? "page" : undefined}>{sw.english}</a>
          </nav>
          {APP_URL ? <a className="nav-link hide-sm" href={APP_URL}>{en.nav.openApp}</a> : null}
          <Link href={at("join")} className="btn btn-cta btn-sm header-join" aria-label={en.nav.join}><span className="join-long">{en.nav.join}</span><span className="join-short" aria-hidden="true">{en.nav.joinShort}</span></Link>
        </div>
      </div>
    </header>
  );
}
