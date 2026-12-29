"""Replies in Hinglish, when the shop chooses it (Settings → Reply language).

Every figure still comes from tested Python: this only changes the words around them, at the
very end, after the reply is built, its outcome is worked out and its numbers are checked. Each
rule matches one whole line of an English reply and keeps the amounts, names, dates and entry
numbers it captured exactly as they were (tests/test_hinglish_replies.py checks that for every
reply the app gives). A line no rule knows stays in English, never half-translated.

We always speak to the shop owner as "aap" (kijiye, dekhiye, likhiye), never "tum".
The saved log, exports and the CA's files stay in English; only what is shown changes.
"""
from __future__ import annotations

import re
from typing import Callable

A = r"₹[\d,]+(?:\.\d+)?(?: lakh| crore)?"          # an amount, as the app writes it
N = r"[\d,]+(?:\.\d+)?"                              # a number
D = r"\d{1,2} [A-Z][a-z]{2}(?: \d{4})?"               # 14 Dec, 14 Dec 2026
DAYS = r"(?P<k>\d+) days?"

Repl = str | Callable[[re.Match], str]


def _spec(s: str | None) -> str:
    """(50 kg each) → (har ek 50 kg); (10 packs of 250 g) → (250 g ke 10 packs)."""
    if not s:
        return ""
    if m := re.fullmatch(r"(.+) each", s):
        return f" (har ek {m.group(1)})"
    if m := re.fullmatch(r"(\d+) packs of (.+)", s):
        return f" ({m.group(2)} ke {m.group(1)} packs)"
    return f" ({s})"


def _how(m: str) -> str:
    return {"cash": "cash mein", "UPI": "UPI se", "upi": "UPI se", "card": "card se",
            "bank transfer": "bank transfer se", "bank": "bank se"}.get(m, f"{m} se")


def _stock_rest(rest: str) -> str:
    out = []
    for part in re.findall(r"[^.]+\.?", rest):
        p = part.strip()
        if not p:
            continue
        if m := re.fullmatch(rf"Last movement: (?P<q>{N}) (?P<u>\S+) received from (?P<n>.+) on (?P<d>{D})\.", p):
            out.append(f"Pichhli entry: {m['d']} ko {m['n']} se {m['q']} {m['u']} aaye.")
        elif m := re.fullmatch(rf"Last movement: (?P<q>{N}) (?P<u>\S+) sold to (?P<n>.+) on (?P<d>{D})\.", p):
            out.append(f"Pichhli entry: {m['d']} ko {m['n']} ko {m['q']} {m['u']} beche.")
        elif m := re.fullmatch(rf"⚠ Below the reorder level of (?P<r>{N})\.", p):
            out.append(f"⚠ Reorder level {m['r']} se neeche.")
        else:
            out.append(p)
    return (" " + " ".join(out)) if out else ""


# (pattern for one whole line, after any "- " bullet) → Hinglish. Order matters: specific first.
RULES: list[tuple[str, Repl]] = [
    # ---- slips and saving -------------------------------------------------------------------
    (r"Please check this entry\. \*\*Nothing is saved until you press Confirm\.\*\*",
     "Kripya ye entry check kar lijiye. **Jab tak aap Confirm nahi dabayenge, kuch save nahi hoga.**"),
    (r"Date: (?P<d>.+)", r"Tareekh: \g<d>"),
    (r"They owe you after saving: (?P<a>.+)", r"Save karne ke baad inse lene honge: \g<a>"),
    (r"You owe them after saving: (?P<a>.+)", r"Save karne ke baad inhe dene honge: \g<a>"),
    (rf"Amount: (?P<a>{A}) by (?P<m>cash|UPI|card|bank transfer|bank)", lambda m: f"Rakam: {m['a']}, {_how(m['m'])}"),
    (r"Amount: (?P<a>.+)", r"Rakam: \g<a>"),
    (rf"Money received: (?P<a>{A}) by (?P<m>cash|UPI|card|bank transfer|bank)(?P<r>.*)",
     lambda m: f"Paise mile: {m['a']}, {_how(m['m'])}{m['r']}"),
    (r"Customer: walk-in", "Grahak: walk-in (counter)"),
    (r"Customer: (?P<n>.+) \(new\)", r"Grahak: \g<n> (naya)"),
    (r"Customer: (?P<n>.+)", r"Grahak: \g<n>"),
    (r"Applied to: (?P<x>.+)", r"Kis bill mein: \g<x>"),
    (r"Paid by: (?P<m>.+)", r"Kaise diya: \g<m>"),
    (r"Counter total with no items, so stock doesn't change\.",
     "Ye counter ki kul bikri hai, koi item nahi, isliye stock nahi badlega."),
    (r"Stock after saving: (?P<a>.+)", r"Save karne ke baad stock: \g<a>"),
    (rf"Sales invoice: (?P<x>.+) \(due in {DAYS}\)", r"Bikri ka bill: \g<x> (\g<k> din mein milna hai)"),
    (rf"Purchase bill: (?P<x>.+) \(due in {DAYS}\)", r"Kharid ka bill: \g<x> (\g<k> din mein dena hai)"),
    (rf"Goods received: (?P<q>{N}) (?P<u>\S+) of (?P<i>.+?)(?: \((?P<s>[^()]+)\))?",
     lambda m: f"Maal aaya: {m['i']}, {m['q']} {m['u']}{_spec(m['s'])}"),
    (rf"Goods sold: (?P<q>{N}) (?P<u>\S+) of (?P<i>.+?)(?: \((?P<s>[^()]+)\))?",
     lambda m: f"Maal becha: {m['i']}, {m['q']} {m['u']}{_spec(m['s'])}"),
    (r"From: (?P<n>.+)", r"Kisse: \g<n>"),
    (r"To: (?P<n>.+)", r"Kisko: \g<n>"),
    (rf"Payment made to (?P<n>.+): (?P<a>{A})", r"\g<n> ko payment kiya: \g<a>"),
    (rf"Payment received from (?P<n>.+): (?P<a>{A})", r"\g<n> se payment aaya: \g<a>"),
    (rf"⚠ This takes (?P<i>.+) below its reorder level of (?P<r>{N})",
     r"⚠ Isse \g<i> apne reorder level \g<r> se neeche chala jaayega"),
    (r"Stock and cash don't change; this only records money owed from before\.",
     "Stock aur cash nahi badlenge; ye sirf pehle ka baaki darj karta hai."),
    (r"Owes you from before: (?P<a>.+)", r"Pehle ka baaki (inse lena hai): \g<a>"),
    (r"You owe from before: (?P<a>.+)", r"Pehle ka baaki (inhe dena hai): \g<a>"),
    (r"Phone: not given \(add it later for WhatsApp reminders\)",
     "Phone: nahi diya (WhatsApp reminder ke liye baad mein jod dijiye)"),
    (r"New customer: (?P<n>.+)", r"Naya grahak: \g<n>"),
    (r"New supplier: (?P<n>.+)", r"Naya supplier: \g<n>"),
    (r"New item: (?P<n>.+)", r"Naya item: \g<n>"),
    (r"Counted in: (?P<u>.+)", r"Ginti: \g<u> mein"),
    (r"Stock in hand now: (?P<a>.+)", r"Abhi stock: \g<a>"),
    (r"Reorder level: not set \(you won't get low-stock alerts for it\)",
     "Reorder level: set nahi hai (iske liye kam-stock ka alert nahi aayega)"),
    (r"Reorder level: (?P<a>.+)", r"Reorder level: \g<a>"),
    (r"Category: (?P<c>.+)", r"Kharche ki category: \g<c>"),
    (r"You can undo the whole import later as one correction\.",
     "Poora import baad mein ek hi correction se wapas kiya ja sakta hai."),
    (r"From file: (?P<f>.+)", r"File: \g<f>"),
    (rf"New customers: (?P<a>{N}), new suppliers: (?P<b>{N})", r"Naye grahak: \g<a>, naye supplier: \g<b>"),
    (r"Old dues customers owe you: (?P<a>.+)", r"Grahakon ka purana baaki: \g<a>"),
    (r"Old dues you owe suppliers: (?P<a>.+)", r"Suppliers ka purana baaki: \g<a>"),
    (rf"New items: (?P<a>{N})", r"Naye items: \g<a>"),
    (r"Balances updated: (?P<a>.+)", r"Balance badle: \g<a>"),
    (rf"(?P<n>.+): customer, (?P<a>{A}) from before", r"\g<n>: grahak, pehle ka \g<a>"),
    (rf"(?P<n>.+): supplier, (?P<a>{A}) from before", r"\g<n>: supplier, pehle ka \g<a>"),
    (r"(?P<n>.+): customer", r"\g<n>: grahak"),
    (rf"(?P<n>.+): (?P<q>{N}) (?P<u>\S+) in stock, reorder at (?P<r>{N})", r"\g<n>: \g<q> \g<u> stock mein, reorder \g<r> par"),
    (rf"(?P<n>.+): (?P<q>{N}) (?P<u>\S+) in stock", r"\g<n>: \g<q> \g<u> stock mein"),
    (rf"(?P<n>.+): owes you (?P<a>{A}) → (?P<b>{A})", r"\g<n>: inse lena \g<a> → \g<b>"),
    (rf"(?P<n>.+): you owe (?P<a>{A}) → (?P<b>{A})", r"\g<n>: inhe dena \g<a> → \g<b>"),
    (rf"…and (?P<k>\d+) more, all shown in the preview\.", r"…aur \g<k>, sab preview mein dikh rahe hain."),
    (r"One-time move of your old balances from (?P<n>.+)\. After this, keep your book here\.",
     r"\g<n> se aapke purane baaki ka ek baar ka transfer. Iske baad apna khaata yahin rakhiye."),

    # ---- dues and reminders --------------------------------------------------------------
    (rf"Customers owe you \*\*(?P<a>{A})\*\* across (?P<k>\d+) unpaid invoices?:",
     r"Grahakon par aapke **\g<a>** baaki hain, \g<k> bills mein:"),
    (rf"\*\*(?P<n>.+?)\*\*: (?P<a>{A}) on (?P<i>\S+), due (?P<d>{D}) · {DAYS} overdue",
     r"**\g<n>**: \g<a>, \g<i> par, \g<d> tak dena tha · \g<k> din der"),
    (rf"\*\*(?P<n>.+?)\*\*: (?P<a>{A}) on (?P<i>\S+), due (?P<d>{D})",
     r"**\g<n>**: \g<a>, \g<i> par, dene ki tareekh \g<d>"),
    (rf"(?P<n>[^*:]+): (?P<a>{A}) on (?P<i>\S+), due (?P<d>{D}) · {DAYS} overdue",
     r"\g<n>: \g<a>, \g<i> par, \g<d> tak dena tha · \g<k> din der"),
    (rf"(?P<n>[^*:]+): (?P<a>{A}) on (?P<i>\S+), due (?P<d>{D})", r"\g<n>: \g<a>, \g<i> par, dene ki tareekh \g<d>"),
    (rf"You owe suppliers \*\*(?P<a>{A})\*\*:", r"Aapko suppliers ko **\g<a>** dene hain:"),
    (rf"You owe suppliers (?P<a>{A})\.", r"Aapko suppliers ko \g<a> dene hain."),
    (rf"Follow up with these customers today \((?P<a>{A}) in total\):",
     r"Aaj in grahakon se paise maangiye (kul \g<a>):"),
    (rf"\*\*(?P<n>.+?)\*\*: (?P<a>{A}) on (?P<i>\S+) \({DAYS} overdue\)", r"**\g<n>**: \g<a>, \g<i> par (\g<k> din der)"),
    (r"Say \*\*draft a reminder for <name>\*\* and I'll write a polite message for you to send\.",
     "**<naam> ko yaad dila do** likhiye, main aapke bhejne ke liye ek vinamra message likh dunga."),
    (rf"\*\*(?P<n>.+?)\*\* owes you \*\*(?P<a>{A})\*\*:", r"**\g<n>** par aapke **\g<a>** baaki hain:"),
    (rf"(?P<i>\S+) \((?P<d0>{D})\): (?P<a>{A}) of (?P<b>{A}), due (?P<d>{D}) · {DAYS} overdue",
     r"\g<i> (\g<d0>): \g<b> mein se \g<a> baaki, \g<d> tak dena tha · \g<k> din der"),
    (rf"(?P<i>\S+) \((?P<d0>{D})\): (?P<a>{A}) of (?P<b>{A}), due (?P<d>{D})",
     r"\g<i> (\g<d0>): \g<b> mein se \g<a> baaki, dene ki tareekh \g<d>"),
    (r"Here's a reminder for \*\*(?P<n>.+?)\*\* you can copy and send yourself \(I never send messages\):",
     r"**\g<n>** ke liye reminder taiyaar hai. Ise copy karke aap khud bhej dijiye (main khud koi message nahi bhejta):"),
    # the reminder itself goes to the customer: respectful, as a shop would write it
    (r"A gentle reminder that the following payment is pending with us:",
     "Aapse vinamra nivedan hai ki neeche diya gaya bhugtaan abhi baaki hai:"),
    (rf"(?P<i>\S+) dated (?P<d>{D}): (?P<a>{A}) \(due (?P<dd>{D})\)", r"\g<i>, \g<d> ka: \g<a> (dene ki tareekh \g<dd>)"),
    (rf"Total due: (?P<a>{A})\. Kindly arrange the payment at your earliest convenience\. Please ignore this if already paid\.",
     r"Kul baaki: \g<a>. Kripya apni suvidha anusaar jaldi bhugtaan kar dijiye. Agar bhugtaan ho chuka hai, to is message ko nazarandaaz kijiye."),
    (r"To pay by UPI: (?P<l>\S+)", r"UPI se bhugtaan ke liye: \g<l>"),
    (r"Thank you,", "Dhanyavaad,"),
    (r"(?P<n>.+) has no unpaid (?:bills|invoices) right now, so there's no invoice to apply this to\.",
     r"\g<n> ka abhi koi bill baaki nahi hai, isliye ye payment kisi bill mein nahi lag sakta."),
    (r"(?P<n>.+) has no unpaid invoices, so there's nothing to remind them about\.",
     r"\g<n> ka koi bill baaki nahi hai, isliye yaad dilane ki zaroorat nahi."),

    # ---- stock ----------------------------------------------------------------------------
    (rf"(?P<k>\d+) items? (?:is|are) below the reorder level:", r"\g<k> items reorder level se neeche hain:"),
    (rf"\*\*(?P<n>.+?)\*\*: (?P<q>{N}) (?P<u>\S+) left \(reorder at (?P<r>{N})\) · usually from (?P<s>.+)",
     r"**\g<n>**: \g<q> \g<u> bache hain (reorder \g<r> par) · aam taur par \g<s> se"),
    (rf"\*\*(?P<n>.+?)\*\*: (?P<q>{N}) (?P<u>\S+) left \(reorder at (?P<r>{N})\)",
     r"**\g<n>**: \g<q> \g<u> bache hain (reorder \g<r> par)"),
    (r"Nothing is below its reorder level\.", "Koi item reorder level se neeche nahi hai."),
    (rf"\*\*(?P<n>.+?)\*\*: (?P<q>{N}) (?P<u>\S+) in stock(?: \((?P<s>[^()]+)\))?\.(?P<rest>.*)",
     lambda m: f"**{m['n']}**: {m['q']} {m['u']} stock mein{_spec(m['s'])}.{_stock_rest(m['rest'])}"),
    (rf"(?P<i>.+) is counted in (?P<u>\S+?)(?: \((?P<s>[^()]+)\))?\. How many (?P=u)\?",
     lambda m: f"{m['i']} {m['u']} mein gina jaata hai{_spec(m['s'])}. Kitne {m['u']}?"),

    # ---- money: balance, forecast, what-if, summaries ---------------------------------------
    (rf"Your bank balance was \*\*(?P<a>{A})\*\* on (?P<d>{D}), the latest date in your statements\.",
     r"\g<d> ko aapka bank balance **\g<a>** tha (statement ki sabse nayi tareekh)."),
    (rf"Over the next (?P<k>\d+) days \(to (?P<d>{D})\) your balance is projected to go from (?P<a>{A}) to \*\*(?P<b>{A})\*\*\.",
     r"Agle \g<k> dinon mein (\g<d> tak) aapka balance \g<a> se **\g<b>** tak jaane ka andaaza hai."),
    (rf"Lowest point: \*\*(?P<a>{A})\*\* around (?P<d>{D})", r"Sabse kam: **\g<a>**, lagbhag \g<d> ko"),
    (rf"Lowest balance: \*\*(?P<a>{A})\*\* around (?P<d>{D}) \(normally (?P<b>{A})\)",
     r"Sabse kam balance: **\g<a>**, lagbhag \g<d> ko (aam taur par \g<b>)"),
    (rf"Balance on (?P<d>{D}): (?P<a>{A}) \(normally (?P<b>{A})\)", r"\g<d> ko balance: \g<a> (aam taur par \g<b>)"),
    (rf"Regular payments due: (?P<a>{A}); regular money expected: (?P<b>{A})",
     r"Niyamit bhugtaan dene hain: \g<a>; niyamit aamdani aani hai: \g<b>"),
    (rf"Estimate: irregular income and spending are averaged from (?P<k>\d+) days of history; recurring items on their usual dates\.",
     r"Andaaza: kabhi-kabhi wali aamdani aur kharche pichhle \g<k> din ke ausat se, aur niyamit items unki aam tareekhon par."),
    (rf"\*\*Added planned payment of (?P<a>{A}) on (?P<d>{D})\.\*\* Over the next (?P<k>\d+) days:",
     r"**\g<d> ko \g<a> ka planned bhugtaan joda.** Agle \g<k> dinon mein:"),
    (rf"\*\*Added planned receipt of (?P<a>{A}) on (?P<d>{D})\.\*\* Over the next (?P<k>\d+) days:",
     r"**\g<d> ko \g<a> ki planned aamdani jodi.** Agle \g<k> dinon mein:"),
    (rf"\*\*Delayed (?P<n>.+?) by (?P<j>\d+) days\.\*\* Over the next (?P<k>\d+) days:",
     r"**\g<n> ko \g<j> din aage kiya.** Agle \g<k> dinon mein:"),
    (rf"\*\*Your balance stays positive\*\* \(lowest about (?P<a>{A})\)\. Whether that's comfortable depends on the cash buffer you want to keep\. (?P<rest>.+)",
     lambda m: f"**Aapka balance plus mein rehta hai** (sabse kam lagbhag {m['a']}). Ye kaafi hai ya nahi, ye is par nirbhar hai "
               f"ki aap kitna cash bachaakar rakhna chahte hain. {translate_line(m['rest'])}"),
    (rf"For \*\*(?P<p>.+?)\*\*: money in \*\*(?P<a>{A})\*\*, money out \*\*(?P<b>{A})\*\*, so cash grew by \*\*(?P<c>{A})\*\*\.",
     r"**\g<p>**: aaye **\g<a>**, gaye **\g<b>**, yaani cash **\g<c>** badha."),
    (rf"For \*\*(?P<p>.+?)\*\*: money in \*\*(?P<a>{A})\*\*, money out \*\*(?P<b>{A})\*\*, so cash fell by \*\*(?P<c>{A})\*\*\.",
     r"**\g<p>**: aaye **\g<a>**, gaye **\g<b>**, yaani cash **\g<c>** ghata."),
    (r"Biggest spending areas:", "Sabse bade kharche:"),
    (rf"Closing balance: (?P<a>{A})\.", r"Aakhri balance: \g<a>."),
    (rf"Your regular monthly payments add up to about \*\*(?P<a>{A})\*\*\.",
     r"Aapke har mahine ke niyamit bhugtaan lagbhag **\g<a>** hain."),
    (rf"(?P<n>.+): (?P<a>{A}) \(varies\), next around (?P<d>{D})", r"\g<n>: \g<a> (badalta rehta hai), agla lagbhag \g<d> ko"),
    (rf"(?P<n>.+): (?P<a>{A}), next around (?P<d>{D})", r"\g<n>: \g<a>, agla lagbhag \g<d> ko"),
    (rf"Regular money coming in: about \*\*(?P<a>{A})\*\* a month from (?P<n>.+)\.",
     r"Niyamit aamdani: har mahine lagbhag **\g<a>**, in se: \g<n>."),
    (rf"You received \*\*(?P<a>{A})\*\* across (?P<k>\d+) payments in \*\*(?P<p>.+?)\*\*\. Most recent:",
     r"**\g<p>** mein aapko \g<k> payments mein **\g<a>** mile. Sabse naye:"),
    (rf"You spent \*\*(?P<a>{A})\*\* across (?P<k>\d+) payments in \*\*(?P<p>.+?)\*\*\. Most recent:",
     r"**\g<p>** mein aapne \g<k> payments mein **\g<a>** kharch kiye. Sabse naye:"),
    (r"Largest amounts received for \*\*(?P<p>.+?)\*\*:", r"**\g<p>** mein sabse badi aamdani:"),
    (r"Largest amounts paid out for \*\*(?P<p>.+?)\*\*:", r"**\g<p>** mein sabse bade bhugtaan:"),
    (r"Tell me what to change, for example: \*\*what if Acme pays (?P<a>\d+) days late\?\*\*, \*\*what if I stop the Google subscription\?\*\* or \*\*what if I spend (?P<b>" + A + r") on (?P<d>" + D + r")\?\*\*",
     r"Bataiye kya badalna hai, jaise: **agar Acme \g<a> din der se de to?**, **agar main Google subscription band kar doon to?** ya **agar main \g<d> ko \g<b> kharch karoon to?**"),
    (r"Upload a bank statement too if you want cash-flow forecasts\.",
     "Cash-flow ka andaaza chahiye to bank statement bhi upload kijiye."),

    # ---- today ------------------------------------------------------------------------------
    (rf"Nothing recorded today yet\. Record a sale like \*\*Sold (?P<a>{A}) cash\*\* or an expense like \*\*Paid (?P<b>{A}) electricity bill\*\*\.",
     r"Aaj abhi tak kuch darj nahi hua. Bikri aise likhiye: **aaj galla \g<a> ka hua**, ya kharcha: **light bill \g<b> bhar diya**."),
    (rf"How much was the other expense\? For example \*\*Paid (?P<a>{A}) electricity bill\*\*\.",
     r"Doosra kharcha kitne ka tha? Jaise **light bill \g<a> bhar diya**."),
    (r"How much does who owe you\?", "Kaun aapko kitna deta hai? Kripya naam aur rakam likhiye."),
    (r"There's no entry to cancel yet\.", "Abhi cancel karne ke liye koi entry nahi hai."),

    # ---- help, greetings, out of scope -----------------------------------------------------
    (r"I'm in free mode \(no AI\), so I understand questions like these:",
     "Abhi main free mode mein hoon (bina AI ke), isliye aise sawaal samajhta hoon:"),
    (r"\*\*How much cash do I have\?\*\*", "**Mere paas kitna cash hai?**"),
    (r"\*\*How did November go\?\*\* or \*\*summary of last month\*\*", "**November kaisa raha?** ya **pichhle mahine ka hisaab**"),
    (r"\*\*What were my biggest expenses\?\*\* / \*\*Who paid me\?\*\*", "**Sabse bade kharche kya the?** / **Kisne paise diye?**"),
    (r"\*\*How much did I spend on salaries\?\*\* \(or rent, GST, marketing…\)",
     "**Salary par kitna kharcha hua?** (ya rent, GST, marketing…)"),
    (r"\*\*What are my recurring payments\?\*\*", "**Har mahine ke fixed kharche kya hain?**"),
    (rf"\*\*Forecast the next (?P<k>\d+) days\*\* / \*\*Will I run short below (?P<a>{A})\?\*\*",
     r"**Agle \g<k> din ka andaaza** / **Kya balance \g<a> se neeche jaayega?**"),
    (rf"\*\*What if Acme pays (?P<k>\d+) days late\?\*\* / \*\*What if I spend (?P<a>{A}) on (?P<d>{D})\?\*\*",
     r"**Agar Acme \g<k> din der se de to?** / **Agar main \g<d> ko \g<a> kharch karoon to?**"),
    (r"Namaste! I can help with your stock and payments\. Try:",
     "Namaste! Main aapke stock aur payments mein madad kar sakta hoon. Aise poochiye:"),
    (r"I can help with your stock and payments\. Try:", "Main aapke stock aur payments mein madad kar sakta hoon. Aise poochiye:"),
    (r"\*\*How much (?P<i>.+) is left\?\*\*", r"**\g<i> kitna bacha hai?**"),
    (r"\*\*Which items are running low\?\*\*", "**Kya kya mangwana hai?**"),
    (rf"\*\*Record (?P<q>{N}) (?P<u>\S+) received from (?P<n>.+?)\*\*", r"**\g<n> se \g<q> \g<u> aaye**"),
    (rf"\*\*Record (?P<a>{A}) received from (?P<n>.+?)\*\*", r"**\g<n> ne \g<a> diye**"),
    (r"\*\*Who has unpaid invoices\?\*\* / \*\*Who should I follow up with today\?\*\*",
     "**Kiska kitna baaki hai?** / **Aaj kisse paise maangne hain?**"),
    (r"\*\*Draft a reminder for (?P<n>.+?)\*\*", r"**\g<n> ko yaad dila do**"),
    (r"That's outside what I can help with\. I stick to your stock, payments and cash flow, and I don't give tax, legal or investment advice \(for those, please check with your CA or advisor\)\.",
     "Maaf kijiye, ye mere kaam ke daayre se baahar hai. Main sirf aapke stock, payments aur cash flow mein madad karta hoon, "
     "aur tax, legal ya investment ki salah nahi deta (uske liye kripya apne CA ji ya salahkar se baat kijiye)."),
    (r"Here's what I can do:", "Main ye kar sakta hoon:"),
    (r"\*\*Stock:\*\* “How much (?P<i>.+) is left\?”, “Which items are running low\?”",
     r"**Stock:** “\g<i> kitna bacha hai?”, “Kya kya mangwana hai?”"),
    (rf"\*\*Record entries:\*\* “Record (?P<q>{N}) (?P<u>\S+) received from (?P<n>.+?)”, “Record (?P<a>{A}) received from (?P<m>.+?)”",
     r"**Entry:** “\g<n> se \g<q> \g<u> aaye”, “\g<m> ne \g<a> diye”"),
    (r"\*\*Payments:\*\* “Who has unpaid invoices\?”, “Who should I follow up with today\?”",
     "**Payments:** “Kiska kitna baaki hai?”, “Aaj kisse paise maangne hain?”"),

    # ---- the "one book" rule --------------------------------------------------------------
    (r"Your main book is in (?P<a>.+?), so I don't save entries here; that would make a second book that can drift\. Please record it in (?P=a), then share a fresh report here \(Records → Parties → Update balances from (?P=a)\)\. To keep your book here instead, change it in Settings → Where you keep your books\.",
     r"Aapka main khaata \g<a> mein hai, isliye main yahan entry save nahi karta; warna ek doosra khaata ban jaayega jo alag ho sakta hai. Kripya ise \g<a> mein darj kijiye, phir yahan nayi report share kijiye (Records → Parties → Update balances from \g<a>). Agar khaata yahin rakhna hai, to Settings → Where you keep your books mein badal dijiye."),

    # ---- the AI or a setup problem ---------------------------------------------------------
    (r"\(The AI's usage limit has been reached for now, so this answer comes from free mode\.\)",
     "(Abhi AI ki limit poori ho gayi hai, isliye ye jawab free mode se hai.)"),
    (r"\(The AI service didn't respond, so this answer comes from free mode\.\)",
     "(AI service ne jawab nahi diya, isliye ye jawab free mode se hai.)"),

    # ---- what the ledger can say instead of a slip -------------------------------------------
    (r"Please give the quantity as a number\.", "Kripya quantity number mein likhiye."),
    (r"The quantity must be more than zero\.", "Quantity zero se zyada honi chahiye."),
    (r"That quantity looks too large\. Please check it\.", "Ye quantity bahut zyada lag rahi hai. Kripya check kar lijiye."),
    (r"Please give the amount as a number in rupees\.", "Kripya rakam rupaye mein, number mein likhiye."),
    (r"The amount must be more than zero\.", "Rakam zero se zyada honi chahiye."),
    (r"That amount looks too large\. Please check it\.", "Ye rakam bahut zyada lag rahi hai. Kripya check kar lijiye."),
    (r"That date is in the future\. Entries record what has already happened\.",
     "Ye tareekh aage ki hai. Entry sirf usi ki hoti hai jo ho chuka hai."),
    (r"Was it cash, UPI, card or a bank transfer\?", "Paise cash mein aaye, UPI se, card se ya bank transfer se?"),
    (r"How much was the sale\? Please give the amount in rupees\.", "Bikri kitne ki hui? Kripya rakam rupaye mein likhiye."),
    (r"What's their name\?", "Unka naam kya hai?"),
    (r"That name is too long\. Please use a shorter name\.", "Naam bahut lamba hai. Kripya chhota naam likhiye."),
    (r"That phone number doesn't look right\. Please give a 10-digit mobile number\.",
     "Ye phone number sahi nahi lag raha. Kripya 10 ankon ka mobile number likhiye."),
    (r"Is this a customer or a supplier\?", "Ye grahak hain ya supplier?"),
    (r"Do they owe you, or do you owe them\?", "Inse paise lene hain, ya inhe dene hain?"),
    (r"What unit do you count it in: bags, cartons, tins, kg, pieces…\?",
     "Ise kis unit mein ginte hain: bags, cartons, tins, kg, pieces…?"),
    (r"Please give the unit as one word, like bags, cartons or kg\.", "Kripya unit ek shabd mein likhiye, jaise bags, cartons ya kg."),
    (r"Please give the stock and reorder level as numbers\.", "Kripya stock aur reorder level number mein likhiye."),
    (r"Stock and reorder level can't be negative\.", "Stock aur reorder level minus mein nahi ho sakte."),
    (r"There's nothing new to add from that file\.", "Is file mein jodne ke liye kuch naya nahi hai."),
    (r"This entry was changed after it was checked\. Please ask again\.", "Check hone ke baad ye entry badal gayi. Kripya phir se likhiye."),
    (r"Already saved: this entry was confirmed once\. Not saved again\.", "Ye entry pehle hi save ho chuki hai. Dobara save nahi ki."),
    (r"Not enough stock any more\. Please check and try again\.", "Ab utna stock nahi hai. Kripya check karke phir try kijiye."),
    (r"The balance changed since this was checked\. Please ask again\.", "Check hone ke baad balance badal gaya. Kripya phir se likhiye."),
    (r"To raise an invoice, tell me which customer bought it\.", "Bill banane ke liye bataiye ki kis grahak ne liya."),
    (r"Which period: today, yesterday, this week, last week, this month or last month\?",
     "Kaunsa samay: aaj, kal, is hafte, pichhle hafte, is mahine ya pichhle mahine?"),
    (r"Which item\? (?P<r>.+)", r"Kaunsa item? \g<r>"),
    (r"Did you mean (?P<r>.+)\?", r"Kya aapka matlab \g<r> hai?"),
    (r"I couldn't find an item called “(?P<t>.+?)”\. (?P<r>.+)", r"“\g<t>” naam ka koi item nahi mila. \g<r>"),
    (r"I couldn't find a (?P<w>customer|supplier) called “(?P<t>.+?)”\. I know: (?P<r>.+)",
     lambda m: f"“{m['t']}” naam ka koi {'grahak' if m['w'] == 'customer' else 'supplier'} nahi mila. Mere paas ye hain: {m['r']}"),
    (rf"How many (?P<u>\S+) of (?P<i>.+)\?", r"\g<i> kitne \g<u>?"),
    (rf"Only (?P<q>{N}) (?P<u>\S+) of (?P<i>.+?) in stock, so I can't record (?P<r>.+)",
     r"\g<i> sirf \g<q> \g<u> stock mein hai, isliye ye entry nahi ho sakti: \g<r>"),
    (r"You already have (?P<n>.+) as a (?P<w>customer|supplier)\.",
     lambda m: f"{m['n']} pehle se aapke khaate mein {'grahak' if m['w'] == 'customer' else 'supplier'} ke roop mein hain."),
    (r"You already have (?P<n>.+) in your items\.", r"\g<n> pehle se aapke items mein hai."),
    (r"I can't find entry (?P<e>\S+)\. Check the number in Records → Entries\.",
     r"Entry \g<e> nahi mili. Kripya Records → Entries mein number dekh lijiye."),
    (r"(?P<e>\S+) was already cancelled by (?P<b>\S+)\.", r"\g<e> pehle hi \g<b> se cancel ho chuki hai."),
    (rf"This looks like a duplicate of entry (?P<e>\S+) saved at (?P<r>.+)", r"Ye entry \g<e> jaisi lagti hai, jo \g<r>"),
    (r"Saving is switched off until the app's LEDGER_SECRET is set\.(?P<r>.*)",
     r"App ki setting (LEDGER_SECRET) poori hone tak save band hai.\g<r>"),

    # ---- file imports -----------------------------------------------------------------------
    (r"I couldn't tell what this file holds\. Use the template: for items the columns are Item, Unit, Stock, Reorder level; for people they are Name, Type, Phone, Old dues\.",
     "Is file mein kya hai, ye samajh nahi aaya. Kripya template use kijiye: items ke liye columns Item, Unit, Stock, "
     "Reorder level; logon ke liye Name, Type, Phone, Old dues."),
    (r"Please upload a bank statement CSV first \(or try the sample data\), then ask me about your cash flow\.",
     "Pehle bank statement upload kijiye (ya sample data dekhiye), phir cash flow ke baare mein poochiye."),
    (rf"I checked \*\*(?P<f>.+?)\*\*: (?P<a>{N}) new (?P<w>items|customers and suppliers) to add(?P<u>, (?P<b>{N}) balances to update)?, (?P<s>{N}) skipped \(already in your book or repeated\), (?P<e>{N}) with a problem\.(?P<rest>.*)",
     lambda m: (f"Maine **{m['f']}** check ki: {m['a']} naye {'items' if m['w'] == 'items' else 'grahak aur supplier'} judenge"
                + (f", {m['b']} balance badlenge" if m['u'] else "")
                + f", {m['s']} chhod diye (pehle se khaate mein ya file mein do baar), {m['e']} mein dikkat."
                + _import_tail(m['rest']))),
]


def _import_tail(rest: str) -> str:
    rest = rest.strip()
    if rest == "Please check the slip. **Nothing is saved until you press Confirm.**":
        return " Kripya parchi check kar lijiye. **Jab tak aap Confirm nahi dabayenge, kuch save nahi hoga.**"
    if rest == "There's nothing new to add.":
        return " Jodne ke liye kuch naya nahi hai."
    return (" " + rest) if rest else ""


# the row notes in an import preview (app/importers/sheet.py)
ROW_RULES: list[tuple[str, Repl]] = [
    (r"already in your book", "aapke khaate mein pehle se hai"),
    (r"balance already matches", "balance pehle se sahi hai"),
    (r"repeated in this file", "file mein do baar hai"),
    (r"total row", "total wali line"),
    (rf"customer, owes you (?P<a>{A})", r"grahak, inse \g<a> lene hain"),
    (rf"supplier, you owe (?P<a>{A})", r"supplier, inhe \g<a> dene hain"),
    (r"customer \(no balance and no type in the file, so added as a customer\)",
     "grahak (file mein na balance tha na type, isliye grahak maana)"),
    (r"customer", "grahak"),
    (r"supplier", "supplier"),
    (rf"(?P<q>{N}) (?P<u>\S+) \(no unit column in the file, so counted in (?P=u)\)",
     r"\g<q> \g<u> (file mein unit nahi tha, isliye \g<u> mein gina)"),
    (rf"(?P<q>{N}) (?P<u>\S+), reorder at (?P<r>{N})", r"\g<q> \g<u>, reorder \g<r> par"),
    (rf"owes you (?P<a>{A}) → (?P<b>{A})", r"inse lena \g<a> → \g<b>"),
    (rf"you owe (?P<a>{A}) → (?P<b>{A})", r"inhe dena \g<a> → \g<b>"),
]

_COMPILED = [(re.compile(p), r) for p, r in RULES]
_ROW_COMPILED = [(re.compile(p), r) for p, r in ROW_RULES]
_BULLET = re.compile(r"^(\s*(?:[-•*]\s+|\d+\.\s+)?)(.*?)(\s*)$")


def _apply(rules, text: str) -> str | None:
    for rx, repl in rules:
        m = rx.fullmatch(text)
        if m:
            return repl(m) if callable(repl) else m.expand(repl)
    return None


def translate_line(line: str) -> str:
    """One line of a reply: its bullet kept, its words in Hinglish if a rule knows it."""
    head, body, tail = _BULLET.match(line).groups()
    if not body:
        return line
    out = _apply(_COMPILED, body)
    if out is None and body.startswith("**") is False and ". " in body:
        # two sentences on one line (e.g. a reminder with an extra note): try them one by one
        parts = re.split(r"(?<=[.?!])\s+(?=[A-Z(*])", body)
        if len(parts) > 1:
            done = [_apply(_COMPILED, p) for p in parts]
            if all(d is not None for d in done):
                out = " ".join(done)
    return head + (out if out is not None else body) + tail


def to_hinglish(text: str) -> str:
    return "\n".join(translate_line(line) for line in text.split("\n"))


def row_note(text: str) -> str:
    if not text:
        return text
    return _apply(_ROW_COMPILED, text) or text
