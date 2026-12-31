import Link from "next/link";

import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { site } from "@/lib/strings";

// A wrong or old link: say so in both languages and offer the way home.
export default function NotFound() {
  const hi = site("hi").notFound, en = site("en").notFound;
  return (
    <>
      <SiteHeader />
      <main id="main" className="band not-found">
        <div className="wrap">
          <h1 className="h-lg">{hi.title}</h1>
          <p className="lede">{hi.body}</p>
          <p><Link href="/" className="btn btn-solid btn-lg">{hi.home}</Link></p>
          <p className="muted" lang="en-IN">{en.title}. {en.body} <Link href="/en" className="text-link">{en.home}</Link></p>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
