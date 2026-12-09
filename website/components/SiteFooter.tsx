import { CONTACT_EMAIL } from "@/lib/config";
import { en } from "@/lib/strings/en";

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <p className="brand-name">{en.brand.name}</p>
        <p className="meta">{en.footer.line}</p>
        <p className="meta">{en.footer.privacy}</p>
        {CONTACT_EMAIL ? <p className="meta"><a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a></p> : null}
        <p className="meta">{en.footer.copyright(new Date().getFullYear())}</p>
      </div>
    </footer>
  );
}
