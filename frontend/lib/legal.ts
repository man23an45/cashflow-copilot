// Privacy notice and pilot terms (Notion #35). Plain language, true to what the app does
// today. Keep in step with the code: storage (Supabase, Mumbai), hosting (Vercel, Mumbai),
// sign-in email (Brevo), AI only when AI_FOR_ACCOUNTS is on. Under legal review before launch.
import { SUPPORT_EMAIL } from "@/lib/config";

export type LegalSection = { heading: string; body: string[] };
export type LegalDoc = { title: string; updated: string; lead: string; sections: LegalSection[] };

export const LEGAL_UPDATED = "24 December 2026";

export const privacy: LegalDoc = {
  title: "Privacy notice",
  updated: LEGAL_UPDATED,
  lead: "Cashflow Copilot keeps your shop's book so it can answer your money questions. This notice says what we keep, why, where it is stored, and how to get it removed.",
  sections: [
    { heading: "What we keep", body: [
      "Your account: your email address, and your name or mobile number if you add them.",
      "Your shop's book: items and stock, customers and suppliers with any phone numbers you add, dues, every entry you confirm, and corrections.",
      "Bank and UPI statements you upload, and files you import from apps such as Khatabook, Vyapar or Tally.",
      "Your chat with the assistant, so it shows on your other devices.",
      "Basic technical records our hosting and database providers keep to run the service and keep it safe, such as the time of a request and the device's IP address.",
      "During the pilot, counts of how the app is used, such as whether a message was answered or typed or spoken. These counts never include what you wrote.",
      "Anything you send us through Send feedback in Settings.",
    ] },
    { heading: "If you use the app without signing in", body: [
      "Your records stay on your device. Each message you send is answered by our server and not kept there.",
    ] },
    { heading: "Why we keep it", body: [
      "To keep your book and show it on any device you sign in on.",
      "To answer your questions and prepare entries for you to confirm.",
      "To send your sign-in codes.",
      "To fix problems and to learn, during the pilot, which parts help shops and which don't.",
      "We don't sell your data, show ads, or use it for anything else.",
    ] },
    { heading: "Your customers' and suppliers' details", body: [
      "You decide what to record about the people you do business with. We store it only to run your book. Reminder messages are drafts: you send them yourself from your own WhatsApp, and we never message anyone.",
    ] },
    { heading: "Where it is stored and who handles it", body: [
      "Supabase stores your account and your shop's book, in Mumbai, India.",
      "Vercel runs the app and its server, in Mumbai, India.",
      "Brevo sends sign-in code emails, and sees your email address to do it.",
      "Signed-in shops are answered by our own rules, with no AI provider. If we turn on an AI provider for accounts, we will use only a paid plan that does not train on your data, tell you which one in this notice, and send it only the message and the figures needed to answer it.",
    ] },
    { heading: "Who can see your shop", body: [
      "You, and the staff or accountant you invite. Staff can record entries; an accountant can only read. You can remove anyone in Settings. We look at your records only if you ask us for help or to keep the service secure.",
    ] },
    { heading: "How long we keep it", body: [
      "As long as your account is open. When you delete your account in Settings, your shops and everything in them are deleted straight away. Copies in our providers' backups are removed when those backups expire.",
    ] },
    { heading: "Your choices and rights", body: [
      "See and download your records: Records and Export in the app.",
      "Correct an entry: ask the assistant to undo it, and enter it again.",
      "Delete your account and your shop: Settings, Delete my account.",
      `Ask a question or make a complaint: email ${SUPPORT_EMAIL}. We reply within 7 days. You can also complain to the Data Protection Board of India.`,
    ] },
    { heading: "Children", body: ["Cashflow Copilot is for shop owners and their staff aged 18 or over."] },
    { heading: "Changes", body: ["If this notice changes, the app will tell you before the change takes effect. This is the pilot version, under legal review."] },
  ],
};

export const terms: LegalDoc = {
  title: "Pilot terms",
  updated: LEGAL_UPDATED,
  lead: "These terms cover the free pilot of Cashflow Copilot. By signing in you agree to them and to the privacy notice.",
  sections: [
    { heading: "The pilot", body: [
      "The pilot is free. We may change, pause or end it, and will tell you in the app first. Paid plans, if any, will start only after you choose one.",
    ] },
    { heading: "What Cashflow Copilot is, and isn't", body: [
      "It is a helper for keeping track of stock, dues and cash, and for answering questions about your own records. It is not accounting, tax, legal or investment advice, and it doesn't replace your accountant or CA.",
      "Figures come from your records and the statements you add. If those are wrong or missing, its answers will be too. Check anything important before you act on it.",
    ] },
    { heading: "Your part", body: [
      "Nothing is saved until you press Confirm, so check each entry before you confirm it.",
      "Only record people's details for running your business, and keep them accurate.",
      "Keep your sign-in email to yourself, and remove staff who no longer work with you.",
      "Don't use the app for anything unlawful or to harm others.",
    ] },
    { heading: "Your data", body: [
      "Your records are yours. You can export them or delete your account at any time, as the privacy notice explains.",
    ] },
    { heading: "Feedback", body: [
      "During the pilot we may ask how it's going. Your answers help decide what to build next; you don't have to give them.",
    ] },
    { heading: "Responsibility", body: [
      "We work to keep the app correct and available, but during the pilot it is provided as it is. As far as the law allows, we are not responsible for decisions made using its answers or for losses from the service being unavailable.",
    ] },
    { heading: "Questions", body: [`Email ${SUPPORT_EMAIL}. These terms are governed by the laws of India.`] },
  ],
};
