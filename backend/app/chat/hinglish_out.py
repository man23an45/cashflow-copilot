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
        elif m := re.fullmatch(rf"Last movement: (?P<q>{N}) (?P<u>\S+) returned (?P<w>by|to) (?P<n>.+) on (?P<d>{D})\.", p):
            n = "grahak" if m["n"] == "a customer" else m["n"]
            out.append(f"Pichhli entry: {m['d']} ko {n} {'ne' if m['w'] == 'by' else 'ko'} {m['q']} {m['u']} wapas kiye.")
        elif m := re.fullmatch(rf"Last movement: (?P<q>{N}) (?P<u>\S+) (?P<w>damaged or lost|taken home) on (?P<d>{D})\.", p):
            out.append(f"Pichhli entry: {m['d']} ko {m['q']} {m['u']} {'kharab ya gum hue' if m['w'][0] == 'd' else 'ghar ke liye liye'}.")
        elif m := re.fullmatch(rf"Last movement: (?P<q>{N}) (?P<u>\S+) (?P<w>added|taken off) by a stock update on (?P<d>{D})\.", p):
            out.append(f"Pichhli entry: {m['d']} ko stock update mein {m['q']} {m['u']} {'jude' if m['w'] == 'added' else 'ghate'}.")
        elif m := re.fullmatch(rf"Last movement: (?P<q>{N}) (?P<u>\S+) (?P<w>sold at the counter|received) on (?P<d>{D})\.", p):
            out.append(f"Pichhli entry: {m['d']} ko {m['q']} {m['u']} {'counter par bike' if m['w'][0] == 's' else 'aaye'}.")
        elif m := re.fullmatch(rf"⚠ Below the reorder level of (?P<r>{N})\.", p):
            out.append(f"⚠ Reorder level {m['r']} se neeche.")
        else:
            out.append(p)
    return (" " + " ".join(out)) if out else ""


def _at(p: str) -> str:
    """"in December 2026", "so far", "yesterday", "since 16 Nov 2026", "from 05 Nov to 10 Nov 2026"."""
    if p == "so far":
        return "ab tak"
    if m := re.fullmatch(r"since (.+)", p):
        return f"{m[1]} se ab tak"
    if m := re.fullmatch(r"from (.+) to (.+)", p):
        return f"{m[1]} se {m[2]} tak"
    w = _span(p)
    return w[0].lower() + w[1:] if re.match(r"(?:Aaj|Kal|Is|Pichhl)", w) else w


# Item facts, the shop's own sales file, advances and the owner's own money (the fabric shop test, 2 Jan 2027).
_WHATS = {"sales": "Bikri", "money in": "Aaya paisa", "refunds to customers": "Grahakon ko wapsi", "money the owner took out": "Aapne ghar ke liye nikaala",
          "stock purchases": "Maal ki kharid", "shop expenses": "Dukaan ka kharcha", "advances from customers": "Grahakon ka advance", "your own money put in": "Aapka apna paisa"}
_BYS = {"cash": "cash se", "UPI": "UPI se", "card": "card se", "bank transfer": "bank transfer se", "cheque": "cheque se"}


def _what(w: str) -> str:
    """"Sales of Velvet to Anita Boutique by UPI" """
    w, by = re.sub(r" by (cash|UPI|card|bank transfer|cheque)$", "", w), re.search(r" by (cash|UPI|card|bank transfer|cheque)$", w)
    tail = f" ({_BYS[by[1]]})" if by else ""
    if m := re.fullmatch(r"[Ss]ales(?: of (?P<i>.+?))?(?: to (?P<p>.+))?", w):
        who = " ".join(x for x in (f"{m['p']} ko" if m["p"] else "", f"{m['i']} ki" if m["i"] else "") if x)
        return (f"{who} bikri" if who else "Bikri") + tail
    return _WHATS.get(w[0].lower() + w[1:], w) + tail


FABRIC_RULES: list[tuple[str, Repl]] = [
    (r"No fabric is below its reorder level right now\. I checked (?P<n>\d+)\.", r"Abhi koi kapda reorder level se neeche nahi hai. Maine \g<n> dekhe."),
    (r"(?P<n>\d+) fabrics? (?:is|are) below the reorder level:", r"\g<n> kapde reorder level se neeche hain:"),
    (r"(?P<i>\*\*.+?\*\*): (?P<q>\S+ \S+) in stock\. That's above its reorder level of (?P<r>[\d.,]+), so it isn't running low\.", r"\g<i>: \g<q> stock mein. Ye reorder level \g<r> se upar hai, kam nahi hai."),
    (r"(?P<i>\*\*.+?\*\*): (?P<q>\S+ \S+) in stock\. That's below its reorder level of (?P<r>[\d.,]+)\.", r"\g<i>: \g<q> stock mein. Ye reorder level \g<r> se neeche hai."),
    (r"(?P<i>\*\*.+?\*\*): (?P<q>\S+ \S+) in stock\. No reorder level is set for it\.", r"\g<i>: \g<q> stock mein. Iska reorder level set nahi hai."),
    (rf"Your stock is worth \*\*(?P<a>{A})\*\* at cost, for (?P<n>\d+) items\.(?: (?P<l>\d+) items? ha(?:s|ve) no cost price saved, so (?:it is|they are) not counted\.)?",
     lambda m: f"Aapke maal ki kharid keemat **{m['a']}** hai, {m['n']} item ki." + (f" {m['l']} item ka kharid daam nahi likha hai, isliye wo nahi gine." if m["l"] else "")),
    (r"I can't work out what your stock is worth, because no cost prices are saved\. Import your stock report with a \*\*cost price\*\* column \(Records → Stock → Import\) and I can\.",
     "Maal ki keemat main nahi nikaal sakta, kyunki kharid daam nahi likhe hain. Records → Stock → Import se **cost price** wali stock report daaliye, phir bata dunga."),
    (rf"(?P<i>\*\*.+?\*\*) costs you \*\*(?P<a>{A})\*\* a (?P<u>\S+), from your stock report\.", r"\g<i> aapko **\g<a>** per \g<u> padta hai, aapki stock report ke hisaab se."),
    (rf"(?P<i>\*\*.+?\*\*) sells at \*\*(?P<a>{A})\*\* a (?P<u>\S+), from your stock report\.", r"\g<i> ka bikri rate **\g<a>** per \g<u> hai, aapki stock report ke hisaab se."),
    (rf"(?P<i>\*\*.+?\*\*): you last (?P<w>bought|sold) it at (?P<a>{A}) a (?P<u>\S+), on (?P<d>{D})\.", lambda m: f"{m['i']}: pichhli baar aapne {m['a']} per {m['u']} mein {'kharida' if m['w'] == 'bought' else 'becha'}, {m['d']} ko."),
    (rf"(?P<i>\*\*.+?\*\*): sells at (?P<a>{A}), costs (?P<b>{A}), so (?P<c>{A}) on each (?P<u>\S+)", r"\g<i>: bikri \g<a>, kharid \g<b>, yaani har \g<u> par \g<c>"),
    (r"Biggest difference between selling and cost price:", "Bikri aur kharid daam ka sabse bada antar:"),
    (r"From the prices in your stock report, before rent and other expenses\.", "Aapki stock report ke daam se, kiraya aur doosre kharche nikaale bina."),
    (r"I can't work that out, because I don't have both a cost price and a selling price\. Import your stock report with both columns and I can\.",
     "Ye main nahi nikaal sakta, kyunki kharid aur bikri dono daam mere paas nahi hain. Dono column wali stock report import kijiye, phir bata dunga."),
    (r"(?P<i>\*\*.+?\*\*) is kept at (?P<p>\*\*.+?\*\*)\.", r"\g<i> \g<p> par rakha hai."),
    (r"(?P<i>\*\*.+?\*\*) comes from (?P<p>\*\*.+?\*\*)\.", r"\g<i> \g<p> se aata hai."),
    (r"No (?P<w>cost price|selling price|supplier|rack or shelf) is saved for (?P<i>.+)\.", lambda m: f"{m['i']} ka {({'cost price': 'kharid daam', 'selling price': 'bikri daam', 'rack or shelf': 'rack ya shelf'}).get(m['w'], m['w'])} nahi likha hai."),
    (r"\*\*(?P<q>[\d.,]+ \S+)\*\* of fabric in stock, across (?P<n>\d+):", r"Kul **\g<q>** kapda stock mein hai, \g<n> tarah ka:"),
    (r"Together: (?P<q>\*\*.+\*\*)", r"Kul milakar: \g<q>"),
    (r"From your file (?P<f>\*\*.+\*\*)(?: \((?P<o>.+)\))?, kept apart from your book and bank:", lambda m: f"Aapki file {m['f']}" + (f" ({m['o'].replace(' to ', ' se ')})" if m["o"] else "") + " se, jo aapke khate aur bank se alag hai:"),
    (rf"(?P<w>[A-Z][^:*]*): \*\*(?P<a>{A})\*\* across (?P<n>\d+) entr(?:y|ies)(?P<q>, [\d.]+ metre)?", lambda m: f"{_what(m['w'])}: **{m['a']}**, {m['n']} entry{m['q'] or ''}"),
    (rf"(?P<w>Sales|Advances from customers|Your own money put in): (?P<a>{A})", lambda m: f"{_what(m['w'])}: {m['a']}"),
    (rf"Stock purchases are separate: \*\*(?P<a>{A})\*\* across (?P<n>\d+) entries\.", r"Maal ki kharid alag hai: **\g<a>**, \g<n> entry."),
    (r"No (?P<w>.+) in that period\.", lambda m: f"Us samay mein {_what(m['w']).lower()} nahi hai."),
    (r"Customers who bought the most, by amount:", "Sabse zyada khareedne wale grahak, rakam se:"),
    (r"Sold the most, by length:", "Sabse zyada bika, lambai se:"), (r"Sold the most:", "Sabse zyada bika:"),
    (rf"By money, the most is (?P<i>\*\*.+?\*\*): (?P<a>{A})\.", r"Rakam ke hisaab se sabse aage \g<i>: \g<a>."),
    (rf"Sales paid by (?P<w>\w+) (?P<p>.+): \*\*(?P<a>{A})\*\*", lambda m: f"{m['w']} se hui bikri, {_at(m['p'])}: **{m['a']}**"),
    (rf"Your bank statement shows \*\*(?P<a>{A})\*\* coming in by (?P<w>\w+) over the same days, across (?P<n>\d+) entries\. It may hold the same sales, so don't add the two\.",
     r"Bank statement mein unhi dino \g<w> se **\g<a>** aaya, \g<n> entry. Isme wahi bikri ho sakti hai, isliye dono ko jodiye mat."),
    (r"No expenses are saved in your book(?P<w> yet| for those days)\.", lambda m: "Aapke khate mein " + ("abhi" if "yet" in m["w"] else "un dino") + " koi kharcha nahi likha hai."),
    (r"Biggest expenses in your book so far:", "Aapke khate ke sabse bade kharche ab tak:"),
    (r"Biggest expenses in your book (?P<a>.+) to (?P<b>.+):", r"Aapke khate ke sabse bade kharche, \g<a> se \g<b> tak:"), (r"Biggest expenses:", "Sabse bade kharche:"),
    (r"Biggest payments in your bank statement:", "Bank statement ke sabse bade bhugtaan:"),
    (rf"Biggest stock purchase: \*\*(?P<a>{A})\*\*, (?P<i>.+) from (?P<p>.+) on (?P<d>.+)", r"Maal ki sabse badi kharid: **\g<a>**, \g<p> se \g<i>, \g<d> ko"),
    (r"(?P<i>.+) is counted in (?P<u>\w+)\. (?P<n>\S+ \w+) is about (?P<q>[\d.]+) \w+\. How many \w+ should I write\? Nothing has been recorded yet\.",
     r"\g<i> \g<u> mein gina jaata hai. \g<n> lagbhag \g<q> \g<u> hota hai. Kitne \g<u> likhun? Abhi kuch darj nahi hua."),
    (r"A full roll isn't the same length everywhere, so please tell me the (?P<u>\w+)\.", r"Har jagah thaan ki lambai alag hoti hai, isliye kripya \g<u> mein bataiye."),
    (rf"Your own money put into the shop: (?P<a>{A})", r"Aapka apna paisa dukaan mein: \g<a>"), (r"Put in as: (?P<w>.+)", r"Kaise daala: \g<w>"),
    (r"This is your own money, so it isn't counted as a sale\.", "Ye aapka apna paisa hai, isliye bikri mein nahi gina jaayega."),
    (r"Advances not yet used against a bill:", "Advance jo abhi kisi bill mein nahi laga:"), (r"No advance is held (?:for (?P<p>.+) )?right now\.", lambda m: f"{m['p']} ka abhi koi advance nahi hai." if m["p"] else "Abhi koi advance nahi hai."),
    (rf"(?P<i>\*\*.+?\*\*): (?P<a>{A}), paid by (?P<w>them to you|you to them)", lambda m: f"{m['i']}: {m['a']}, " + ("unhone aapko diya" if m["w"] == "them to you" else "aapne unko diya")),
    (rf"Your own money put into the shop so far: \*\*(?P<a>{A})\*\*", r"Aapka apna paisa dukaan mein ab tak: **\g<a>**"),
    (rf"Advance: (?P<a>{A}), taken off their next udhaar sale by itself", r"Advance: \g<a>, unki agli udhaar bikri se apne aap kat jaayega"),
    (rf"Advance: (?P<a>{A}), taken off (?P<r>.+)", r"Advance: \g<a>, aage ke bill se apne aap kat jaayega"),
    (r"I can't record goods you bring in from home yet\.", "Ghar se laaye maal ki entry main abhi nahi kar sakta."),
    (r"Your sales file doesn't show a bank balance, so I can't tell your cash or forecast it\. Add a bank statement to see that\.",
     "Aapki bikri ki file mein bank balance nahi hai, isliye main cash ya forecast nahi bata sakta. Uske liye bank statement jodiye."),
]


# Questions back to the owner, and what the app says instead of guessing (31 Dec 2026 test round).
_WHO = {"customer": "grahak", "supplier": "supplier", "customer or supplier": "grahak ya supplier"}
_GOODS_LINE = rf"(?P<q>{N}) (?P<u>\S+) of (?P<i>.+?)"
_WHY = {"Damaged": "Kharab ho gaya", "Expired": "Expire ho gaya", "Stolen": "Chori ho gaya", "Lost": "Gum ho gaya", "Broken": "Toot gaya"}
MORE_RULES: list[tuple[str, Repl]] = [
    (r"Nothing has been recorded yet\.", "Abhi kuch darj nahi hua."),
    (r"This saves the bill as unpaid\. After Confirm, tell me the payment: Paid \(amount\) to (?P<n>.+)", r"Bill abhi baaki likha jaayega. Confirm ke baad payment bhi bataiye: \g<n> ko (rakam) diye"),
    (rf"⚠ (?P<a>{A}) each is far from your last price, (?P<b>{A})\. Please check", r"⚠ \g<a> ka rate pichhle rate \g<b> se bahut alag hai. Kripya jaanch lijiye"),
    (r"(?P<i>.+) is counted in (?P<u>\S+)\.", r"\g<i> \g<u> mein gina jaata hai."),
    (r"What is the price for one (?P<u>\w+)\?", r"Ek \g<u> ka daam kya hai?"),
    (r"How many (?P<u>\w+) is (?P<q>.+)\?", r"\g<q> mein kitne \g<u> hote hain?"),
    (r"(?P<i>.+): counted in (?P<u>\w+)(?P<s> \(.+?\))?\.", lambda m: f"{m['i']} {m['u']} mein gina jaata hai{m['s'] or ''}."),
    (r"Did you mean (?P<q>.+), or loose ones\?", r"Kya aapka matlab \g<q> hai, ya khule?"),
    (r"Please say the (?P<u>\w+), for example (?P<x>\*\*.+\*\*)\.", r"Kripya \g<u> mein bataiye, jaise \g<x>."),
    (r"Did (?P<n>.+) pay on the spot, or is it on credit\?", r"Kya \g<n> ne turant paise diye, ya udhaar hai?"),
    (r"If paid, add \*\*cash\*\* or \*\*UPI\*\*\.", "Paise diye hon to **cash** ya **UPI** jodiye."),
    (r"If it's on credit, tell me the name, for example (?P<x>\*\*.+\*\*)\.", r"Udhaar hai to naam bataiye, jaise \g<x>."),
    (r"Did it come from home into the shop\?", "Kya ye ghar se dukaan mein aaya?"), (r"If it is your own money, say (?P<x>\*\*.+\*\*)\.", r"Apna paisa ho to likhiye \g<x>."),
    (r"Did that money come in or go out\?", "Ye paise aaye ya gaye?"), (r"Please say it like (?P<x>\*\*.+?\*\*) or (?P<y>\*\*.+?\*\*)\.", r"Kripya aise likhiye: \g<x> ya \g<y>."),
    (r"Please say it like (?P<x>\*\*[^*]+\*\*)\.", r"Kripya aise likhiye: \g<x>."),
    (r"Did the goods come from (?P<n>.+), or go to them\?", r"Maal \g<n> se aaya, ya unko gaya?"), (r"Please say (?P<x>\*\*.+?\*\*) or (?P<y>\*\*.+?\*\*)\.", r"Kripya likhiye \g<x> ya \g<y>."),
    (r"How many (?P<u>\S+) of (?P<i>.+)\?", r"\g<i> ke kitne \g<u>?"),
    (r"I can only look ahead a number of days from your last statement, not at one month\. Ask (?P<x>\*\*.+\*\*)\.", r"Main aapke pichhle statement se kuch din aage ka andaaza dikha sakta hoon, ek mahine ka nahi. Poochiye \g<x>."),
    (r"I can only show your latest bank balance, not a past one\. Ask (?P<x>\*\*.+\*\*)", r"Main sirf sabse naya bank balance dikha sakta hoon, purana nahi. Poochiye \g<x>"),
    (r"I can only try one payment or one late customer at a time, not a percentage or a monthly change\. For example (?P<x>\*\*.+?\*\*) or (?P<y>\*\*.+?\*\*)", r"Main ek baar mein ek payment ya ek der se dene wale grahak ka hi andaaza laga sakta hoon, pratishat ya har mahine ke badlaav ka nahi. Jaise \g<x> ya \g<y>"),
    (r"I can't filter the list like that yet, so I haven't guessed\.(?: Ask (?P<x>\*\*.+?\*\*) for everyone, with the amount and days overdue for each\.)?", lambda m: "Main abhi list ko is tarah nahi chhaant sakta, isliye andaaza nahi lagaya." + (f" Sabki list ke liye poochiye {m['x']}, rakam aur kitne din der ke saath." if m["x"] else "")),
    (r"I can't put a discount, GST, free goods or other charges on a slip yet\.", "Discount, GST, free maal ya doosre charge main abhi parchi mein nahi likh sakta."), (r"Please tell me the final amount, for example (?P<x>\*\*.+\*\*)\.", r"Kripya aakhri rakam bataiye, jaise \g<x>."),
    (r"I can't rank or compare days, months, customers or items on my own yet\. Ask me one at a time, for example (?P<x>\*\*.+?\*\*) and then (?P<y>\*\*.+?\*\*)", r"Din, mahine, grahak ya item ki tulna main abhi khud nahi kar sakta. Ek-ek karke poochiye, jaise \g<x> aur phir \g<y>"),
    (r"I can't record money that is missing from the till, or extra in it\.", "Galle mein kam ya zyada nikle paise ki entry main nahi kar sakta."), (r"If it was a sale or an expense, tell me which, for example (?P<x>\*\*.+?\*\*) or (?P<y>\*\*.+?\*\*)\.", r"Agar ye bikri ya kharcha tha to bataiye, jaise \g<x> ya \g<y>."),
    (r"I can't see “(?P<w>.+)” on its own in your bank statement\. I can show a type of spending, for example (?P<x>\*\*.+?\*\*) or (?P<y>\*\*.+?\*\*)", r"Bank statement mein “\g<w>” alag se nahi dikhta. Main kharche ki category dikha sakta hoon, jaise \g<x> ya \g<y>"),
    (rf"I can't tell for (?P<i>.+): its stock was first counted after (?P<d>{D})\.", r"\g<i> ka nahi bata sakta: iska stock pehli baar \g<d> ke baad gina gaya."),
    (r"I can't work out profit, because I don't know what your goods cost you\. I can show your sales and your expenses, for example (?P<x>\*\*.+\*\*)", r"Munafa main nahi nikaal sakta, kyunki maal aapko kitne ka pada ye mujhe nahi pata. Bikri aur kharcha dikha sakta hoon, jaise \g<x>"),
    (r"I couldn't find “(?P<w>.+)” in your items\.", r"“\g<w>” aapke items mein nahi mila."), (r"Please tell me one item at a time, and add a new one first, for example (?P<x>\*\*.+\*\*)\.", r"Kripya ek baar mein ek item bataiye, aur naya item pehle jodiye, jaise \g<x>."),
    (r"This slip was cancelled on another device\. Nothing was saved\.", "Ye parchi doosre device par cancel ho chuki hai. Kuch save nahi hua."),
    (r"I couldn't read one of the numbers in that message\.", "Is message ka ek number main padh nahi paaya."), (r"Please type it in figures, for example (?P<x>\*\*.+?\*\*) or (?P<y>\*\*.+?\*\*)\.", r"Kripya ankon mein likhiye, jaise \g<x> ya \g<y>."),
    (r"I didn't understand the dates in that question, so I haven't guessed\. Please say it like (?P<x>.+)\.", lambda m: "Is sawaal ki tareekh main samajh nahi paaya, isliye andaaza nahi lagaya. Kripya aise likhiye: " + m["x"].replace(" or **", " ya **") + "."),
    (r"I don't keep that\. I know your stock, sales, dues, payments, expenses and bank statement\.", "Ye main nahi rakhta. Mujhe aapka stock, bikri, udhaar, payment, kharcha aur bank statement pata hai."),
    (r"I don't know the festival dates in your book's calendar\. Please give me the dates, for example (?P<x>\*\*.+\*\*)", r"Tyohaar ki tareekh mujhe nahi pata. Kripya tareekh bataiye, jaise \g<x>"),
    (r"I save sales one day at a time\.", "Bikri main ek-ek din ki likhta hoon."), (r"Please tell me the day, for example (?P<x>\*\*.+?\*\*), or ask (?P<y>\*\*.+?\*\*)", r"Kripya din bataiye, jaise \g<x>, ya poochiye \g<y>"),
    (r"Please tell me the day, for example (?P<x>\*\*.+?\*\*), or ask (?P<y>\*\*.+?\*\*) Nothing has been recorded yet\.", r"Kripya din bataiye, jaise \g<x>, ya poochiye \g<y> Abhi kuch darj nahi hua."),
    (r"I'm not sure what happened there\.", "Kya hua, ye main theek se samajh nahi paaya."), (r"Please say it in a simple way, for example (?P<x>\*\*[^*]+\*\*)\.", r"Kripya seedhe shabdon mein likhiye, jaise \g<x>."),
    (r"I couldn't read that as an entry\.", "Ise main entry ki tarah padh nahi paaya."), (r"Please say it in a simple way, for example (?P<x>\*\*[^*]+\*\*), (?P<y>\*\*[^*]+\*\*) or (?P<z>\*\*[^*]+\*\*)\.", r"Kripya seedhe shabdon mein likhiye, jaise \g<x>, \g<y> ya \g<z>."),
    (r"I'm not sure what you'd like to know about (?P<n>\*\*.+?\*\*)\. You can ask (?P<x>\*\*.+?\*\*), (?P<y>\*\*.+?\*\*) or (?P<z>\*\*.+?\*\*)", r"\g<n> ke baare mein aap kya jaanna chahte hain? Aap pooch sakte hain \g<x>, \g<y> ya \g<z>"),
    (r"Is “(?P<w>.+)” the same as (?P<n>.+) in your book\?", r"Kya “\g<w>” aur aapke khaate ke \g<n> ek hi hain?"), (r"If yes, say just (?P<x>\*\*.+\*\*)\.", r"Haan, to sirf \g<x> likhiye."), (r"If they're new, say (?P<x>\*\*.+\*\*) first\.", r"Naye hain, to pehle likhiye \g<x>."),
    (r"It sounds like only part of it was paid, or it's still to be paid\.", "Lagta hai poore paise abhi nahi mile."), (r"Please tell me one step at a time: first the sale on credit, then the money you got, for example (?P<x>\*\*.+\*\*)\.", r"Kripya ek-ek karke bataiye: pehle udhaar bikri, phir jo paise mile, jaise \g<x>."),
    (r"(?P<n>.+) is a supplier in your book\.", r"\g<n> aapke khaate mein supplier hain."), (r"If goods came from them, say (?P<x>\*\*.+\*\*)\.", r"Maal unse aaya ho to likhiye \g<x>."), (r"If you sent goods back, say (?P<x>\*\*.+\*\*)\.", r"Maal wapas bheja ho to likhiye \g<x>."),
    (r"If you sold to them, say (?P<x>\*\*.+\*\*) first\.", r"Unko becha ho to pehle likhiye \g<x>."),
    (r"(?P<n>.+) is a supplier in your book, so there are no sales to them\. Ask (?P<x>\*\*.+\*\*)", r"\g<n> aapke supplier hain, isliye unko bikri nahi hai. Poochiye \g<x>"),
    (r"No customer is overdue\.", "Kisi grahak ka paisa der se nahi hai."), (r"You have no overdue supplier bills\.", "Kisi supplier ka bill der se nahi hai."), (r"Nobody matches that in your book\.", "Khaate mein aisa koi nahi hai."),
    (r"Overdue from customers: (?P<a>\*\*.+\*\*)", r"Grahakon se der ho chuki rakam: \g<a>"), (r"Overdue to suppliers: (?P<a>\*\*.+\*\*)", r"Suppliers ko der ho chuki rakam: \g<a>"),
    (r"Opening stock of which day\? For example (?P<x>\*\*.+\*\*)", r"Kis din ka opening stock? Jaise \g<x>"),
    (r"Which one do you mean: (?P<n>.+)\? Please say the full name\.", lambda m: "Aap kiski baat kar rahe hain: " + m["n"].replace(" or ", " ya ") + "? Kripya poora naam likhiye."),
    (r"Which supplier was this from\?", "Ye kis supplier se aaya?"), (r"Please say the full name as it is in Records, or add them first, for example (?P<x>\*\*.+\*\*)\.", r"Kripya Records wala poora naam likhiye, ya pehle jodiye, jaise \g<x>."),
    (r"Which day was that\?", "Ye kis din ki baat hai?"), (r"Please say the date, for example (?P<x>\*\*.+\*\*)\.", r"Kripya tareekh bataiye, jaise \g<x>."),
    (r"Who do you mean\? Please say the name, for example (?P<x>\*\*.+\*\*)", r"Aap kiski baat kar rahe hain? Kripya naam likhiye, jaise \g<x>"),
    (r"Whose dues\? Please say the customer's or supplier's name as it is in Records\.", "Kiska baaki? Kripya Records wala naam likhiye."),
    (r"That day hasn't come yet\.", "Wo din abhi aaya nahi hai."), (r"Entries record what has already happened, so tell me once it's done\.", "Entry sirf ho chuki baat ki hoti hai, isliye hone ke baad bataiye."),
    (rf"That day is still to come this year, so it would go in as (?P<d>{D})\.", r"Is saal wo din abhi aana baaki hai, isliye ye \g<d> ki ban jaayegi."), (r"Please say the date with its year\.", "Kripya saal ke saath tareekh likhiye."),
    (r"That's still to come, so nothing is recorded for it yet\.", "Wo samay abhi aaya nahi, isliye uska kuch darj nahi hai."),
    (r"That sounds like a price, a bill or a habit, not money you've paid\.", "Ye daam, bill ya aadat lag rahi hai, diye hue paise nahi."), (r"When you pay it, tell me, for example (?P<x>\*\*.+\*\*)\.", r"Jab paise de dein tab bataiye, jaise \g<x>."),
    (r"That sounds like two things in one message\.", "Lagta hai ek message mein do baatein hain."), (r"Please tell me one at a time, so each one is saved correctly\.", "Kripya ek-ek karke bataiye, taaki har entry sahi darj ho."),
    (r"That sounds like something still to come, so I haven't made an entry\. Tell me once it's done\.", "Ye abhi hona baaki lag raha hai, isliye entry nahi banayi. Ho jaaye tab bataiye."),
    (r"That's more than one question\. Please ask one at a time, so I don't miss part of it\.", "Ye ek se zyada sawaal hain. Kripya ek-ek karke poochiye, taaki kuch chhoote nahi."),
    (rf"That's a what-if, so I haven't made an entry\. (?P<i>\*\*.+?\*\*): (?P<q>{N}) (?P<u>\S+) in stock now\. To see what it does to your cash, add the total, for example (?P<x>\*\*.+\*\*)", r"Ye “agar” wala sawaal hai, isliye entry nahi banayi. \g<i>: abhi stock mein \g<q> \g<u>. Cash par asar dekhne ke liye kul rakam jodiye, jaise \g<x>"),
    (r"Was it paid by cash or UPI\?", "Paise cash se mile ya UPI se?"),
    (r"You named (?P<n>.+), and I can't tell what they did\.", r"Aapne \g<n> ka naam liya, par unhone kya kiya ye samajh nahi aaya."),
    (r"You named (?P<n>.+)\. Please ask about one at a time\.", lambda m: "Aapne " + m["n"].replace(" and ", " aur ") + " ka naam liya. Kripya ek-ek karke poochiye."),
    (rf"Your bank statement ends on (?P<d>{D}), so it has nothing for (?P<p>.+)\. This is the last month it covers\.", r"Aapka bank statement \g<d> tak ka hai, isliye isme \g<p> ka kuch nahi hai. Ye uska aakhri mahina hai."),
    (rf"Your bank statement ends on (?P<d>{D}), so this counts up to that day\.", r"Aapka bank statement \g<d> tak ka hai, isliye ye usi din tak ka hisaab hai."),
    (rf"Your bank statement starts on (?P<d>{D}), so it has nothing for (?P<p>.+)\.", r"Aapka bank statement \g<d> se shuru hota hai, isliye isme \g<p> ka kuch nahi hai."),
    (rf"Your book has nothing for (?P<i>.+) before (?P<d>{D})\.", r"Khaate mein \g<d> se pehle \g<i> ka kuch nahi hai."),
    (r"No entries have been saved through the chat yet\.", "Chat se abhi tak koi entry save nahi hui."), (r"I couldn't find that entry\. Records → Entries lists everything you have saved\.", "Wo entry nahi mili. Records → Entries mein sab save kiya hua dikhta hai."),
    (rf"(?P<n>\*\*.+?\*\*) owes you (?P<a>\*\*{A}\*\*)\.", r"\g<n> se \g<a> lene hain."), (rf"You owe (?P<n>\*\*.+?\*\*) (?P<a>\*\*{A}\*\*)\.", r"\g<n> ko \g<a> dene hain."),
    (rf"(?P<n>\*\*.+?\*\*) paid you (?P<a>\*\*{A}\*\*) (?P<p>.+):", lambda m: f"{m['n']} ne {_at(m['p'])} {m['a']} diye:"), (rf"Customers paid you (?P<a>\*\*{A}\*\*) (?P<p>.+):", lambda m: f"Grahakon ne {_at(m['p'])} {m['a']} diye:"),
    (rf"You paid (?P<n>\*\*.+?\*\*) (?P<a>\*\*{A}\*\*) (?P<p>.+)\.", lambda m: f"Aapne {_at(m['p'])} {m['n']} ko {m['a']} diye."),
    (rf"Paid to suppliers so far: (?P<a>\*\*{A}\*\*)", r"Suppliers ko ab tak diye: \g<a>"),
    (rf"(?P<d>\d\d [A-Z][a-z]{{2}}): (?P<a>{A}) from (?P<n>.+)", r"\g<d>: \g<n> se \g<a>"),
    (r"No payment from (?P<n>\*\*.+?\*\*) is recorded in your book (?P<p>[^.]+)\.", lambda m: f"Khaate mein {_at(m['p'])} {m['n']} se koi payment darj nahi hai."), (r"No payment to (?P<n>\*\*.+?\*\*) is recorded in your book (?P<p>[^.]+)\.", lambda m: f"Khaate mein {_at(m['p'])} {m['n']} ko koi payment darj nahi hai."),
    (r"No customer payment is recorded in your book (?P<p>[^.]+)\.(?: Your bank statement is separate: ask (?P<x>\*\*.+\*\*) for that\.)?", lambda m: f"Khaate mein {_at(m['p'])} kisi grahak ka payment darj nahi hai." + (f" Bank statement alag hai: uske liye poochiye {m['x']}" if m["x"] else "")),
    (r"No (?P<c>.+) expense is recorded in your book (?P<p>[^.]+)\.", lambda m: f"Khaate mein {_at(m['p'])} {m['c']} ka koi kharcha darj nahi hai."),
    (rf"(?P<i>\*\*.+?\*\*): (?P<q>{N}) (?P<u>\S+) received(?: from (?P<n>\*\*.+?\*\*))? (?P<p>[^.]+)\.", lambda m: f"{m['i']}: {_at(m['p'])} " + (f"{m['n']} se " if m["n"] else "") + f"{m['q']} {m['u']} aaye."),
    (r"(?P<i>\*\*.+?\*\*): none received(?: from (?P<n>\*\*.+?\*\*))? (?P<p>[^.]+)\.", lambda m: f"{m['i']}: {_at(m['p'])} " + (f"{m['n']} se " if m["n"] else "") + "kuch nahi aaya."),
    (r"Nothing received(?: from (?P<n>\*\*.+?\*\*))? is recorded in your book (?P<p>[^.]+)\.", lambda m: f"Khaate mein {_at(m['p'])} " + (f"{m['n']} se " if m["n"] else "") + "koi maal aaya darj nahi hai."),
    (rf"(?P<i>\*\*.+?\*\*): (?P<q>{N}) (?P<u>\S+) sold to (?P<n>\*\*.+?\*\*) so far\.(?: (?P<r>{N}) \S+ came back\.)?", lambda m: f"{m['i']}: ab tak {m['n']} ko {m['q']} {m['u']} beche." + (f" {m['r']} {m['u']} wapas aaye." if m["r"] else "")),
    (rf"(?P<i>\*\*.+?\*\*): (?P<q>{N}) (?P<u>\S+) sold so far\.(?: (?P<r>{N}) \S+ came back\.)?", lambda m: f"{m['i']}: ab tak {m['q']} {m['u']} bike." + (f" {m['r']} {m['u']} wapas aaye." if m["r"] else "")),
    (r"(?P<i>\*\*.+?\*\*): none sold(?: to (?P<n>\*\*.+?\*\*))? so far\.", lambda m: f"{m['i']}: ab tak " + (f"{m['n']} ko " if m["n"] else "") + "kuch nahi bika."),
    (rf"Sales to (?P<n>\*\*.+?\*\*) so far: (?P<a>\*\*{A}\*\*)", r"\g<n> ko ab tak ki bikri: \g<a>"),
    (rf"(?P<c>[A-Z][\w &,]+) so far: (?P<a>\*\*{A}\*\*)", r"\g<c>, ab tak: \g<a>"), (rf"(?P<c>Rent|Salaries & wages|Electricity & utilities|Transport & delivery|Shop supplies & packing|Repairs & maintenance|Tea, food & staff|Phone & internet|Bank charges & fees|Taxes, licences & fees) (?P<p>[^:]+): (?P<a>\*\*{A}\*\*)", lambda m: f"{m['c']}, {_at(m['p'])}: {m['a']}"),
    (rf"(?P<i>\*\*.+?\*\*): (?P<q>{N}) (?P<u>\S+) in stock at the end of (?P<d>{D})\.", r"\g<i>: \g<d> ke ant mein \g<q> \g<u> stock mein the."),
    (r"(?P<w>Returned by customers|Sent back to suppliers|Damaged or lost|Taken for home)(?P<n> \([^)]+\))? (?P<p>[^:]+):(?P<z> nothing recorded\.)?", lambda m: {"R": "Grahakon ne wapas kiya", "S": "Suppliers ko wapas bheja", "D": "Kharab ya gum hua", "T": "Ghar ke liye liya"}[m["w"][0]] + (m["n"] or "") + f", {_at(m['p'])}:" + (" kuch darj nahi hai." if m["z"] else "")),
    (rf"Money: (?P<a>{A})", r"Paise: \g<a>"),
    (rf"(?P<i>\*\*.+?\*\*) (?P<k>to|from) (?P<n>\*\*.+?\*\*), (?P<d>{D}): (?P<a>{A})\. (?:(?P<l>{A}) is still unpaid, due (?P<e>{D})\.|(?P<f>It is fully paid)\.)", lambda m: f"{m['i']}, {m['n']}, {m['d']}: {m['a']}. " + ("Poora chukaya ja chuka hai." if m["f"] else f"{m['l']} abhi baaki hai, {m['e']} tak dena hai.")),
    (r"I can't predict when it will run out yet\. In stock now: (?P<x>.+)\.", r"Kab khatam hoga ye main abhi nahi bata sakta. Abhi stock mein: \g<x>."),
    (r"(?P<n>\*\*.+?\*\*): (?P<p>\+?[\d ]+), as saved in your book\.", r"\g<n>: \g<p>, jaisa khaate mein save hai."), (r"No phone number is saved for (?P<n>\*\*.+?\*\*)\.", r"\g<n> ka phone number save nahi hai."),
    (r"(?P<h>.+?) I only know what you've added yourself: a name and a phone number, never an address\.", lambda m: (_apply(_COMPILED, m["h"]) or m["h"]) + " Mujhe sirf wahi pata hai jo aapne joda hai: naam aur phone number, pata kabhi nahi."),
    (r"Nothing is saved until you press Confirm\. To drop a slip, press \*\*Cancel\*\* on it\. To undo a saved entry, say (?P<x>\*\*.+\*\*) with its number\.", r"Jab tak aap Confirm nahi dabate, kuch save nahi hota. Parchi hataane ke liye us par **Cancel** dabaiye. Save hui entry hataane ke liye uske number ke saath likhiye \g<x>."),
    (r"Not used from your message: (?P<w>.+)", r"Aapke message ke ye shabd parchi mein nahi aaye: \g<w>"),
    # ---- returns, damaged goods, home use, and the second yes ----
    (rf"Goods returned: {_GOODS_LINE}", r"Wapas hua maal: \g<i>, \g<q> \g<u>"),
    (rf"Damaged or lost: {_GOODS_LINE}", r"Nuksaan: \g<i>, \g<q> \g<u>"),
    (rf"Taken for home: {_GOODS_LINE}", r"Ghar ke liye liya: \g<i>, \g<q> \g<u>"),
    (rf"Taken for home: (?P<a>{A})", r"Ghar ke liye liye: \g<a>"),
    (r"What happened: (?P<w>\w+)", lambda m: f"Kya hua: {_WHY.get(m['w'], m['w'])}"),
    (r"Taken from: (?P<m>.+)", r"Kahan se: \g<m>"),
    (r"From: walk-in customer", "Kisse: walk-in grahak"), (r"To: walk-in customer", "Kisko: walk-in grahak"),
    (rf"Money given back: (?P<a>{A}) by (?P<m>cash|UPI|card|bank transfer)", lambda m: f"Paise wapas diye: {m['a']}, {_how(m['m'])}"),
    (rf"Money received back: (?P<a>{A}) by (?P<m>cash|UPI|card|bank transfer)", lambda m: f"Paise wapas mile: {m['a']}, {_how(m['m'])}"),
    (rf"Taken off their dues: (?P<a>{A})", r"Inke baaki mein se kam: \g<a>"),
    (rf"Taken off what you owe: (?P<a>{A})", r"Aapko jo dena hai usme se kam: \g<a>"),
    (r"No money changes; only your stock does\.", "Paise nahi badlenge, sirf stock badlega."),
    (r"No money and no stock changes; this only keeps a note of it\.", "Na paise badlenge, na stock; ye sirf yaad ke liye darj hoga."),
    (r"No money changes\. This isn't a sale or an expense\.", "Paise nahi badlenge. Ye na bikri hai, na kharcha."),
    (r"This is your own money, so it isn't counted as a shop expense\.", "Ye aapka apna paisa hai, isliye dukaan ke kharche mein nahi ginenge."),
    (r"They came back damaged, so they aren't added to your stock\.", "Maal kharab hokar aaya hai, isliye stock mein nahi judega."),
    (r"No item named, so stock doesn't change\.", "Koi item nahi bataya, isliye stock nahi badlega."),
    (rf"(?P<a>{N}) (?P<k>\S+) is (?P<q>{N}) (?P<u>\S+) \((?P<s>[^()]+)\)", lambda m: f"{m['a']} {m['k']} yaani {m['q']} {m['u']}{_spec(m['s'])}"),
    (rf"⚠ Your book shows only (?P<q>{N}) (?P<u>\S+) sold to (?P<n>.+)", r"⚠ Khaate mein \g<n> ko sirf \g<q> \g<u> beche dikh rahe hain"),
    (rf"⚠ Your book shows only (?P<q>{N}) (?P<u>\S+) received from (?P<n>.+)", r"⚠ Khaate mein \g<n> se sirf \g<q> \g<u> aaye dikh rahe hain"),
    (r"Which supplier did you send it back to\?", "Kis supplier ko wapas bheja?"),
    (r"How much money was given back\?", "Kitne paise wapas diye?"),
    (r"How much did you take for home\? Please give the amount in rupees\.", "Ghar ke liye kitna liya? Kripya rakam rupaye mein likhiye."),
    (rf"What were the {_GOODS_LINE} worth\?(?: The last price in your book is (?P<p>{A}) each, on (?P<d>{D})\.)? Please say it again with the price, for example “… at ₹2,100 each”, or with “no money” if none changed\.",
     lambda m: f"{m['i']} ke {m['q']} {m['u']} kitne ke the?" + (f" Khaate mein pichhla rate {m['p']} hai, {m['d']} ko." if m["p"] else "")
               + " Kripya rate ke saath phir se likhiye, jaise “… 2100 ke rate se”. Agar paise nahi badle to “no money” jodiye."),
    (r"Did you give the money back\? Please say how, for example “refund ₹500 cash”\.",
     "Kya aapne paise wapas diye? Kripya bataiye kaise, jaise “500 cash wapas diye”."),
    (rf"(?P<n>.+) owes you (?P<o>{A}), less than the (?P<a>{A}) returned\. If money was given back, please say how, for example “refund (?P<r>{A}) cash”\.",
     r"\g<n> par aapke \g<o> baaki hain, jo \g<a> se kam hai. Agar paise wapas diye to kripya bataiye kaise, jaise “\g<r> cash wapas diye”."),
    (rf"You owe (?P<n>.+) (?P<o>{A}), less than the (?P<a>{A}) returned\. If money was given back, please say how, for example “refund (?P<r>{A}) cash”\.",
     r"Aapko \g<n> ko \g<o> dene hain, jo \g<a> se kam hai. Agar unhone paise wapas diye to kripya bataiye kaise, jaise “\g<r> cash refund”."),
    (rf"Only (?P<q>{N}) (?P<u>\S+) of (?P<i>.+) in stock, so I can't record a sale of (?P<r>{N})\. Record the goods received first if stock arrived\.",
     r"\g<i> sirf \g<q> \g<u> stock mein hai, isliye \g<r> ki bikri nahi likh sakta. Naya maal aaya ho to pehle wo likhiye."),
    (rf"Only (?P<q>{N}) (?P<u>\S+) of (?P<i>.+) in stock, so I can't record (?P<r>{N}) (?:sent back|as damaged or lost|taken home)\.",
     r"\g<i> sirf \g<q> \g<u> stock mein hai, isliye \g<r> ki entry nahi ho sakti."),
    (r"Who returned it\? If a customer .+ Nothing has been recorded yet\.",
     "Kisne wapas kiya? Agar grahak ne wapas kiya, to likhiye **Sharma ne 2 bori cheeni wapas ki 2100 ke rate se**. Agar aapne supplier ko "
     "wapas bheja, to likhiye **Patel Traders ko 2 bori cheeni wapas bheji 1800 ke rate se**. Abhi kuch darj nahi kiya hai."),
    (r"Was that for home, or for the shop\? .+ Nothing has been recorded yet\.",
     "Ye ghar ke liye tha ya dukaan ke liye? Ghar ke liye ho to likhiye **ghar ke liye 2000 liye**. Dukaan ka kharcha ho to bataiye kis cheez "
     "ka, jaise **light bill 2000 bhar diya**. Apne bank mein cash jama karne ki entry nahi chahiye. Abhi kuch darj nahi kiya hai."),
    (r"Did it come out of your stock, or did you pay .+ Nothing has been recorded yet\.",
     "Ye aapke stock se liya, ya dukaan ke paise se kharida? Stock se ho to likhiye **ghar ke liye 2 bori cheeni li**. Paise se ho to likhiye "
     "**ghar ke liye 2000 liye**. Abhi kuch darj nahi kiya hai."),
    (r"Please tell me in two steps: first what arrived, .+ Nothing has been recorded yet\.",
     "Kripya do baar mein bataiye: pehle jo maal aaya, jaise **Patel Traders se 20 bori cheeni aayi**, phir **2 bori cheeni kharab ho gayi**. "
     "Abhi kuch darj nahi kiya hai."),
    (rf"Is that money or goods\? For money, say \*\*Received (?P<a>{A}) from (?P<n>.+?)\*\* or .+ Nothing has been recorded yet\.",
     r"Ye paise the ya maal? Paise ho to likhiye **\g<n> ne \g<a> diye** ya **\g<n> ko \g<a> diye**. Maal ho to item aur kitna, dono likhiye. "
     r"Abhi kuch darj nahi kiya hai."),
    (rf"Is (?P<a>{A}) the price for each, or the total\? Please say it like \*\*(?P<s>(?:.+ returned|Returned) .+?) at (?P=a) each\*\* or \*\*.+\*\*\. Nothing has been recorded yet\.",
     r"\g<a> ek ka rate hai ya kul? Kripya aise likhiye: **\g<s> at \g<a> each** ya **\g<s> for \g<a>**. Abhi kuch darj nahi kiya hai."),
    (r"This looks like a duplicate of entry (?P<e>\S+), saved at (?P<t>\S+): “(?P<s>.+)”\. Not saved yet\. Did it really happen twice\?",
     r"Ye entry \g<e> jaisi hi hai, jo \g<t> par save hui thi (“\g<s>”). Abhi save nahi hui. Kya ye sach mein do baar hua?"),
    (r"This looks like a duplicate of entry (?P<e>\S+), saved at (?P<t>\S+): “(?P<s>.+)”\. Not saved\.",
     r"Ye entry \g<e> jaisi hi hai, jo \g<t> par save hui thi (“\g<s>”). Dobara save nahi ki."),
    (rf"Returned by customers: (?P<a>{A})", r"Grahakon ne wapas kiya: \g<a>"),
    (rf"Sales after returns: \*\*(?P<a>{A})\*\*", r"Wapsi ghatakar bikri: **\g<a>**"),
    (rf"Taken for home, not counted as an expense: (?P<a>{A})", r"Ghar ke liye liya, kharche mein nahi gina: \g<a>"),
    (r"Money you put in needs a small update to the shop's database \(migration 0014\)\. Not saved\. Everything else works as before\.",
     "Apna paisa dukaan mein likhne ke liye database mein ek chhota update (migration 0014) chahiye. Save nahi hua. Baaki sab pehle jaisa chalega."),
    (r"Returns, damaged goods and home use need a small update to the shop's database \(migration 0013\)\. Not saved\. Everything else works as before\.",
     "Wapsi, kharab maal aur ghar ke kharche ke liye database mein ek chhota update (migration 0013) chahiye. Save nahi hua. Baaki sab pehle jaisa chalega."),
    (r"Return (?P<e>\S+) is applied to (?P<b>\S+) from (?P<o>\S+)\. Cancel that return first\.",
     r"Wapsi \g<e> bill \g<b> (\g<o>) mein lagi hai. Pehle wo wapsi cancel kijiye."),
    (rf"Goods returned by customers \(all time\): (?P<r>.+)", r"Grahakon ki wapsi (ab tak): \g<r>"),
    (rf"Taken for home \(all time\): (?P<r>.+)", r"Ghar ke liye liya (ab tak): \g<r>"),
    (rf"That's a question, so I haven't made an entry\.(?: Your book shows \*\*(?P<n>.+?)\*\* owes you \*\*(?P<a>{A})\*\*\.| Your book shows you owe \*\*(?P<m>.+?)\*\* \*\*(?P<b>{A})\*\*\.)? Records → Entries lists everything you have saved\.",
     lambda m: "Ye sawaal lag raha hai, isliye maine entry nahi banayi."
               + (f" Aapke khaate mein **{m['n']}** se **{m['a']}** lene hain." if m["n"] else "")
               + (f" Aapke khaate mein **{m['m']}** ko **{m['b']}** dene hain." if m["m"] else "")
               + " Records → Entries mein aapki saari entry dikhti hain."),
    (r"You said this hasn't happened, so I haven't made an entry\.", "Aapne bataya ki ye hua nahi hai, isliye maine entry nahi banayi."),
    (r"That sounds like something still to come, so I haven't made an entry\. Tell me once it's done\.",
     "Ye abhi hona baaki lag raha hai, isliye maine entry nahi banayi. Ho jaaye to bata dijiye."),
    (r"If a saved entry is wrong, cancel it first: say \*\*Cancel (?P<e>\S+)\*\* with its number from Records → Entries, then tell me the right one\. I haven't made an entry\.",
     r"Agar koi save ki hui entry galat hai, to pehle use cancel kijiye: Records → Entries se number dekh kar **Cancel \g<e>** likhiye, phir sahi wali bataiye. Maine entry nahi banayi."),
    (rf"A bill that isn't paid yet isn't an expense entry\. When you pay it, tell me, for example \*\*Paid (?P<a>{A}) electricity bill\*\*\. Nothing has been recorded\.",
     r"Jo bill abhi bhara nahi hai, wo kharche ki entry nahi hoti. Jab aap bhar dein tab bataiye, jaise **bijli ka bill \g<a> bhara**. Abhi kuch darj nahi hua."),
    (r"Which one do you mean: (?P<x>.+)\? Please say the full name\. Nothing has been recorded yet\.",
     lambda m: f"Aapka matlab kisse hai: {m['x'].replace(' or ', ' ya ')}? Kripya poora naam likhiye. Abhi kuch darj nahi hua."),
    (r"Which item do you mean: (?P<x>.+)\? Nothing has been recorded yet\.",
     lambda m: f"Aapka matlab kis item se hai: {m['x'].replace(' or ', ' ya ')}? Abhi kuch darj nahi hua."),
    (r"You named (?P<x>.+)\. Please tell me one entry at a time, so each one is saved correctly\. Nothing has been recorded yet\.",
     lambda m: f"Aapne {m['x'].replace(' and ', ' aur ')} ka naam liya. Kripya ek baar mein ek entry bataiye, taaki har ek sahi darj ho. Abhi kuch darj nahi hua."),
    (r"You named (?P<x>.+)\. Please tell me one item at a time, so your stock stays right\. Nothing has been recorded yet\.",
     lambda m: f"Aapne {m['x'].replace(' and ', ' aur ')} ka naam liya. Kripya ek baar mein ek item bataiye, taaki stock sahi rahe. Abhi kuch darj nahi hua."),
    (rf"I also see (?P<a>{A})\. If that's a part payment, please record the sale first, then \*\*Received (?P=a) from (?P<n>.+?)\*\*\. Nothing has been recorded yet\.",
     r"Message mein \g<a> bhi hai. Agar ye thoda bhugtaan hai, to pehle bikri darj kijiye, phir **\g<n> ne \g<a> diye** likhiye. Abhi kuch darj nahi hua."),
    (rf"Is (?P<a>{A}) the price for each, or the total\? Please say it like \*\*(?P<v>Sold|Received) (?P<w>.+?) at (?P=a) each\*\* or \*\*(?P=v) (?P=w) for (?P=a)\*\*\. Nothing has been recorded yet\.",
     r"\g<a> har ek ka daam hai, ya poora total? Kripya aise likhiye: **\g<v> \g<w> at \g<a> each** ya **\g<v> \g<w> for \g<a>**. Abhi kuch darj nahi hua."),
    (rf"I see more than one amount\. If part was cash and part UPI, please tell me each one separately, for example \*\*Sold (?P<a>{A}) cash\*\* and then \*\*Sold (?P<b>{A}) by UPI\*\*\. Nothing has been recorded yet\.",
     r"Message mein ek se zyada rakam hai. Agar kuch cash aur kuch UPI se aaya, to dono alag-alag bataiye, jaise **\g<a> ki bikri cash mein**, phir **\g<b> ki bikri UPI se**. Abhi kuch darj nahi hua."),
    (rf"I also see (?P<a>{N}) in your message and I'm not sure what it's for\. Please tell me one entry at a time, so each one is saved correctly\. Nothing has been recorded yet\.",
     r"Message mein \g<a> bhi hai aur samajh nahi aaya ki wo kis liye hai. Kripya ek baar mein ek entry bataiye, taaki har ek sahi darj ho. Abhi kuch darj nahi hua."),
    (r"I can't record money taken out for home or personal use yet, so I haven't made an entry\. Please keep a separate note of it for now\.",
     "Ghar ya apne kharch ke liye nikale paise main abhi darj nahi kar sakta, isliye entry nahi banayi. Filhaal ise alag likh kar rakhiye."),
    (r"I can't record returned or damaged goods yet, so I haven't made an entry\. If the original entry was wrong, you can cancel it: say \*\*Cancel (?P<e>\S+)\*\* with its number from Records → Entries\.",
     r"Wapas aaya ya kharab maal main abhi darj nahi kar sakta, isliye entry nahi banayi. Agar pehli entry hi galat thi, to Records → Entries se number dekh kar **Cancel \g<e>** likhiye."),
    (r"Who took it on credit\? For example \*\*(?P<x>.+?)\*\*\. Nothing has been recorded yet\.",
     r"Udhaar kisne liya? Jaise likhiye **\g<x>**. Abhi kuch darj nahi hua."),
    (r"I couldn't find an item called “(?P<t>.+?)”\. Items I know: (?P<r>.+?)\. If .+? is new, say \*\*(?P<x>.+?)\*\*\. Nothing has been recorded\.",
     r"“\g<t>” naam ka koi item nahi mila. Mere paas ye hain: \g<r>. Agar ye naya hai, to likhiye **\g<x>**. Abhi kuch darj nahi hua."),
    (r"I couldn't find a (?P<w>customer or supplier|customer|supplier) called “(?P<t>.+?)”\. Did you mean (?P<n>.+?)\? If .+? is new, say “(?P<x>.+?)” first\.",
     lambda m: f"“{m['t']}” naam ka koi {_WHO[m['w']]} nahi mila. Kya aapka matlab {m['n']} hai? Agar ye naye hain, to pehle “{m['x']}” likhiye."),
    (r"I couldn't find a (?P<w>customer or supplier|customer|supplier) called “(?P<t>.+?)”\. I know: (?P<r>.+?)\. If .+? is new, say “(?P<x>.+?)” first\.",
     lambda m: f"“{m['t']}” naam ka koi {_WHO[m['w']]} nahi mila. Mere paas ye hain: {m['r']}. Agar ye naye hain, to pehle “{m['x']}” likhiye."),
    (r"I couldn't find anyone called “(?P<t>.+?)” in your book\. Records → Customers and suppliers lists everyone\. If they're new, say \*\*(?P<x>.+?)\*\*\.",
     r"Aapke khaate mein “\g<t>” naam ka koi nahi mila. Records → Grahak aur supplier mein sab dikhte hain. Agar ye naye hain, to likhiye **\g<x>**."),
    (r"Which (?P<w>customer or supplier|customer|supplier): (?P<r>.+)\?", lambda m: f"Kaunse {_WHO[m['w']]}: {m['r']}?"),
    (r"(?P<n>.+) is a (?P<a>customer|supplier), not a (?P<b>customer|supplier)\.",
     lambda m: f"{m['n']} aapke khaate mein {_WHO[m['a']]} hain, {_WHO[m['b']]} nahi."),
    (r"(?P<n>.+) is a (?P<a>customer|supplier) in your book, so they can't (?:owe you|be owed) an opening balance this way\.",
     lambda m: f"{m['n']} aapke khaate mein {_WHO[m['a']]} hain, isliye unka purana balance is tarah nahi likh sakte."),
    (rf"That's more than the (?P<a>{A}) outstanding for (?P<n>.+)\. Please check the amount\.",
     r"Ye \g<n> ke baaki \g<a> se zyada hai. Kripya rakam check kar lijiye."),
    (r"(?P<n>.+) (?:owes you nothing|has no unpaid bills) right now, so there's no invoice to apply this to\.",
     r"\g<n> ka abhi kuch baaki nahi hai, isliye ye kisi bill mein nahi lag sakta."),
    (r"Invoice (?P<i>\S+) belongs to (?P<n>.+), not (?P<m>.+)\.", r"Bill \g<i> \g<n> ka hai, \g<m> ka nahi."),
    (r"Invoice (?P<i>\S+) is already fully paid\.", r"Bill \g<i> ka poora bhugtaan ho chuka hai."),
    (rf"Invoice (?P<i>\S+) has only (?P<a>{A}) outstanding, less than (?P<b>{A})\.", r"Bill \g<i> mein sirf \g<a> baaki hain, jo \g<b> se kam hai."),
    (r"I couldn't find invoice (?P<i>.+)\.", r"Bill \g<i> nahi mila."),
    (rf"Is that a payment or goods\? If (?P<n>.+?) paid you, say \*\*Received (?P<a>{A}) from (?P=n)\*\*\. If goods arrived, tell me the item and unit, for example \*\*(?P<x>.+?)\*\*\. Nothing has been recorded yet\.",
     r"Ye paise hain ya maal? Agar \g<n> ne paise diye, to likhiye **\g<n> ne \g<a> diye**. Agar maal aaya, to item aur unit bataiye, jaise **\g<x>**. Abhi kuch darj nahi hua."),
    (r"Who was the payment from\?", "Paise kisne diye?"), (r"Who was the payment to\?", "Paise kisko diye?"),
    (r"How much was paid\? Please give the amount in rupees\.", "Kitne paise diye gaye? Kripya rakam rupaye mein likhiye."),
    (rf"How much did you get for the (?P<q>{N}) (?P<u>\S+) of (?P<i>.+?)\? Give the total or the rate, e\.g\. “at (?P<a>{A}) each”\.",
     r"\g<i> ke \g<q> \g<u> ke kitne paise mile? Total ya rate likhiye, jaise “at \g<a> each”."),
    (r"Which supplier was this from\? I need the name to keep the bill, for example “(?P<x>.+)”\.",
     r"Ye kis supplier se aaya? Bill rakhne ke liye naam chahiye, jaise “\g<x>”."),
    (r"That date doesn't exist\. Please check the day and month\.", "Ye tareekh hoti hi nahi. Kripya din aur mahina check kar lijiye."),
    (r"I read dates as day/month, like (?P<a>\S+) for (?P<b>\d+) December\. Please check that date\.",
     r"Main tareekh din/mahina padhta hoon, jaise \g<b> December ke liye \g<a>. Kripya tareekh check kar lijiye."),
    (rf"Your book shows you owe \*\*(?P<n>.+?)\*\* \*\*(?P<a>{A})\*\*, which matches what you said\.",
     r"Aapke khaate mein **\g<n>** ko **\g<a>** dene hain, jo aapki baat se milta hai."),
    (rf"Your book shows you owe \*\*(?P<n>.+?)\*\* \*\*(?P<a>{A})\*\*, not (?P<b>{A})\. I haven't changed anything\. If a purchase or payment is missing, tell me what happened \(for example \*\*Paid (?P<c>{A}) to (?P=n)\*\*\)\. If it's money from before you started, say \*\*(?P<x>.+?)\*\*\.",
     r"Aapke khaate mein **\g<n>** ko **\g<a>** dene hain, \g<b> nahi. Maine kuch badla nahi. Agar koi kharid ya bhugtaan chhoot gaya hai, to bataiye (jaise **\g<n> ko \g<c> diye**). Agar ye pehle ka hisaab hai, to likhiye **\g<x>**."),
    (rf"Your book shows \*\*(?P<n>.+?)\*\* owes you \*\*(?P<a>{A})\*\*, not (?P<b>{A})\. I haven't changed anything\. If a sale or payment is missing, tell me what happened \(for example \*\*Received (?P<c>{A}) from (?P=n)\*\*\)\. If it's money from before you started, say \*\*(?P<x>.+?)\*\*\.",
     r"Aapke khaate mein **\g<n>** se **\g<a>** lene hain, \g<b> nahi. Maine kuch badla nahi. Agar koi bikri ya bhugtaan chhoot gaya hai, to bataiye (jaise **\g<n> ne \g<c> diye**). Agar ye pehle ka hisaab hai, to likhiye **\g<x>**."),
    (r"I can't work out profit yet, because I don't know what your goods cost you\.",
     "Munafa main abhi nahi nikaal sakta, kyunki mujhe nahi pata ki maal aapko kitne ka pada."),
    (r"Nothing recorded (?P<p>today|yesterday|this week|last week|this month|last month) yet\. Record a sale like (?P<x>\*\*.+?\*\*) or an expense like (?P<y>\*\*.+?\*\*)\.",
     lambda m: f"{_PERIOD[m['p']]} abhi kuch darj nahi hai. Bikri aise likhiye: {m['x']}, ya kharcha aise: {m['y']}."),
    (rf"You (?P<v>spent|received) \*\*(?P<a>{A})\*\* on (?P<c>.+?) in \*\*(?P<p>.+?)\*\* \((?P<n>\d+) transactions?\)\.",
     lambda m: f"**{m['p']}** mein {m['c']} " + (f"par **{m['a']}** kharch hue" if m["v"] == "spent" else f"se **{m['a']}** mile") + f" ({m['n']} transactions)."),
    (r"Biggest payments for \*\*(?P<p>.+?)\*\*:", r"**\g<p>** ke sabse bade bhugtaan:"),
    (r"Largest amounts received for \*\*(?P<p>.+?)\*\*:", r"**\g<p>** mein mili sabse badi rakam:"),
    (rf"\*\*Removed (?P<n>.+?)\.\*\* Over the next (?P<k>\d+) days:", r"**\g<n> hata diya.** Agle \g<k> dinon mein:"),
    (r"Current stock:", "Abhi ka stock:"),
    (rf"Reorder when below: (?P<q>{N}) (?P<u>\S+)", r"Kab mangwana hai: \g<q> \g<u> se neeche"),
    (r"Which customer should the reminder be for\?", "Reminder kis grahak ke liye banaun?"),
    (r"What's the new (?P<w>customer|supplier)'s name\? For example (?P<x>\*\*.+?\*\*)\.(?P<r> A mobile number needs 10 digits\.)?",
     lambda m: f"Naye {_WHO[m['w']]} ka naam kya hai? Jaise {m['x']}." + (" Mobile number 10 ankon ka hota hai." if m["r"] else "")),
    (r"What do you count (?P<n>.+?) in: bags, cartons, tins, kg, pieces\? For example (?P<x>\*\*.+?\*\*)\.",
     r"\g<n> kis unit mein ginte hain: bags, cartons, tins, kg, pieces? Jaise \g<x>."),
    (r"How much was the (?P<c>.+?) expense\? For example (?P<x>\*\*.+?\*\*)\.", r"\g<c> ka kharcha kitna tha? Jaise \g<x>."),
    (r"That's a question, so I haven't made an entry\. \*\*(?P<i>.+?)\*\*: (?P<q>\S+) (?P<u>\S+) in stock now\. To see whether you can afford it, tell me what it will cost, for example (?P<x>\*\*.+?\*\*)",
     r"Ye sawaal lag raha hai, isliye maine entry nahi banayi. **\g<i>**: abhi \g<q> \g<u> stock mein hai. Kharid sakte hain ya nahi, ye dekhne ke liye bataiye ki kitna lagega, jaise \g<x>"),
    (r"Yes\. Say \*\*Cancel (?P<e>\S+)\*\* \(use the entry number from Records → Entries\) or \*\*Undo the last entry\*\*\. I'll show what changes before anything is saved, and the old entry stays in your records, marked as cancelled\.",
     r"Ji haan. Likhiye **Cancel \g<e>** (number Records → Entries mein milega) ya **last entry hatao**. Save karne se pehle main dikhaunga ki kya badlega, aur purani entry cancel ke nishaan ke saath aapke records mein rahegi."),
    (rf"It stays above (?P<a>{A}) the whole time", r"Poore samay \g<a> se upar rahega"),
    (rf"This counts from (?P<d>{D}), the last date in your statement\. Add a newer statement for a fresh forecast\.",
     r"Ye andaaza \g<d> se hai, jo aapke statement ki aakhri tareekh hai. Naye andaaze ke liye naya statement jodiye."),
    (rf"Your bank balance was \*\*(?P<a>{A})\*\* on (?P<d>{D}), the latest date in your statements\. That adds up the (?P<n>\d+) bank accounts in your statements\.",
     r"\g<d> ko aapka bank balance **\g<a>** tha, jo aapke statements ki aakhri tareekh hai. Ismein aapke \g<n> bank accounts jude hain."),
    (r"Your statement doesn't show a balance \(UPI app lists don't\), so I can't tell your bank balance or forecast it\. Add a bank statement to see that\.",
     "Aapke statement mein balance nahi hai (UPI app ki list mein nahi hota), isliye main bank balance ya andaaza nahi bata sakta. Iske liye bank statement jodiye."),
    (r"I can only delay regular money that shows up in your bank statement(?:: (?P<n>.+?)\.|, and I don't see any yet\.) For anyone else, try an amount, for example (?P<x>\*\*.+?\*\*)",
     lambda m: "Main sirf wahi regular paise aage kar sakta hoon jo aapke bank statement mein dikhte hain"
               + (f": {m['n']}." if m["n"] else ", aur abhi aise koi nahi dikhe.") + f" Baaki logon ke liye rakam likhiye, jaise {m['x']}"),
    (r"What's the total for all of them\? For example (?P<x>\*\*.+?\*\*)", r"Sabka total kitna hai? Jaise \g<x>"),
    (r"This name was added and cancelled before, and the shop's database needs a small update \(migration 0012\) before it can be used again\. Not saved\. For now, please use a slightly different name\.",
     "Ye naam pehle joda aur cancel kiya gaya tha. Ise phir se use karne ke liye database mein chhota update (migration 0012) chahiye. Save nahi hua. Filhaal thoda alag naam likhiye."),
    (r"Please give the quantity with at most 3 decimals\.", "Kripya quantity mein point ke baad zyada se zyada 3 ank likhiye."),
    # the correction slip
    (r"Cancels: (?P<e>\S+) \((?P<x>.+)\)", lambda m: f"Cancel hogi: {m['e']} ({translate_line(m['x'])})"),
    (r"Removes from your items: (?P<x>.+)", r"Aapke items se hatega: \g<x>"),
    (r"Removes from your customers and suppliers: (?P<x>.+)", r"Aapke grahak aur supplier se hatega: \g<x>"),
    (r"(?P<i>.+) stock after saving: (?P<x>.+)", r"Save karne ke baad \g<i> ka stock: \g<x>"),
    (r"They owe you \((?P<n>.+)\) after saving: (?P<x>.+)", r"Save karne ke baad \g<n> se lene honge: \g<x>"),
    (r"You owe them \((?P<n>.+)\) after saving: (?P<x>.+)", r"Save karne ke baad \g<n> ko dene honge: \g<x>"),
    (r"Sales paid now \(all time\): (?P<x>.+)", r"Turant mili bikri (ab tak ki): \g<x>"),
    (r"Expenses \(all time\): (?P<x>.+)", r"Kharche (ab tak ke): \g<x>"),
    (r"Reason: (?P<x>.+)", r"Wajah: \g<x>"),
    (r"(?P<e>\S+) stays in your records, marked as cancelled\. Nothing is deleted\.",
     r"\g<e> aapke records mein cancel ke nishaan ke saath rahegi. Kuch mitaya nahi jaata."),
    (r"⚠ (?P<i>.+) is already below its reorder level of (?P<r>\S+)", r"⚠ \g<i> pehle se reorder level \g<r> se neeche hai"),
    (r"There's no entry to cancel yet\.", "Abhi cancel karne ke liye koi entry nahi hai."),
    (r"I couldn't read any transactions in this file(?P<r> \(the dates or amounts aren't in a form I know\))?\. Please download the statement for a longer period, as CSV or Excel\.",
     lambda m: "Is file mein koi transaction nahi mili" + (" (tareekh ya rakam us roop mein nahi hai jo main padh sakta hoon)" if m["r"] else "")
               + ". Kripya lambe samay ka statement CSV ya Excel mein download kijiye."),
]
_PERIOD = {"today": "Aaj", "yesterday": "Kal", "this week": "Is hafte", "last week": "Pichhle hafte", "this month": "Is mahine", "last month": "Pichhle mahine"}
_PERIODS = ("|".join(_PERIOD) + r"|this year|on \d{1,2} [A-Z][a-z]{2} \d{4}|in the last \d+ days|in [A-Z][a-z]+ \d{4}|in \d{4}"
            r"|from \d{2} [A-Z][a-z]{2} to \d{2} [A-Z][a-z]{2} \d{4}|since \d{1,2} [A-Z][a-z]{2} \d{4}")


def _span(p: str) -> str:
    """A period, ready for "ki bikri" or "ka kharcha" after it."""
    if m := re.fullmatch(r"in the last (\d+) days", p):
        return f"Pichhle {m[1]} din"
    if m := re.fullmatch(r"since (.+)", p):
        return f"{m[1]} se ab tak"
    if m := re.fullmatch(r"from (.+) to (.+)", p):
        return f"{m[1]} se {m[2]} tak"
    return _PERIOD.get(p) or ("Is saal" if p == "this year" else re.sub(r"^(?:on|in) ", "", p))


def _in(p: str) -> str:
    return _span(p) + ("" if _span(p).endswith("tak") else " mein")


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
    (rf"New customers: (?P<a>{N})", r"Naye grahak: \g<a>"),
    (rf"New suppliers: (?P<a>{N})", r"Naye supplier: \g<a>"),
    (r"Old dues customers owe you: (?P<a>.+)", r"Grahakon ka purana baaki: \g<a>"),
    (r"Old dues you owe suppliers: (?P<a>.+)", r"Suppliers ka purana baaki: \g<a>"),
    (rf"New items: (?P<a>{N})", r"Naye items: \g<a>"),
    (r"Stock counts updated: (?P<a>.+)", r"Stock badla: \g<a>"),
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
    (r"That's goods and a balance in one message\. Please tell me one at a time, so each one is saved correctly\. Nothing has been recorded yet\.",
     "Ismein maal bhi hai aur baaki bhi. Kripya ek-ek karke bataiye, taaki sab sahi save ho. Abhi kuch darj nahi hua."),
    (rf"You owe \*\*(?P<n>.+?)\*\* \*\*(?P<a>{A})\*\*:", r"**\g<n>** ko aapko **\g<a>** dene hain:"),
    (rf"\*\*(?P<n>.+?)\*\* has nothing outstanding\. An advance of \*\*(?P<a>{A})\*\* is still with (?P<w>you|them)\.", lambda m: f"**{m['n']}** ka kuch baaki nahi hai. Unka **{m['a']}** advance abhi aapke paas hai." if m["w"] == "you" else f"**{m['n']}** ka kuch baaki nahi hai. Aapka **{m['a']}** advance abhi unke paas hai."),
    (r"\*\*(?P<n>.+?)\*\* has nothing outstanding\.", r"**\g<n>** ka kuch baaki nahi hai."),
    # ---- the shop's own sales and expenses ----
    (rf"Sold most (?P<p>{_PERIODS}):", lambda m: f"{_in(m['p'])} sabse zyada bika:"),
    (rf"(?P<i>.+): \*\*(?P<q>{N} \S+)\*\* sold, (?P<l>{N}) left", r"\g<i>: **\g<q>** bike, \g<l> bache"),
    (r"By quantity, from sales recorded with an item\. Counter totals don't say which items were sold\.",
     "Ye ginti ke hisaab se hai, un bikri se jinmein item likha tha. Counter ki kul bikri se item pata nahi chalta."),
    (rf"No item sales are recorded in your book (?P<p>{_PERIODS})\. Counter totals don't say which items were sold\.",
     lambda m: f"{_span(m['p'])} ki koi item wali bikri khaate mein nahi hai. Counter ki kul bikri se item pata nahi chalta."),
    (r"Which item\? For example \*\*How much sugar did I sell in December\?\*\* Nothing has been recorded\.",
     "Kaunsa item? Jaise poochiye **December mein kitni cheeni bechi?** Abhi kuch darj nahi hua."),
    (rf"Sales (?P<p>{_PERIODS}): \*\*(?P<a>{A})\*\*", lambda m: f"{_span(m['p'])} ki bikri: **{m['a']}**"),
    (rf"Sales to \*\*(?P<n>.+?)\*\* (?P<p>{_PERIODS}): \*\*(?P<a>{A})\*\*", lambda m: f"{_in(m['p'])} **{m['n']}** ko bikri: **{m['a']}**"),
    (rf"Paid to suppliers (?P<p>{_PERIODS}): \*\*(?P<a>{A})\*\*", lambda m: f"{_in(m['p'])} suppliers ko diye: **{m['a']}**"),
    (rf"No sales or expenses are recorded in your book (?P<p>{_PERIODS})\.", lambda m: f"{_span(m['p'])} ki koi bikri ya kharcha aapke khaate mein darj nahi hai."),
    (r"From entries saved in your book\.", "Ye aapke khaate mein save hui entries se hai."),
    (r"That's still to come, so nothing is recorded for it yet\.", "Wo samay abhi aana baaki hai, isliye abhi kuch darj nahi hai."),
    (rf"\*\*(?P<i>.+?)\*\*: none sold(?: to \*\*(?P<n>.+?)\*\*)? (?P<p>{_PERIODS})\.",
     lambda m: f"**{m['i']}**: {_in(m['p'])} " + (f"**{m['n']}** ko " if m["n"] else "") + "kuch nahi bika."),
    (rf"\*\*(?P<i>.+?)\*\*: (?P<q>{N}) (?P<u>\S+) sold(?: to \*\*(?P<n>.+?)\*\*)? (?P<p>{_PERIODS})\.(?: (?P<b>{N}) \S+ came back\.)?",
     lambda m: f"**{m['i']}**: {_in(m['p'])} " + (f"**{m['n']}** ko " if m["n"] else "") + f"{m['q']} {m['u']} bike."
               + (f" {m['b']} {m['u']} wapas aaye." if m["b"] else "")),
    (rf"Expenses (?P<p>{_PERIODS}): \*\*(?P<a>{A})\*\*", lambda m: f"{_span(m['p'])} ka kharcha: **{m['a']}**"),
    (rf"(?P<c>[A-Z][\w&, ]+?) (?P<p>{_PERIODS}): \*\*(?P<a>{A})\*\*", lambda m: f"{m['c']} ({_span(m['p'])}): **{m['a']}**"),
    (r"Paid on the spot: (?P<a>.+)", r"Turant mile: \g<a>"),
    (r"On credit \(invoices\): (?P<a>.+)", r"Udhaar par (bill): \g<a>"),
    (r"These are from entries saved in your book; bank-statement spending is separate\.",
     "Ye aapke khaate mein save hui entries se hai; bank statement ka kharcha alag hai."),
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
    (r"Is (?P<y>\d{4}) the year or the amount\?", r"\g<y> saal hai ya rakam?"),
    (r"For the year, ask \*\*How much did I sell in (?P<y>\d{4})\?\*\* For the amount, say .+", r"Saal ke liye poochhiye **\g<y> mein kitna becha?** Rakam ke liye boliye **₹\g<y> cash mein becha**."),
    (r"To save it, please press \*\*Confirm\*\* on the slip\. I never save from a typed message\.", "Save karne ke liye parchi par **Confirm** dabaiye. Main likhe hue message se kabhi save nahi karta."),
    (r"You're welcome! Your book is here whenever you need it\.", "Aapka swagat hai! Jab zaroorat ho, aapka khaata yahin hai."),
    (r"All right\. Tell me a sale, payment or expense, or ask about your stock and dues\.", "Theek hai. Bikri, payment ya kharcha bataiye, ya stock aur udhaar ke baare mein poochhiye."),
    (r"I can only take one entry at a time\. After you confirm this one, please tell me the next\.", "Main ek baar mein ek hi entry le sakta hoon. Ise confirm karne ke baad agli bataiye."),
    (r"and (?P<n>\d+) more\. Open \*\*Records\*\* for the full list\.", r"aur \g<n>. Poori list ke liye **Records** kholiye."),
    (r"Nothing is saved\. To clear the slip, press \*\*Cancel\*\* on it\.", "Kuch save nahi hua. Parchi hataane ke liye us par **Cancel** dabaiye."),
    (r"Cash kept or left in the till isn't a sale, so I haven't made an entry\. I don't track the cash in the till\. To record the day's counter total, say \*\*.+?\*\*\.", "Galle mein rakha ya bacha cash bikri nahi hai, isliye maine entry nahi banayi. Galle ka cash main nahi ginta. Din ki kul bikri likhne ke liye boliye **Aaj ₹5,000 ki bikri hui cash mein**."),
    (r"That's how much sales went up or down, not a sale, so I haven't made an entry\. Ask .+", "Ye bikri ke badhne ya ghatne ki baat hai, koi bikri nahi, isliye maine entry nahi banayi. Apne aankde dekhne ke liye poochiye **Is hafte kitna becha?**"),
    (r"I can't write off what a customer owes yet, so I haven't made an entry and their balance stays as it is\.", "Kisi ka udhaar maaf karna main abhi nahi likh sakta, isliye maine entry nahi banayi. Unka baaki waisa hi rahega."),
    (r"If a cheque bounced and its payment is already saved, cancel that payment: say \*\*Cancel (?P<e>\S+)\*\* with its own number from Records → Entries, and the amount is due again\. I haven't made an entry\.", r"Agar cheque bounce hua aur uska payment pehle se save hai, to us payment ko cancel kijiye: Records → Entries se uska number dekh kar **Cancel \g<e>** likhiye, phir rakam dobara baaki dikhegi. Maine entry nahi banayi."),
    (rf"Your book shows nothing due (?P<w>from|to) \*\*(?P<n>.+?)\*\*\. Nothing has been recorded yet\.", lambda m: f"Aapke khaate mein **{m['n']}** {'se kuch lena' if m['w'] == 'from' else 'ko kuch dena'} baaki nahi hai. Abhi kuch darj nahi hua."),
    (rf"Your book shows \*\*(?P<n>.+?)\*\* owes you \*\*(?P<a>{A})\*\*\. If all of it was paid, say .+? Nothing has been recorded yet\.", r"Aapke khaate mein **\g<n>** se **\g<a>** lene hain. Agar poora mil gaya, to likhiye **\g<n> ne \g<a> diye**. Abhi kuch darj nahi hua."),
    (rf"Your book shows you owe \*\*(?P<n>.+?)\*\* \*\*(?P<a>{A})\*\*\. If you paid all of it, say .+? Nothing has been recorded yet\.", r"Aapke khaate mein **\g<n>** ko **\g<a>** dene hain. Agar poora de diya, to likhiye **\g<n> ko \g<a> diye**. Abhi kuch darj nahi hua."),
    (r"I don't know prices that haven't happened yet, and I don't keep a price list\. You decide the price; say it with each sale\.", "Aage ka daam mujhe nahi pata, aur main rate list nahi rakhta. Daam aap tay kijiye aur har bikri ke saath bataiye."),
    (r"I don't keep who sold what, so I can't tell\. I know your stock, sales, dues, payments and expenses\.", "Kisne kya becha, ye main nahi rakhta, isliye bata nahi sakta. Mujhe aapka stock, bikri, udhaar, payment aur kharcha pata hai."),
    (r"I can't tell how long stock will last yet\. I can show what's in stock now, for example .+", "Stock kitne din chalega, ye main abhi nahi bata sakta. Abhi kitna stock hai, ye dikha sakta hoon, jaise **Chawal kitna bacha hai?**"),
    (r"You changed something halfway, so I haven't guessed\. Please say the final entry once, for example .+?\*\*\. Nothing has been recorded yet\.", "Aapne beech mein kuch badla, isliye maine andaaza nahi lagaya. Kripya poori entry ek baar phir boliye, jaise **Sharma ko 5 bori cheeni ₹2,100 ek ke hisaab se bechi**. Abhi kuch darj nahi hua."),
    (r"I can't work that out for goods yet, and nothing has been recorded\. .+", "Maal ke liye ye hisaab main abhi nahi laga sakta, aur kuch darj nahi hua. Kiska kitna baaki hai, ye dikha sakta hoon, jaise **Sharma ka kitna baaki hai?**, ya paise ka sawaal, jaise **agar 10 Jan ko ₹20,000 kharch karun to?**"),
    (r"I didn't understand that one, so I haven't guessed\. Try .+", "Ye main samajh nahi paaya, isliye andaaza nahi lagaya. Aise poochiye: **Kiska kitna baaki hai?**, **Pichhle mahine kitna becha?**, **December mein kya kharida?** ya **Cheeni kitni bachi hai?**"),
    (r"Your statement ends on (?P<d>.+?), so this estimate only reaches days that have already passed\. Please add a newer statement\.", r"Aapka statement \g<d> tak ka hai, isliye ye andaaza un dinon ka hai jo beet chuke hain. Kripya naya statement jodiye."),
    (r"You have (?P<n>\d+) (?P<k>customers|suppliers):", lambda m: f"Aapke {m['n']} {'grahak' if m['k'] == 'customers' else 'supplier'} hain:"),
    (r"You have no (?P<k>customers|suppliers) in your book yet\.", lambda m: f"Aapke khaate mein abhi koi {'grahak' if m['k'] == 'customers' else 'supplier'} nahi hai."),
    (rf"(?P<i>\*\*.+?\*\*) (?P<p>so far|{_PERIODS}):", lambda m: f"{m['i']}, {_at(m['p'])}:"),
    (rf"Nobody (?P<v>bought|delivered) (?P<i>\*\*.+?\*\*) (?P<p>so far|{_PERIODS}), as far as your book shows\.", lambda m: f"Khaate ke hisaab se {_at(m['p'])} {m['i']} {'kisi ne nahi kharida' if m['v'] == 'bought' else 'kisi ne nahi bheja'}."),
    (rf"(?P<w>.+?) (?P<v>bought|delivered) (?P<q>{N}) (?P<u>\S+), last on (?P<d>.+)", lambda m: f"{m['w']}: {m['q']} {m['u']} {'kharida' if m['v'] == 'bought' else 'bheja'}, aakhri baar {m['d']}"),
    (rf"(?P<w>.+?): (?P<q>{N}) (?P<u>\S+), last on (?P<d>.+)", lambda m: f"{m['w']}: {m['q']} {m['u']}, aakhri baar {m['d']}"),
    (rf"No sale to (?P<n>\*\*.+?\*\*) is recorded in your book (?P<p>so far|{_PERIODS})\.", lambda m: f"{_at(m['p'])} {m['n']} ko koi bikri khaate mein darj nahi hai."),
    (rf"Supplier bills(?: from (?P<n>\*\*.+?\*\*))? (?P<p>so far|{_PERIODS}): (?P<a>\*\*.+?\*\*)", lambda m: f"{_at(m['p'])} {(m['n'] + ' ke') if m['n'] else 'suppliers ke'} bill: {m['a']}"),
    (r"and (?P<n>\d+) more(?: items)?", r"aur \g<n>"),
    (rf"(?P<r>.+ received .+\.) Last on (?P<d>.+)\.", lambda m: f"{translate_line(m['r'])} Aakhri baar {m['d']}."),
    (r"I couldn't find (?P<i>\S+) in your book\. Ask \*\*Who owes me money\?\*\* to see the unpaid ones\.", r"\g<i> aapke khaate mein nahi mila. Baaki bill dekhne ke liye poochiye **Kiska kitna baaki hai?**"),
    (r"How much does (?P<n>.+) owe you\?", r"\g<n> ke aapko kitne dene hain?"),
    (r"I couldn't fit that change in, so the slip above still shows the old details\. .+", "Ye badlaav main parchi mein nahi jod paaya, isliye upar wali parchi mein purani jaankari hi hai. Kripya us par **Cancel** dabaiye, phir poori entry ek saath boliye, jaise **Sharma ko 3 bori cheeni ₹2,100 ek ke hisaab se bechi**."),
    (r"If that didn't happen, press \*\*Cancel\*\* on the slip above\. Nothing is saved until you press Confirm\.", "Agar aisa nahi hua, to upar wali parchi par **Cancel** dabaiye. Jab tak aap Confirm nahi dabate, kuch save nahi hota."),
    (r"That entry is already saved\. To change it, say \*\*Cancel (?P<e>E\d+)\*\*, then tell me the right one\.", r"Ye entry save ho chuki hai. Badalne ke liye **Cancel \g<e>** kahiye, phir sahi entry bataiye."),
    (r"\(The AI's answer didn't pass our checks, so this answer comes from free mode\.\)",
     "(AI ka jawab hamari jaanch mein sahi nahi nikla, isliye ye jawab free mode se hai.)"),
    (r"I may have picked the wrong person \((?P<w>.+?)\), so I haven't made an entry\. Please say it again with the name\.",
     r"Shayad maine galat naam samajh liya (\g<w>), isliye entry nahi banayi. Kripya naam ke saath phir se boliye."),
    (r"I may have read a number wrongly, so I haven't made an entry\. Please say it again with the figures, for example \*\*(?P<e>.+?)\*\*\.",
     "Shayad maine koi number galat padh liya, isliye entry nahi banayi. Kripya figures ke saath phir se boliye, jaise **Sharma ko 2 bori cheeni ₹2,100 mein bechi**."),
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
    (r"I couldn't find an item called “(?P<t>.+?)”\. Items I know: (?P<r>.+?)\.", r"“\g<t>” naam ka koi item nahi mila. Mere paas ye hain: \g<r>."),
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
    (r"Saving is switched off until the app's LEDGER_SECRET is set\.(?P<r>.*)",
     r"App ki setting (LEDGER_SECRET) poori hone tak save band hai.\g<r>"),

    # ---- file imports -----------------------------------------------------------------------
    (r"I couldn't tell what this file holds\. Use the template: for items the columns are Item, Unit, Stock, Reorder level; for people they are Name, Type, Phone, Old dues\.",
     "Is file mein kya hai, ye samajh nahi aaya. Kripya template use kijiye: items ke liye columns Item, Unit, Stock, "
     "Reorder level; logon ke liye Name, Type, Phone, Old dues."),
    (r"Please upload a bank statement CSV first \(or try the sample data\), then ask me about your cash flow\.",
     "Pehle bank statement upload kijiye (ya sample data dekhiye), phir cash flow ke baare mein poochiye."),
    (rf"I checked \*\*(?P<f>.+?)\*\*: (?P<a>{N}) new (?P<w>items|customers and suppliers) to add(?P<u>, (?P<b>{N}) (?P<k>balances|stock counts) to update)?, (?P<s>{N}) skipped \(already in your book or repeated\), (?P<e>{N}) with a problem\.(?P<rest>.*)",
     lambda m: (f"Maine **{m['f']}** check ki: {m['a']} naye {'items' if m['w'] == 'items' else 'grahak aur supplier'} judenge"
                + (f", {m['b']} {'items ka stock badlega' if m['k'] == 'stock counts' else 'balance badlenge'}" if m['u'] else "")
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
    (r"(?P<x>.+) \(phone number not clear, so left out\)", lambda m: row_note(m["x"]) + " (phone number saaf nahi tha, isliye chhod diya)"),
    (r"already in your book", "aapke khaate mein pehle se hai"),
    (r"balance already matches", "balance pehle se sahi hai"),
    (r"stock already matches", "stock pehle se sahi hai"),
    (r"is counted in (?P<a>\S+) in your book but (?P<b>\S+) in the file", r"aapke khaate mein \g<a> mein gina jaata hai, file mein \g<b> mein"),
    (r"is the same item as another row \((?P<a>.+)\)", r"file mein ye item do baar hai (\g<a>)"),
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

_COMPILED = [(re.compile(p), r) for p, r in [*FABRIC_RULES, *MORE_RULES, *RULES]]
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
