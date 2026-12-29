// Chat in Hinglish (Settings → Reply language, or the switch at the top of Chat).
// Only the conversation changes: the bot's replies, the entry slip and the chips.
// Always "aap" (kijiye, dekhiye), never "tum" (karo, dekho). Other screens stay English.
import { t } from "@/lib/strings/en";

export type ReplyLang = "en" | "hinglish";

export const hi = {
  chat: {
    ...t.chat,
    emptyTitle: "Namaste ji. Aaj kya dekhna hai ya kya likhna hai?",
    emptyHelp: "Jawab aapki dukaan ke khaate se aate hain. Koi line dabaiye, ya apne shabdon mein likhiye.",
    retry: "Phir se try kijiye",
    working: "Aapke records dekh raha hoon…",
    jump: "Neeche jaiye",
    copyReminder: "Reminder copy kijiye",
    shareReminder: "Reminder share kijiye",
    figures: (n: number) => `Aapke data se figures · ${n} lookup`,
    couldNotAnswer: "Jawab nahi mil paaya.",
    notSaved: "Save nahi hua.",
    cancelled: "Cancel kar diya. Kuch save nahi hua.",
    checkSlip: "Entry check kijiye aur save karne ke liye Confirm dabaiye.",
    answer: "Jawab:",
    workingAnnounce: "Aapka jawab taiyaar ho raha hai",
  },
  suggestions: {
    ...t.suggestions,
    setupCheck: ["Aap kya kya kar sakte hain?", "Apne items kaise jodun?"],
    setupRecord: ["Naya item Sugar, 50 kg bags, 14 stock mein, reorder 10 par", "Naya grahak Sharma Stores 98765 43210",
                  "Sharma Stores ka purana baaki ₹12,000 hai"],
    check: ["Basmati rice kitna bacha hai?", "Kya kya mangwana hai?", "Kiska kitna baaki hai?", "Aaj kisse paise maangne hain?"],
    record: ["Patel Traders se 20 cartons Basmati rice aaye", "Sharma Stores ne ₹15,000 diye"],
    statement: ["Abhi mere paas kitna cash hai?", "Agle 60 din mein balance ₹5 lakh se neeche jaayega kya?",
                "Agar Acme 20 din der se de to?"],
    checkHelp: "Stock, baaki aur kisse paise maangne hain",
    recordHelp: "Parchi Confirm karne ke baad hi save hota hai",
  },
  today: { check: "Dekhiye", record: "Likhiye" },
  composer: { placeholder: "Poochiye, ya entry likhiye…" },
  slip: {
    ...t.slip,
    titles: {
      receive_goods: "Maal aaya", sell_goods: "Maal becha", payment_in: "Payment aaya", payment_out: "Payment kiya",
      cash_sale: "Bikri, paise abhi mile", expense: "Kharcha", add_party: "Naya grahak ya supplier",
      opening_due: "Pehle ka baaki", correction: "Sudhaar (correction)", add_item: "Naya item", import_rows: "Spreadsheet import",
    } as Record<string, string>,
    fallbackTitle: "Save karne wali entry",
    status: { open: "Abhi save nahi hua", saving: "Save ho raha hai…", saved: "Save ho gaya", cancelled: "Cancel kiya", failed: "Save nahi hua" },
    check: "Kripya check kar lijiye. Jab tak aap Confirm nahi dabayenge, khaate mein kuch nahi jaayega.",
    confirm: "Confirm karke save kijiye",
    cancel: "Cancel kijiye",
    saving: "Aapke khaate mein save ho raha hai…",
    savedAs: (id: string) => `Entry ${id} ke roop mein save hua`,
    saved: "Save ho gaya",
    cancelledNote: "Cancel kar diya. Kuch save nahi hua.",
    failedNote: "Save nahi hua. Neeche message dekhiye.",
    warning: "Dhyaan dijiye: ",
  },
  rows: { item: "Item", from: "Kisse", to: "Kisko", amount: "Rakam" },
  lang: { label: "Jawab ki bhasha", en: "English", hinglish: "Hinglish" },
};

/** The chat's words in the owner's reply language. */
export function chatText(lang: ReplyLang | undefined) {
  if (lang === "hinglish") return hi;
  return {
    chat: t.chat, suggestions: t.suggestions, today: { check: t.today.check, record: t.today.record },
    composer: { placeholder: t.composer.placeholder }, slip: t.slip,
    rows: { item: "Item", from: "From", to: "To", amount: "Amount" },
    lang: { label: "Reply language", en: "English", hinglish: "Hinglish" },
  };
}
