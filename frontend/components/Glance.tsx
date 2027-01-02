"use client";

// The top of Today: what customers owe, large, then the three other figures of the morning. Every figure
// comes from /api/overview; the message to send is the same morning summary as before (/api/brief), and
// the app never sends it itself.
import { MessageCircle } from "lucide-react";
import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";

import { Amount } from "@/components/Amount";
import { CopyButton } from "@/components/CopyButton";
import { ShareButton } from "@/components/ShareButton";
import { whatsappLink } from "@/components/WhatsAppButton";
import type { Overview } from "@/lib/api";
import { useShopData } from "@/lib/shopData";
import { t } from "@/lib/strings/en";
import { chatText } from "@/lib/strings/hi";
import { lateClass } from "@/lib/urgency";
import { useWorkspace } from "@/lib/workspace";

function Cell({ href, job, label, value, sub, subClass }: { href: string; job: string; label: string; value: ReactNode; sub?: string; subClass?: string }) {
  return (
    <li className={`glance-${job}`}>
      <Link href={href}>
        <span className="meta">{label}</span>
        <strong>{value}</strong>
        {sub && <span className={`meta ${subClass ?? ""}`}>{sub}</span>}
      </Link>
    </li>
  );
}

export function Glance({ o, a, mirror }: { o: Overview; a: NonNullable<Overview["attention"]>; mirror: boolean }) {
  const { ask, busy, settings } = useWorkspace();
  const { data: brief } = useShopData("brief", 150);
  const words = chatText(settings.replyLang);
  const s = words.glance;
  const d = a.dues;
  const late = d.to_collect_overdue_count;
  const longest = d.to_collect_oldest_days ?? Math.max(late ? 1 : 0, ...a.follow_ups.map((f) => f.days_overdue));
  const out = a.low_stock.filter((r) => Number(r.quantity) === 0).length;       // the list names the emptiest first
  const soldToday = !!o.today && Number(o.today.sales_total.value) > 0;
  const sold = soldToday ? o.today!.sales_total : o.yesterday?.sales_total;
  return (
    <section className="section glance" aria-labelledby="glance-h">
      <div>
        <h2 id="glance-h">{s.toCollect}</h2>
        {/* a long figure gets smaller instead of leaving the screen */}
        <p className="figure" style={{ "--n": d.to_collect.display.length } as CSSProperties}><Amount>{d.to_collect.display}</Amount></p>
        <p className="glance-late">{late ? <><span className={lateClass(longest)}>{s.pastDue(d.to_collect_overdue.display)}</span> · {s.bills(late)}</> : s.noneLate}</p>
      </div>
      <div className="glance-do">
        {a.follow_up_count > 0 && <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void ask(s.callAsk, "suggestion")}>{s.call}</button>}
        {brief && <a className={`btn ${a.follow_up_count > 0 ? "btn-quiet" : "btn-secondary"}`} href={whatsappLink(brief.text)} target="_blank" rel="noopener noreferrer"><MessageCircle aria-hidden="true" />{s.send}</a>}
      </div>
      <ul className="glance-row">
        <Cell href="/records/stock" job="stock" label={s.low} value={s.items(a.low_stock_count)} sub={out ? s.out(out) : undefined} subClass="low" />
        <Cell href="/records/parties" job="pay" label={s.toPay} value={<Amount>{d.to_pay.display}</Amount>} sub={d.to_pay_overdue_count ? s.late(d.to_pay_overdue_count) : undefined} subClass={lateClass(d.to_pay_oldest_days ?? 1)} />
        {!mirror && sold && <Cell href="/records/entries" job="sold" label={soldToday ? s.soldToday : s.soldYesterday} value={<Amount>{sold.display}</Amount>} />}
      </ul>
      {brief && (
        <details className="brief-full">
          <summary>{s.show}</summary>
          <pre className="brief-text">{brief.text}</pre>
          <div className="msg-footer"><ShareButton text={brief.text} label={t.common.share} /><CopyButton text={brief.text} /></div>
        </details>
      )}
    </section>
  );
}
