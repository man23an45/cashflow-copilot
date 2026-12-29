import { APP_URL, CONTACT_EMAIL } from "@/lib/config";
import { site, type Lang } from "@/lib/strings";

export function SiteFooter({ lang = "hi" }: { lang?: Lang }) {
  const en = site(lang);
  return (
    <footer className="site-footer">
      <div className="wrap site-footer-inner">
        <p className="wordmark"><span className="wordmark-coin" aria-hidden="true">₹</span><span>{en.brand.name}</span></p>
        <p>{en.footer.line}</p>
        {CONTACT_EMAIL ? <p><a href={`mailto:${CONTACT_EMAIL}`}>{en.footer.contact(CONTACT_EMAIL)}</a></p> : null}
        {APP_URL ? (
          <p><a href={`${APP_URL}/privacy`}>{en.footer.privacy}</a> · <a href={`${APP_URL}/terms`}>{en.footer.terms}</a></p>
        ) : null}
        <p className="fine">© {new Date().getFullYear()} {en.brand.name}</p>
      </div>
    </footer>
  );
}
