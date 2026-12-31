"use client";
import { MessageCircle } from "lucide-react";

import { t } from "@/lib/strings/en";

/** wa.me link with the drafted text. With a saved 10-digit number it opens that
 *  chat; without one, WhatsApp asks who to send it to. WhatsApp opens with the
 *  message typed in; the owner presses send there. Cashflow Copilot never sends. */
export function whatsappLink(text: string, phone?: string | null): string {
  const digits = (phone ?? "").replace(/\D/g, "");
  const to = digits.length === 10 ? `91${digits}` : digits.length === 12 && digits.startsWith("91") ? digits : "";
  return `https://wa.me/${to}?text=${encodeURIComponent(text)}`;
}

export function WhatsAppButton({ text, phone, party, words = t.chat }: {
  text: string; phone?: string | null; party?: string; words?: Pick<typeof t.chat, "whatsapp" | "whatsappTo">;
}) {
  const direct = Boolean((phone ?? "").replace(/\D/g, "").length >= 10);
  return (
    <a className="btn btn-primary btn-sm" href={whatsappLink(text, phone)} target="_blank" rel="noopener noreferrer"
       aria-label={direct && party ? words.whatsappTo(party) : words.whatsapp}>
      <MessageCircle aria-hidden="true" />{words.whatsapp}
    </a>
  );
}
