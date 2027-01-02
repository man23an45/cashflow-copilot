"""The last look before a slip: has anything in the message been left out of it?

A slip that looks right but isn't is the worst thing this app can do. The rules read what they know; this reads what they
skipped: a number word, a unit the shop doesn't use, "half paid", "last week", a second thing that happened, a second name.
If something that changes the entry wasn't used, the app asks. If a word was merely not understood, the slip says so.
Every reason here came out of the red-team round of 1 Jan 2027 (tests/test_careful.py)."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from app.chat import numbers, reading
from app.clock import today

I = re.IGNORECASE
END = " Nothing has been recorded yet."
ASK_DAY = "Which day was that? Please say the date, for example **on 28 Dec**." + END
ASK_FIGURE = "I couldn't read one of the numbers in that message. Please type it in figures, for example **28000** or **2.5**." + END
ASK_PART = ("It sounds like only part of it was paid, or it's still to be paid. Please tell me one step at a time: first the sale on credit, "
            "then the money you got, for example **Received ₹2,000 from Sharma**." + END)
ASK_ONE = "That sounds like two things in one message. Please tell me one at a time, so each one is saved correctly." + END
ASK_EXTRA = ("I can't put a discount, GST, free goods or other charges on a slip yet. Please tell me the final amount, for example **Sold 3 bags of "
             "sugar to Sharma for ₹5,700**." + END)
ASK_WAY = "Did that money come in or go out? Please say it like **Received ₹5,000 from Sharma** or **Paid ₹5,000 to Patel Traders**." + END
ASK_BILL = "That sounds like a price, a bill or a habit, not money you've paid. When you pay it, tell me, for example **Paid ₹2,000 electricity bill**." + END
ASK_TILL = ("I can't record money that is missing from the till, or extra in it. If it was a sale or an expense, tell me which, for example **Sold ₹500 cash** or **Paid ₹500 tea**." + END)
ASK_PERIOD = ("I save sales one day at a time. Please tell me the day, for example **Sold ₹8,500 cash on 28 Dec**, or ask **How much did I sell last month?**" + END)
NOT_READ = ("I couldn't read that as an entry. Please say it in a simple way, for example **Received ₹5,000 from Sharma**, **Paid ₹200 petrol** or **Sold 2 bags of sugar "
            "to Sharma at ₹2,100 each**." + END)
ASK_WHAT = "I'm not sure what happened there. Please say it in a simple way, for example **Sold 2 bags of sugar to Sharma at ₹2,100 each**." + END
ASK_YEAR = "That day is still to come this year, so it would go in as {d}. Please say the date with its year." + END

_MON = reading._MON
VAGUE_DAY = re.compile(rf"\b(?:last|past|previous|pichh?l[aei]|guzr[ei]|earlier\s+this|this|is|iss)\s+(?:week|month|year|haft[ea]|mahin[ea]|saal)\b|\b(?:a|few|some|kuch|kai|couple\s+of|\d+)\s+"
                       rf"(?:days?|weeks?|months?|years?|din|haft[eao]n?|mahin[eao]n?)\s+(?:ago|back|pehle|pahle|pahale|pehele)\b|\b(?:recently|the\s+other\s+day|long\s+ago|earlier|kuch\s+din|us\s+din|"
                       rf"(?:in|during)\s+(?:{_MON}))\b|\bweekend\b", I)
PART = re.compile(r"\b(?:half|partly|partial\w*|some|few|rest|remaining|baad\s+(?:me|mein)|later|pending|due|balance|baaki|baki|advance|installments?|emi|on\s+delivery|cod|unpaid|instal\w*)\b", I)
SETTLED = re.compile(r"\b(?:paid|full(?:y)?\s+pa\w+|payment\s+(?:received|done|made)|received\s+(?:full\s+)?payment|paise\s+mil\w*|settled|clear(?:ed)?)\b", I)
EXTRAS = re.compile(r"\b(?:discount|percent|off|chhoot|chhut|choot|gst|tax|free|plus|extra|excluding|including|freight|commission|round(?:ed)?\s*off)\b|%", I)
ODD_FIGURE = re.compile(r"(?<![\w-])(?:\d+(?:\.\d+)?e\d+|\d+(?:\.\d+)?x\d+|\d+\.\d+\.\d+|\d+k\d+)\b|\$\s?\d|\d\s*(?:dollars?|paise|paisa|euros?|usd)\b|(?<![\w\d)])-\s?\d", I)
ANOTHER = re.compile(r"\b(?:twice|two\s+times|do\s+baar|sorry|i\s+mean|matlab|nahi\s+nahi|make\s+it|no\s+make|instead|actually)\b", I)
WAS_MONEY_IN = re.compile(r"\b(?:received|got|mila|mile|refund\w*|asked|collected)\b", I)
NOT_A_COST = re.compile(r"\b(?:is|was|increased|decreased|price|rate|costs?|hike|arrived|has\s+come|came|aaya|aayi|badh\w*|maaf|waived|usually|per\s+(?:day|week|month)|daily|roz|har\s+(?:din|mahine))\b", I)
TILL = re.compile(r"\b(?:missing|short|shortage|excess|extra|found|kam\s+(?:pad|nikl|hai)\w*|zyada\s+(?:nikl|hai)\w*|gayab|difference|farak|mismatch)\b", I)
WHOLE_PERIOD = re.compile(rf"\b(?:week|month|year|haft[ea]|mahin[ea]|saal)(?:ly|'s)?\b|\b(?:{_MON})\s+(?:sales?|bikri)\b|\b(?:sales?|bikri)\s+(?:in|for|of)\s+(?:{_MON})\b|"
                          r"\b(?:total|above|below|over|under|more|less|than|zyada|kam|compared|average|best|days?|hours?|quarters?|between|from)\b", I)
UNITS_UNKNOWN = re.compile(r"\b(\d[\d,.]*)\s*(quintals?|quintel|qtl|tons?|tonnes?|maund|mann|man|trucks?|gaadi|gadi|tempos?|pallets?|palets?|thail[ai]|thaile|ser|pav|paav|pau|tola|loads?|barrels?|drums?|gallons?|pounds?|lbs?)\b", I)
SOLD = re.compile(r"\b(?:sold|sell|bech\w*|bik\w*)\b", I)
GAVE_US = re.compile(r"\b(?:sold|gave|sent|gives?|supplied|delivered)\s+(?:me|us)\b|\bto\s+(?:me|us)\b|\bmujhe\b|\bhume\b|\bhumko\b", I)
VERB2 = re.compile(r"\b(?:and|aur|then|phir|but|lekin|par|,|\.|;)\s*(?:he|she|they|i|we|usne|wo|maine|humne)?\s*(?:then\s+|also\s+)?(?:returned|returns|sold|bought|paid|received|gave|took|wapas|lautay\w*|damaged|expired|broken)\b(?!\s+(?:by|in|cash|upi|online|through|via|on\s+gpay))", I)
TIMES_OUT = re.compile(r"\b(?:expir\w*|expiry|best\s+before)\b", I)
RESTOCK_WORDS = re.compile(r"\b(?:order|call|message|complaint|sms|msg|photo|sample|bill|invoice|request|enquiry|reply|list|rate\s+list)\b", I)


def _cut_names(text: str, names: list[str], by: str = " ") -> str:
    for n in sorted(names, key=len, reverse=True):
        if len(n) > 1:
            text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", by, text, flags=I)
    return text


_TO_WHOM = re.compile(r"\b(?:to|for)\s+(?!(?:a\s+|the\s+)?(?:walk|customer|me|us|home|counter|₹|rs|\d)|sale)(?:(?:a|an|the|my|our|his|her)\s+)?([a-z]{3,})", I)
_PER = re.compile(rf"(?:\bper\s+|/\s*|\ba\s+|\bek\s+)({reading.UNIT})\b", I)


def doubt(book, args: dict[str, Any], original: str, english: str, parties, items, dated: bool, year_said: bool) -> str | None:
    """The question to ask instead of showing this slip, or None when everything said has a place on it."""
    from app.ledger import book as L
    action = args["action"]
    names = [x for p in parties for x in (p.name, p.name.split()[0])] + [x for i in items for x in (i.name, *i.aliases)]
    said, eng = _cut_names(original, names), _cut_names(english, names)
    both = f"{said} \n {eng}"
    if args.get("item") and not any(i.name == args["item"] for i in items):
        try:
            items = [L.find_item(book, args["item"]), *items]         # "matchboxes" is the shop's Matchbox
            args = {**args, "item": items[0].name}
        except L.LedgerError:
            pass
    goods = action in ("sell_goods", "receive_goods", "cash_sale", "sales_return", "purchase_return", "stock_loss", "own_use") and bool(args.get("item"))
    if ODD_FIGURE.search(original):
        return ASK_FIGURE
    if numbers.words_left(reading.expand_numbers(said)):
        return ASK_FIGURE
    if not dated and action != "opening_due" and VAGUE_DAY.search(both):
        return ASK_PERIOD if action == "cash_sale" and not goods else ASK_DAY
    if args.get("date") and dated and not year_said:
        from datetime import date as day
        d = day.fromisoformat(args["date"])
        if (today() - d).days > 300:
            return ASK_YEAR.format(d=f"{d.day} {d:%b %Y}")
    if args.get("date") and args["date"] > today().isoformat():
        return "That day hasn't come yet. Entries record what has already happened, so tell me once it's done." + END
    if ANOTHER.search(said):
        return ASK_ONE
    if action in ("payment_in", "payment_out", "expense") and re.search(r"(?<![\d.])\d+\.\d{3,}(?![\d.])", original):
        return ASK_FIGURE
    named = L.parties_in_text(book, original)
    if named and not args.get("party") and action in ("cash_sale", "expense", "own_use", "receive_goods", "stock_loss") and not (action == "cash_sale" and not goods):
        who = named[0].name
        return f"You named {who}, and I can't tell what they did. Please say it like **Sold 2 bags of sugar to {who} at ₹2,100 each** or **Received ₹5,000 from {who}**." + END
    if goods and (m := _PER.search(re.sub(r"\bhalf\s+a\b", " ", original))) and args.get("rate"):
        it = next((i for i in items if i.name == args["item"]), None)
        if it is not None and L._one_unit(m[1]) != L._one_unit(it.unit) and L._one_unit(m[1]) not in ("piece", "unit"):
            return f"{it.name} is counted in {it.unit}. What is the price for one {L._one_unit(it.unit)}?" + END
    if goods and not args.get("unit") and args.get("quantity"):
        it = next((i for i in items if i.name == args["item"]), None)
        if it is not None and L._one_unit(it.unit) in ("tray", "dozen", "box"):
            note = f" ({it.unit_note})" if it.unit_note else ""
            return f"{it.name}: counted in {it.unit}{note}. Did you mean {args['quantity']:g} {it.unit}, or loose ones? Please say the {it.unit}, for example **{args['quantity']:g} {it.unit} of {it.name}**." + END
    if action == "cash_sale" and goods and not args.get("party") and not re.search(r"\b(?:cash|upi|card|gpay|phonepe|paytm|nakad|online|scan)\b", both, I) and (m := _TO_WHOM.search(eng)):
        return f"Did {m[1]} pay on the spot, or is it on credit? If paid, add **cash** or **UPI**. If it's on credit, tell me the name, for example **Sold 2 bags of sugar to Ramesh at ₹2,100 each**." + END
    if action == "receive_goods" and not args.get("party") and re.search(r"\bfrom\s+[a-z]", english, I):
        return "Which supplier was this from? Please say the full name as it is in Records, or add them first, for example **Add supplier Patel Traders**." + END
    if action == "receive_goods" and re.search(r"\bsold\b", eng, I):
        return ASK_ONE
    if action in ("sell_goods", "cash_sale") and re.search(r"^\s*(?:my\s+)?(?:\w+\s+){0,3}?(?:has\s+)?sold\b", _cut_names(english, names, "Qzname"), I) \
            and not re.search(r"^\s*(?:(?:i|we|have|just|today|yesterday|please|also|then|and|record|aaj|maine|humne|only|now|on|\d+|\w*day)\s+)*sold\b", eng if not re.search(r"^\s*Qzname", _cut_names(english, names, "Qzname")) else "x", I):
        return ASK_WHAT
    if goods:
        from app.chat.lengths import not_metres
        it = next((i for i in items if i.name == args["item"]), None)
        if it is not None and (ask := not_metres(original, it)):
            return ask
    if goods and (m := UNITS_UNKNOWN.search(original)):
        it = next((i for i in items if i.name == args["item"]), items[0] if items else None)
        if it is not None and m[2].lower() not in it.name.lower():
            return f"{it.name} is counted in {it.unit}. How many {it.unit} is {m[1]} {m[2].lower()}?" + END
    kinds = {p.kind for p in parties}
    if action in ("sell_goods", "cash_sale") and goods:
        if GAVE_US.search(both) and parties:
            return f"Did the goods come from {parties[0].name}, or go to them? Please say **Received … from {parties[0].name}** or **Sold … to {parties[0].name}**." + END
        if kinds == {"supplier"}:
            who = next(p.name for p in parties)
            return (f"{who} is a supplier in your book. If goods came from them, say **Received … from {who}**. If you sent goods back, say **Returned … to {who}**. "
                    f"If you sold to them, say **Add customer {who} (customer)** first." + END)
    if action in ("sell_goods", "receive_goods") and len(kinds) > 1:
        return f"You named {' and '.join(p.name for p in parties)}. Please tell me one entry at a time, so each one is saved correctly." + END
    if action in ("payment_in", "payment_out") and len(parties) > 1:
        return f"You named {' and '.join(p.name for p in parties)}. Please tell me one entry at a time, so each one is saved correctly." + END
    if action == "payment_in" and re.search(r"\b(?:pay\w*|paid)\b", both, I) and re.search(r"\bko\b", said, I):
        return ASK_WAY
    if action in ("payment_in", "payment_out"):
        if re.search(r"\b(?:pending|due|unpaid)\b", said, I) and not re.search(r"\b(?:received|paid|got|gave|diy[ae]|mil[ae]|old|from\s+before)\b", said, I):
            return "That sounds like something still to come, so I haven't made an entry. Tell me once it's done."
        if re.search(rf"\b(?:received|got)\s+(?:an?\s+|the\s+)?(?:{RESTOCK_WORDS.pattern[2:-2]})\b", said, I):
            return ASK_WHAT
    if action == "sales_return" and not goods and re.search(r"\b(?:received|pending|due|asked|wants?|got|mila|mile)\b", said, I):
        return ASK_WAY
    if action == "payment_out" and re.search(r"\b(?:payment|paid)\b.*\bby\b(?!\s+(?:cash|upi|card|cheque|check|bank|neft|online|phone|gpay|paytm))", both, I):
        return ASK_WAY
    if action in ("payment_in", "payment_out") and re.search(r"\b(?:less|short|kam)\b", said, I):
        return ASK_WHAT
    if action in ("sell_goods", "cash_sale", "receive_goods") and goods:
        if PART.search(re.sub(r"\bhalf\s+(?:a\s+)?(?:dozen|kg|kilo|bag)\b", " ", said, flags=I)) and not re.search(r"\bon credit\b|\budhaa?r\b", re.sub(r"\bhalf\b.*", "", said), I):
            return ASK_PART
        if EXTRAS.search(said):
            return ASK_EXTRA
        if action == "sell_goods" and SETTLED.search(said) and not re.search(r"\bwill\b", said, I):
            return "Was it paid by cash or UPI? Please say it like **Sold 3 bags of sugar to Sharma for ₹6,000 cash**." + END
    if VERB2.search(said) and not (action in ("sales_return", "purchase_return") and re.search(r"\b(?:refund\w*|gave|paid)\b", said, I)):
        return ASK_ONE
    if action == "receive_goods" and re.search(rf"\b(?:received|got)\s+(?:an?\s+|the\s+)?(?:new\s+)?(?:{RESTOCK_WORDS.pattern[2:-2]})\b|\bka\s+order\b", both, I):
        return ASK_WHAT
    if action in ("sell_goods", "cash_sale") and re.search(r"\border\b", said, I):
        return ASK_WHAT
    if action == "expense":
        if WAS_MONEY_IN.search(said):
            return ASK_WAY
        if NOT_A_COST.search(said) and not re.search(r"\b(?:paid|gave|spent|diya|diye|bhara|bhar\s*di\w*|kiya)\b", said, I):
            return ASK_BILL
        cats = {c for w in re.split(r"\b(?:and|aur)\b|,|&|\+", original, flags=I) if (c := L.expense_category(w)) != L.OTHER_EXPENSE}
        if len(cats) > 1:
            return ASK_ONE
    if action == "cash_sale" and not goods:
        if TILL.search(said):
            return ASK_TILL
        if (m := re.search(r"(?<![\d₹.,])(20[12]\d)\b(?!\s*(?:/-|rs|rupees|rupaye|cash|upi|card|by\b))", said, I)) and not re.search(r"(?:₹|rs\.?|rupees|cash|upi|card)\s*$", said[:m.start()], I) and str(args.get("amount") or "").split(".")[0] == m[1]:
            return f"Is {m[1]} the year or the amount? For the year, ask **How much did I sell in {m[1]}?** For the amount, say **Sold ₹{m[1]} cash**." + END
        if WHOLE_PERIOD.search(re.sub(r"\btotal\s+(?:cash\s+|upi\s+|counter\s+)?(?:sales?|bikri)\b|\baaj\b|\btoday\w*", " ", said, flags=I)):
            return ASK_PERIOD
    if action == "own_use" and re.search(r"\bghar\s+se\b|\bfrom\s+home\b|\bbrought\b", said, I):
        if items or re.search(rf"\d\s*{reading.UNIT}\b", said, I):
            return "Did it come from home into the shop? I can't record goods you bring in from home yet." + END
        return "Did it come from home into the shop? If it is your own money, say **I put ₹5,000 of my own money into the shop**." + END
    if action == "stock_loss" and re.search(r"\b(?:about|soon|near|expire\s+on|expires|expiring)\b", said, I):
        return "If it hasn't gone bad yet, there's nothing to record. Tell me once it has, for example **3 tins of oil expired**." + END
    if action == "sales_return" and re.search(r"\b(?:one|some|ek|half)\s+(?:is\s+|was\s+)?(?:damaged|broken|kharab)\b", said, I):
        return ASK_ONE
    return None


# ---- words that did not end up on the slip, for the slip to say so ------------------------------------------
_KNOWN = set("""a an the of to from for at on in by with and or as is it this that me us my our your his her their he she they we i you per each every rate price total only just also
sold sell sale sales bought buy purchased purchase received receive got get gave give given paid pay payment sent took taken take returned return refund refunded delivered supplied arrived came
record add enter log note save please kindly entry new old dues due credit udhaar udhar udhari cash upi card bank cheque check neft rtgs imps gpay phonepe paytm online transfer money amount
rupees rupee rs inr today yesterday day before ago dated date bag bags customer supplier grahak party shop dukaan counter galla walk walkin goods maal saman stock item items bill invoice
ne ko se ka ke ki pe par me mein hai hain he ho hua hui hue gaya gayi gaye diya diye di de do dia liya liye li le lo kiya kiye kari kar karo aaya aaye aayi aa bheja bheje bheji mila mile becha beche bechi bech
bika bike biki kharida kharidi kharide mangaya mangwaya wapas vapas aaj kal parso parson wala wale wali bhav bhaav daam ji bhai bhaiya sahab saab seth sethji rupaye rupaya paise paisa nakad nakad rokad
ghar home family self own use personal damaged damage broken expired spoiled spoilt rotten leaked lost stolen kharab toot theek ok okay yes haan sir madam loose packet packets dozen darjan kilo kg gram
electricity light rent salary tea transport petrol diesel internet recharge phone mobile repair packing stationery water bijli kiraya bhada tankhwah safai chai auto tempo fuel helper staff wages
spent spend expense expenses kharcha kharch kharche bhara bhar lage laga laga gaye naya nayi purana purane pichla baaki baki lena lene dena dene owes owe back exchange replaced no not
ab abhi phir bhi to toh hi aur ek main maine humne mujhe unhone usne unko usko wo yeh ye apna apne liye saath sab kuch thoda thank thanks namaste hello hi""".split())


_RULE_WORDS: set[str] = set()                # every word the Hinglish rules already read


def unused(original: str, names: list[str], extra: str) -> list[str]:
    """Words the app neither knows nor used: shown on the slip, never silently dropped."""
    from app.chat import hinglish
    if not _RULE_WORDS:
        _RULE_WORDS.update(numbers.PLUS, numbers.HALF, "yday withdrew withdraw added business advance peshgi bayana daale daala daali dukaan dukan apne apna mujhe maine humne hume humko tarikh tareekh budh shukr lot all altogether together apiece pehle pahle din days weeks ago night tarso tarson narso narson parsoo parsu last mon tue tues wed thu thur thurs fri sat sun night morning evening afternoon subah shaam raat dopahar exactly around".split())
        _RULE_WORDS.update(re.findall(r"[a-z]{3,}", " ".join(p.lower() for t in (hinglish.RULES, hinglish.TIDY, hinglish.SAID, hinglish.ENGLISH, hinglish.ORDER) for p, _ in t)))
        _RULE_WORDS.difference_update("cheeni chini sugar atta aata chawal rice dal daal tel oil chai doodh milk maal sabun namak soap salt maida poha ghee besan biscuit biscuits eggs tea".split())
    left = _cut_names(original, names)
    for rx, right in hinglish._ITEMS:                       # cheeni is the sugar already on the slip
        left = rx.sub(right, left)
    used = set(re.findall(r"[a-z]+", extra.lower()))
    out = []
    for w in re.findall(r"[A-Za-z]{3,}", left):
        k = w.lower()
        if k in _KNOWN or k in _RULE_WORDS or k in used or k.rstrip("s") in _KNOWN or k in numbers.SIMPLE or k in numbers.MULT or k in reading.MONTHS or k in reading._DAYS \
                or re.fullmatch(reading.UNIT, k) or any(k[:4] == u[:4] for u in used if len(u) > 3) or w in out:
            continue
        out.append(w)
    if (m := re.search(r"\bcredit\s+(?:of\s+|for\s+)?\d+\s*days?\b|\b\d+\s*days?\s+credit\b|\bdue\s+in\s+\d+\s*days?\b", original, I)):
        out.append(m[0].strip())                            # the slip's own due date stays; say that theirs wasn't used
    return out[:6]


def odd_price(book, p) -> str | None:
    """A price three times what it was last time, or a third of it, is usually a slip of the finger or a rate read as a total."""
    from app.engine.summary import inr
    from app.ledger import book as L
    d = p.data
    if p.action not in ("sell_goods", "cash_sale", "receive_goods") or not d.get("sku") or not d.get("qty"):
        return None
    worth = Decimal(d["rate"]) if d.get("rate") else Decimal(d.get("total") or d.get("amount") or 0) / Decimal(str(d["qty"]))
    last = L.last_price(book, d["sku"], "", p.action == "receive_goods")
    if not worth or last is None or last[0] / 3 < worth < last[0] * 3:
        return None
    return f"⚠ {inr(worth.quantize(Decimal('0.01')))} each is far from your last price, {inr(last[0])}. Please check"


def other_name(book, english: str, words: list[str], parties, items, goods: bool) -> str | None:
    """"Meena Kumari" isn't Meena and "salt biscuits" isn't Salt: an unread word right beside a name makes it another name."""
    from difflib import SequenceMatcher
    from app.ledger import book as L
    for w in words:
        for p in parties:
            part = "|".join(re.escape(x) for x in sorted({p.name, *p.name.split()}, key=len, reverse=True))
            if (m := re.search(rf"(?<!\w)((?:{part})(?:\s+(?:{part}))*\s+{re.escape(w)})(?!\w)", english, I)) and SequenceMatcher(None, m[1].lower(), p.name.lower()).ratio() < 0.8:
                return (f"Is “{m[1]}” the same as {p.name} in your book? If yes, say just **{p.name}**. If they're new, say **Add {p.kind} {m[1]}** first." + END)
        if not goods:
            continue
        for a, b, group in L.item_mentions(book, english):
            if group[0] in items and (m := re.match(rf"\s+({re.escape(w)})\b", english[b:], I)):
                named = f"{english[a:b]} {m[1]}".lower()
                return f"I couldn't find an item called “{named}”. {L._item_list(book)} If {named} is new, say **Add item {named.title()}, {group[0].unit}, 0 in stock**. Nothing has been recorded."
        if items and re.search(rf"\b(?:and|with|aur|plus)\s+(?:\d+\s+)?(?:\w+\s+of\s+)?{re.escape(w)}\b", english, I):
            return f"I couldn't find “{w}” in your items. Please tell me one item at a time, and add a new one first, for example **Add item {w.title()}, packs, 20 in stock**." + END
    return None
