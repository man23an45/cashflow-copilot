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
    whatsapp: "WhatsApp par bhejiye",
    whatsappTo: (party: string) => `${party} ko WhatsApp par bhejiye`,
    copy: "Copy kijiye", copied: "Copy ho gaya", copyFailed: "Copy nahi hua",
    figures: "Hisaab dekhiye",
    stillWorking: "Thoda aur samay lag raha hai…",
    remind: (party: string) => `${party} ko reminder`, askReminder: (party: string) => `${party} ko yaad dila do`,
    remindGroup: "Reminder likhiye", tryThese: "Inmein se kuch poochiye", newChat: "Nayi chat",
    newConversation: "Nayi baatcheet shuru ki.",
    didntGet: "Ye main samajh nahi paaya. Kya aap inmein se kuch poochna chahte the?", didntGetOld: "Ye main samajh nahi paaya.",
    needStatement: "Cash ke sawaal ke liye bank statement chahiye.", addStatement: "Statement jodiye",
    addParty: (name: string) => `${name} ko jodiye`, thenAsk: (q: string) => `Ab likhiye: “${q}”`, next: "Aage kya karein",
    draftReplaced: "Aapki likhi hui line badal gayi.",
    sampleShop: "Ye sample dukaan hai, iske figures asli nahi hain.",
    offline: "Server tak nahi pahunch paa rahe. Apna connection dekhiye aur phir try kijiye.",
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
    miss: { forecast: "Agle 30 din ka andaaza", spent: "Paisa kahan gaya?", cancelLast: "Pichhli entry cancel karni hai",
            owes: (p: string) => `${p} ka kitna baaki hai?`, remind: (p: string) => `${p} ko yaad dila do` },
    checkHelp: "Stock, baaki aur kisse paise maangne hain",
    recordHelp: "Parchi Confirm karne ke baad hi save hota hai",
  },
  today: { check: "Dekhiye", record: "Likhiye" },
  composer: { placeholder: "Poochiye ya likhiye…", hint: "Bhejne ke liye Enter · nayi line ke liye Shift + Enter" },
  undo: "Wapas laaiye",
  slip: {
    ...t.slip,
    titles: {
      receive_goods: "Maal aaya", sell_goods: "Maal becha", payment_in: "Payment aaya", payment_out: "Payment kiya",
      cash_sale: "Bikri, paise abhi mile", expense: "Kharcha", add_party: "Naya grahak ya supplier",
      opening_due: "Pehle ka baaki", correction: "Sudhaar (correction)", add_item: "Naya item", import_rows: "Spreadsheet import",
      sales_return: "Grahak ki wapsi", purchase_return: "Supplier ko wapsi", stock_loss: "Nuksaan", own_use: "Ghar ke liye",
    } as Record<string, string>,
    fallbackTitle: "Save karne wali entry",
    status: { open: "Abhi save nahi hua", saving: "Save ho raha hai…", saved: "Save ho gaya", cancelled: "Cancel kiya", failed: "Save nahi hua",
              waiting: "Signal ka intezaar", duplicate: "Dobara save nahi kiya" },
    waitingNote: "Connection nahi hai, isliye ye abhi khaate mein nahi gaya. Ye is phone par rakha hai aur signal aate hi apne aap chala jaayega. Ye page khula rakhiye ya baad mein wapas aaiye.",
    check: "Kripya check kar lijiye. Jab tak aap Confirm nahi dabayenge, khaate mein kuch nahi jaayega.",
    confirm: "Confirm karke save",
    cancel: "Cancel",
    againYes: "Haan, phir se save",
    againNo: "Nahi, rehne dijiye",
    saving: "Aapke khaate mein save ho raha hai…",
    change: "Badaliye", addPrice: "Rate jodiye",
    noPrice: "Rakam nahi likhi hai. Sirf stock kam hoga, udhaar nahi judega.",
    cancelEntry: "Entry cancel kijiye", keepEntry: "Rehne dijiye", kept: "Entry rakhi hai", keptNote: "Entry waisi hi hai. Kuch nahi badla.",
    checkCancel: "Kripya check kar lijiye. Jab tak aap “Entry cancel kijiye” nahi dabayenge, kuch nahi badlega.",
    wrong: "Galat hai? Cancel kijiye", rightOne: "Sahi entry likhiye",
    savedAs: (id: string) => `Entry ${id} ke roop mein save hua`,
    saved: "Save ho gaya",
    cancelledNote: "Cancel kar diya. Kuch save nahi hua.",
    failedNote: "Save nahi hua. Neeche message dekhiye.",
    warning: "Dhyaan dijiye: ",
  },
  rows: { item: "Item", from: "Kisse", to: "Kisko", amount: "Rakam" },
  lang: { label: "Jawab ki bhasha", en: "English", hinglish: "Hinglish" },
  waiting: (n: number) => `${n} entry signal ka intezaar kar rahi hai`,
  learn: { button: "Ise sikhne mein madad kijiye", help: "Ye ek message team ko bhejta hai, taaki app ye shabd samajhna seekhe.",
           sent: "Bhej diya. Dhanyavaad!", failed: "Nahi bhej paaye. Baad mein try kijiye." },
};

/** The chat's words in the owner's reply language. */
export function chatText(lang: ReplyLang | undefined) {
  if (lang === "hinglish") return hi;
  return {
    chat: t.chat, suggestions: t.suggestions, today: { check: t.today.check, record: t.today.record },
    composer: { placeholder: t.composer.placeholder, hint: t.composer.hint }, undo: t.common.undo, slip: t.slip,
    rows: { item: "Item", from: "From", to: "To", amount: "Amount" },
    lang: { label: "Reply language", en: "English", hinglish: "Hinglish" },
    waiting: (n: number) => n === 1 ? "1 entry waiting for signal" : `${n} entries waiting for signal`,
    learn: { button: "Help it learn", help: "Sends this one message to the team so the app learns this wording.",
             sent: "Sent. Thank you!", failed: "Couldn't send. Try again later." },
  };
}
