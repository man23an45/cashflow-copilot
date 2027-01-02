"""Other ways owners ask the same thing, turned into the question the rules already answer well.

"gupta kitna dega", "Flat 302 pending?" and "meena ka udhar" are all "How much does … owe me?". A phrase is only swapped when the
whole message is that phrase (names aside), so nothing said is dropped on the way; anything else goes on as it was typed."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.chat import periods

I = re.IGNORECASE
ASK_DROP = "Nothing is saved. To clear the slip, press **Cancel** on it."
NO_PRICE = "I don't know prices that haven't happened yet, and I don't keep a price list. You decide the price; say it with each sale."
NO_STAFF = "I don't keep who sold what, so I can't tell. I know your stock, sales, dues, payments and expenses."
NO_LAST = "I can't tell how long stock will last yet. I can show what's in stock now, for example **How much rice is left?**"
TILL_CASH = ("Cash kept or left in the till isn't a sale, so I haven't made an entry. I don't track the cash in the till. To record the day's counter total, say "
             "**Total cash sales ₹5,000**.")
BOUNCED = ("If a cheque bounced and its payment is already saved, cancel that payment: say **Cancel E0012** with its own number from Records → Entries, and the amount is due again. "
           "I haven't made an entry.")
WRITE_OFF = ("I can't write off what a customer owes yet, so I haven't made an entry and their balance stays as it is.")
_WRITE_OFF = re.compile(r"\bmaaf\s+(?:kar\s*)?(?:diy[ae]|di|kiy[ae]|ki)\b|\b(?:waived?|forgave|forgiven)\b|\b(?:write|wrote|written)[\s-]*off\b", I)
SALES_MOVED = "That's how much sales went up or down, not a sale, so I haven't made an entry. Ask **How much did I sell this week?** to see your own figures."
_SALES_MOVED = re.compile(r"\b(?:bikri|sales?|dhanda|galla)\b(?:\W+(?!hu[aie]\b|ki\b)\w+){0,5}?\W+(?:gir\s+ga?y[aei]|gir[ai]|ghat\s+ga?y[aei]|ghat[ai]|(?:kam|zyada|jyada)\s+ho\s+ga?y[aei]|badh\s+ga?y[aei]|badh[ai]|fell|dropped|(?:went|gone|are|is|were|was)\s+(?:down|up)|increased|decreased)\b", I)
_TILL = re.compile(r"\b(?:gall?[ae]|till|drawer|cash\s*box)\b", I)
_KEPT = re.compile(r"\b(?:opening|closing|float|chh?utt?[ae]|change|khulle|put|kept|left|dala|dale|daala|daale|rakh[aei]|bach[aei]|pad[ae]|started?\s+with|shuru)\b", I)
_SOLD = re.compile(r"\b(?:sold|sales?|bikri|becha|beche|bechi|bik[aei]|took|taken|withdrew|nikal\w*|nikaal\w*|liy[ae]|ghar|home|paid|kharch\w*|expenses?|ka\s+hua)\b", I)
_ALL = re.compile(r"\b(?:everything|in\s+full|full\s+(?:amount|payment|dues|balance|udha+r)|fully|(?:all|whole|entire)\s+(?:(?:his|her|their|the|my|of\s+it)\s*)?(?:dues|money|balance|amount|udha+r)?|sab|sara|saara|pura|poora|poore|pure)\b", I)
_SETTLED = re.compile(r"\b(?:paid|gave|cleared?|settled|chuka\w*|diya|diye|di|bhar\s+di?ya)\b", I)
_TAIL = r"(?:\s+(?:please|pls|bhai|ji|batao|bata\s+do|now|abhi|right\s+now|hai|h|sir))*\s*[?.!]*\s*"
_OWED = (r"(?:(?:ka|ki|ke|se|ko|'s|has|is|ne)?\s*(?:kitna\s+|kitne\s+|total\s+|abhi\s+|paise\s+|any\s+|how\s+much\s+|still\s+)*"
         r"(?:pending|udha+r|udhari|baaki|baki|due|dues|balance|khata|hisa+b|outstanding|owing|dega|degi|denge|dene\s+hain?|dena\s+hai|lena\s+hai|lene\s+hain?|owes?)(?:\s+(?:kitna|kitne|hai|abhi|amount|me|now))*)")
_LATE = r"(?:(?:is|are)\s+)?{P}\s+(?:late|overdue|behind)(?:\s+(?:on|with|in)\s+(?:payments?|paying|dues))?"
_STOCK = r"(?:stock|stok|stoke|kitn[aei]\s+(?:stock\s+)?(?:bach[ae]|bachi|pad[ae]|padi|left|hai|hain)|kitn[aei]|bach[ae]\s+hai|(?:is\s+)?(?:low|available|there|finished|over|khatam)|hai\s+kya|how\s+much)"


def _when(text: str) -> tuple[str, str] | None:
    """(the time words as typed, the rest) when a message names one period."""
    f = periods.find(text)
    if not f.span or f.problem:
        return None
    words = text.split()
    for size in range(1, len(words) + 1):                       # the shortest run of words that alone means this period
        for a in range(len(words) - size + 1):
            part = periods.find(" ".join(words[a:a + size]))
            if part.span == f.span and not part.problem:
                return " ".join(words[a:a + size]).strip("?.! "), " ".join(words[:a] + words[a + size:])
    return None


def _in(period: str) -> str:
    return period if re.match(r"(?:in|on|last|this|yesterday|today|since|from|between|kal|aaj|pichh?l)", period, I) else f"in {period}"


CHANGED = "You changed something halfway, so I haven't guessed. Please say the final entry once, for example **Sold 5 bags of sugar to Sharma at ₹2,100 each**. Nothing has been recorded yet."
NO_WHAT_IF = ("I can't work that out for goods yet, and nothing has been recorded. I can show what someone already owes, for example **How much does Sharma owe me?**, "
              "or try a money question like **what if I spend ₹20,000 on 10 Jan?**")
_VERB = re.compile(r"\b(?:sold|sell|sale|bought|buy|took|take|gave|give|given|paid|pay|received?|got|came|returned?|sent|delivered|supplied|added?|becha|bechi|beche|diya|diye|di|dia|liya|liye|li|aaya|aayi|aaye|mila|mile|bheja|bheje|wapas|kharid\w*|expired|damaged|lost|owes?|cancel|used?|left|kitn\w+|hua|hui|hue|ho|hai)\b", I)
_EACH_END = re.compile(r"(?<![\w.])(?:₹\s*)?(\d[\d,]*(?:\.\d+)?)\s+(?:ka\s+|ki\s+)?(?:har\s+)?ek(?:\s+(?:peti|bori|tin|dabba|kilo|kg|packet|pack|bag|carton|piece|bottle|dozen|ka|ki))?\s*[.!]*$", I)


def _sound(word: str) -> str:
    """A name by its consonants: "reddee" and "Reddy", "mehata" and "Mehta"."""
    w = re.sub(r"[^a-z]", "", word.lower()).replace("ph", "f").replace("w", "v").replace("z", "j")
    return w[:1] + re.sub(r"[aeiouyh]", "", re.sub(r"(.)\1+", r"\1", w[1:]))


def _extra(text: str, book, who, goods) -> bool:
    """Anything besides the person, the goods, figures and units. "retuned", "torn" or "cancel" must never become a sale."""
    from app.chat import numbers, reading
    from app.chat.hinglish import transliterate
    t = transliterate(text).lower()
    for name in sorted([w for p in who for w in (p.name, *p.name.split())] + [w for i in goods for w in (i.name, *i.aliases, *i.name.split())], key=len, reverse=True):
        t = re.sub(rf"(?<!\w){re.escape(name.lower())}(?!\w)", " ", t)
    t = reading.expand_numbers(t)
    t = re.sub(rf"\d[\d,.]*|\b(?:{reading.UNIT}|bori|peti|darjan|dozen|katta|dabba|kilo|each|per|at|to|ko|of|on|in|credit|udha+r|rs|rupees?|rupaye|total|kul|for|ji|bhai|madam|didi|uncle|aaj|today|ka|ki|ke|me|mein|a|the|and)\b", " ", t, flags=I)
    return bool(re.search(r"[a-z]{2,}", t))


def _near(name: str, word: str) -> bool:
    """Two consonants alone are too little to know a name by: "paar" is not "Priya", "maan" is not "Meena"."""
    return len(_sound(name)) > 2 or SequenceMatcher(None, name.lower(), word.lower()).ratio() >= 0.7


def latin(text: str, book) -> str:
    """The message as the rules read it: Hindi script in Roman letters, and lengths of cloth in metres."""
    from app.chat.lengths import measure
    return measure(_latin(text, book), book)


def _latin(text: str, book) -> str:
    """Hindi script as the rules read it. Names come back spelled by sound, so the book's own spelling is used when only one fits."""
    from app.chat.hinglish import DEV_WORDS, DEVANAGARI, transliterate
    if not DEVANAGARI.search(text):
        return text
    # "Hing (हींग) 10 g" is a name in the book: respelled, it is no longer found and its 10 is read as money
    own = [x.name for x in [*book.items, *book.parties] if DEVANAGARI.search(x.name)] if book else []
    if own and (m := re.search("|".join(re.escape(n) for n in sorted(own, key=len, reverse=True)), text, I)):
        return _latin(text[:m.start()], book) + m[0] + _latin(text[m.end():], book)
    names = {w for p in (book.parties if book else []) for w in re.findall(r"[A-Za-z]{3,}", p.name)}
    out = []
    for w in re.split(r"(\s+)", text):
        t = transliterate(w) if DEVANAGARI.search(w) else w
        fits = {n for n in names if _sound(n) == _sound(t) and _near(n, t)} if t != w and w.strip("।,.?") not in DEV_WORDS and len(_sound(t)) >= 2 and t.lower() not in {n.lower() for n in names} else set()
        out.append(fits.pop() if len({f.lower() for f in fits}) == 1 and len(t) > 3 else t)
    return transliterate("".join(out))


def tidy(text: str, book) -> str:
    """Short forms and missing verbs of a typed entry, filled in the one way they can be meant. Every figure stays as typed."""
    from app.chat import reading
    from app.chat.hinglish import transliterate
    from app.ledger import book as L
    if book is None or not re.search(r"\d|[\u0900-\u097F]|hundred|thousand|hazaa?r|sau\b|lakh", text, I):
        return text
    text = latin(text, book)
    for rx, rep in ((r"\bpd\b", "paid"), (r"\b(?:recd|rcvd|rcd|recvd)\b", "received"), (r"\bbtls?\b", "bottles"), (r"\bpkts?\b", "packets"), (r"\bagnst\b", "against"), (r"\bqty\b", "")):
        text = re.sub(rx, rep, text, flags=I)
    text = re.sub(r"(\d)(ml|kg|gm|g|l)\b", lambda m: f"{m[1]} {m[2]}" if re.search(rf"\d {m[2]}\b", " ".join(i.name for i in book.items), I) else m[0], text, flags=I)
    if (sizes := [i.name for i in book.items if re.match(r"milk\b.*\d", i.name, I)]) and re.search(r"\bdoodh\b", text, I):
        size = next((s for s in sizes if re.search(rf"(?<!\d){re.escape(s.split(' ', 1)[1])}\b", text, I)), None)
        if size:                                           # "doodh 500 ml": the size belongs to the name
            text = re.sub(r"\bdoodh\s*(?:ke?\s+(?:packets?\s+)?)?" + re.escape(size.split(" ", 1)[1]) + r"|" + re.escape(size.split(" ", 1)[1]) + r"\s*(?:wal[aei]\s+)?doodh\b", size, text, flags=I)
            if size.lower() not in text.lower():
                text = re.sub(r"\bdoodh\b", size, text, count=1, flags=I)
    # "7 metre becha 644 mein": for 644, all of it. "mein" after a figure never means a price for each.
    if L.items_in_text(book, text) and not reading._QUESTION.search(text) and not re.search(r"\?|\btotal\b|\beach\b|\bkul\b|@|\bwal[aei]\b", text, I):
        text = re.sub(r"(?<![\w.,-])(?:₹|rs\.?\s*)?(?!20[12]\d\s)(\d[\d,]*(?:\.\d+)?)\s*(?:rs|rupees|rupaye|rupay|/-)?\s+(?:mein|me|main|mai)\b(?!\s+(?:se|ek|do|teen|har)\b)", r"total ₹\1", text, count=1, flags=I)
    low = transliterate(text).lower()
    for i in book.items:                                  # "sona masoori rice" is the book's "Rice sona masoori"
        parts = re.findall(r"[a-z]+", i.name.lower())
        if len(parts) == 3 and i.name.lower() not in low:
            turned = " ".join([*parts[1:], parts[0]])
            hindi = {"rice": "chawal", "milk": "doodh", "sugar": "cheeni", "oil": "tel"}.get(parts[0])
            for form in (turned, *([" ".join([*parts[1:], hindi])] if hindi else [])):
                if re.search(rf"\b{re.escape(form)}\b", transliterate(text), I):
                    text = re.sub(rf"\b{re.escape(form)}\b", i.name, transliterate(text), flags=I)
    who = L.parties_in_text(book, text)
    if "?" in text or reading._QUESTION.search(text):
        return text
    if who and not reading._NEGATIVE.search(text):
        text = re.sub(r"\bcleared\s+(?=(?:₹|rs\.?)?\s*\d)", "paid ", text, flags=I)
    if (m := _EACH_END.search(text)) and re.search(r"\d|\b(?:do|teen|chaar|paanch|dedh|aadha)\b", text[:m.start()], I):
        text = f"{text[:m.start()].rstrip()} at ₹{m[1]} each"
    goods = L.items_in_text(book, text)
    if goods and who and not re.search(r"\beach\b|\bat\b|@|\btotal\b", text, I):
        text = re.sub(r"[,;]?\s*\b(?:total\s+)?bill\s+(?:of\s+|amount\s+|is\s+|was\s+)?(?:₹|rs\.?)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:rs|rupees)?\s*$", r" for ₹\1", text, flags=I)
    # what was done to the bill later isn't part of what happened: "..., they will cut 7500" still needs its own word, "he will pay later" doesn't
    text = re.sub(r"[,;.]?\s*(?:\b(?:he|she|they|bill|payment|paisa|paise)\b\s+)?(?:will\s+pay|to\s+pay|payment|pay|dega|denge|degi)\s+(?:later|next\s+(?:week|month)|baad\s+me(?:in)?|agle\s+(?:hafte|mahine))\s*[.!]*$|[,;.]?\s*(?:bill|payment)\s+to\s+(?:pay|be\s+paid)\s+(?:later|next\s+(?:week|month))\s*[.!]*$", "", text, flags=I) if goods and _VERB.search(text) and re.search(r"\d", text) else text
    text = re.sub(r"\bwent\s+to\b", "sold to", text, flags=I) if goods and who and who[0].kind == "customer" else text
    if goods and len(who) == 1 and who[0].kind == "customer" and not reading._PLAN.search(text) and not reading._NEGATIVE.search(text):
        # the udhaar book in everyday words: "Meena ke khate mein 2 kg maida likh do 45 wala", "put 2 kg of maida on Meena's account"
        text = re.sub(r"\s+(?:ke|ka)\s+(?:kha+t[ae]|hisa+b|naam)(?:\s+(?:mein|me|par|pe))?\s+(.*?\d.*?|.*?)\s*\b(?:likh(?:o|iye|\s+(?:do|lo|dijiye)|(?!\s+(?:den|len)))|chadha\s+(?:do|lo)|daal\s+(?:do|lo))\b",
                      r" ko \1 udhaar diya", text, count=1, flags=I)
        text = re.sub(r"^\s*(?:put|write|add)\s+(.+?)\s+(?:on|in|to|under)\s+(.+?)(?:['’]s)?\s+(?:account|khata|tab|name)\b", r"Sold \1 to \2 on credit", text, count=1, flags=I)
    if goods and len(who) == 1 and who[0].kind == "supplier":
        text = re.sub(r"^\s*(\d.+?)\s+(?:came|arrived)\s+from\b", r"Received \1 from", text, flags=I)
    if len(goods) == 1 and not re.search(r"\b(?:of|kg|dozen)\s*$", text[:L.item_mentions(book, text)[0][0]], I):
        # "sold six toothbrush": a count in words right before the goods
        at = L.item_mentions(book, text)[0][0]
        text = re.sub(r"\b(sold|received|bought|returned)\s+(one|two|three|four|five|six|seven|eight|nine|ten)\s+$",
                      lambda m: f"{m[1]} {reading.expand_numbers(m[2] + ' kg').split()[0]} ", text[:at], flags=I) + text[at:]
    text = re.sub(r"^(.+?\s+ko)\s+(udha+r\s+(?:diy[ae]|di))\s+(\d.*)$", r"\1 \3 \2", text, flags=I) if goods and len(who) == 1 else text      # "Meena ko udhaar diya 2 kg sooji 48 wala"
    if goods and len(who) == 1 and who[0].kind == "customer" and not _VERB.search(re.sub(r"\bdi\b", "", text)) and not reading._PLAN.search(text) and not reading._NEGATIVE.search(text):
        text = re.sub(r"^(\s*\d.*\sko\s+udha+r)\b", r"\1 diya", text, flags=I)       # goods first, no verb: "2 kg sooji Meena ko udhaar 48 wala"
    if goods and not who and not re.search(r"\b(?:daam|bhaa?v|rate|price|bikri|sales?)\b", text, I):
        text = re.sub(r"\s+gir\s+(?:ke|kar|kay)\s+(?=(?:toot|tut|phoot|phat|kharab)\b)", " ", text, flags=I)
        text = re.sub(r"\s+gir\s+ga?y[aei]\b", " kharab ho gaya", text, flags=I)
    if goods and not who:
        text = re.sub(r"\s+(?:mein\s+|me\s+)?(?:keed[ae]|ghun|phaphund)\s+(?:lag|pad)\s+ga?y[aei]\b", " kharab ho gaya", text, flags=I)
    text = re.sub(r"\bprati\b", "per", text, flags=I)
    # goods first, then what happened: "tea 3 cartons sold to Reddy"
    if goods and (m := re.match(rf"^\s*([A-Za-z][\w ()]*?)\s+(\d+(?:\.\d+)?\s*(?:{reading.UNIT}))\s+(sold|given|returned|received|bought)\b(.*)$", text, I)) and len(L.item_mentions(book, m[1])) == 1 and not L.parties_in_text(book, m[1]):
        text = f"{m[3]} {m[2]} {m[1]}{m[4]}"
    if who and len(who) == 1 and re.search(r"\b(?:gpay|phonepe|paytm|upi|neft|cheque|cash|online|bank)\b", text, I) and not goods and not re.search(rf"\d\s*(?:{reading.UNIT})\b|₹|\brs\b", text, I):
        text = re.sub(r"\b(received|mila|mile|aaya|aaye)\s+(\d[\d,]*)(?!\s*(?:lakh|hazaa?r|thousand|k\b))", r"\1 ₹\2", text, count=1, flags=I)
        text = re.sub(r"^(.+?)\s+ko\s+(\d[\d,]*)\s+bhej\w*\s*(?:diy[ae])?\b", r"\1 ko ₹\2 diye", text, flags=I)
    text = re.sub(r"\bcleared\s+(?:his|her|their|all|the|apna|old)?\s*(?:udha+r|dues|balance|account|khata|bill)?\s*(?:of\s+)?(?=(?:₹|rs\.?)?\s*\d)", "paid ", text, flags=I) if who and not reading._NEGATIVE.search(text) else text
    text = re.sub(r"^\s*(?:todays?|today'?s|aaj\s+ka)\s+(?:gall?[ae]|counter|cash)\s+(?:₹|rs\.?)?\s*(\d[\d,]*)\s*(?:(cash|upi|card))?\s*[.!]*$", lambda m: f"Sold ₹{m[1]} {m[2] or 'cash'}", text, flags=I)
    text = re.sub(r"^\s*(?:full\s+and\s+final|final|pura|poora)\s+(?=(?:₹|rs)?\s*\d)", "", text, flags=I)
    nums = reading.numbers_in(reading.expand_numbers(text))
    if goods and len(who) == 1 and who[0].kind == "customer" and len(nums) >= 2 and not _VERB.search(text) and not reading._PLAN.search(text) and not reading._NEGATIVE.search(text) and re.search(r"\beach\b|@|\bper\b", text, I) and not _extra(text, book, who, goods):
        spot = L.party_mentions(book, text)[0]
        end = spot[0] + len(who[0].name) if text[spot[0]:].lower().startswith(who[0].name.lower()) else spot[1]
        return f"Sold {text[:spot[0]]}{text[end:]} to {who[0].name}".replace("  ", " ")
    if _VERB.search(text) or reading._PLAN.search(text) or reading._NEGATIVE.search(text):
        return text
    if goods and len(who) == 1 and who[0].kind == "customer" and len(nums) >= 2 and re.search(r"\bto\b|\bko\b", text, I) and re.search(r"\btotal\b|\beach\b|\bat\b|@|\bkul\b", text, I) and not _extra(text, book, who, goods):
        return f"Sold {text}" if re.search(r"\bto\b", text, I) else f"{text} diya"
    if not goods and not who and len(nums) == 1 and nums[0] >= 5 and re.match(r"[A-Za-z]", text) and L.expense_category(text) not in (L.OTHER_EXPENSE, "Taxes, licences & fees") and not re.search(r"\b(?:stock|maal|goods|rate|price)\b", text, I):
        return f"Paid {text}"
    return text


def _all_paid(text: str, book) -> str | None:
    """"Arjun Auto ne poora hisaab clear kar diya": everything was paid, but no figure was said. The book's own figure is shown, and the owner says it."""
    from app.chat import reading
    from app.engine.summary import inr
    from app.ledger import book as L
    t = latin(text, book)
    spots = L.party_mentions(book, t)
    if len(spots) != 1 or len(spots[0][2]) != 1:
        return None
    a, b, (p,) = spots[0]
    at = t.lower().find(p.name.lower())
    rest = t[:at] + " " + t[at + len(p.name):] if at >= 0 else t[:a] + " " + t[b:]
    if not _ALL.search(rest) or not _SETTLED.search(rest) or re.search(r"\d|\?|\b(?:maal|saman|samaan|stock|goods|items?|bills?\s+of|if|agar|aadha|half|kaun|who|kab|when)\b", rest, I) \
            or reading._QUESTION.search(rest) or reading._NEGATIVE.search(rest) or reading._PLAN.search(rest) or L.items_in_text(book, rest):
        return None
    owed = L._owed(L.effective(book), p)
    if owed <= 0:
        return f"Your book shows nothing due {'from' if p.kind == 'customer' else 'to'} **{p.name}**. Nothing has been recorded yet."
    fig = inr(owed)
    return (f"Your book shows **{p.name}** owes you **{fig}**. If all of it was paid, say **{p.name} paid {fig}**. Nothing has been recorded yet." if p.kind == "customer"
            else f"Your book shows you owe **{p.name}** **{fig}**. If you paid all of it, say **Paid {fig} to {p.name}**. Nothing has been recorded yet.")


def refuse(text: str, history: list[dict], book=None) -> str | None:
    """Things this book can't know, and "leave it": one honest line instead of the long help."""
    t = text.strip()
    if re.fullmatch(r"(?:ok(?:ay)?\s*,?\s*|no\s*,?\s*|nahi\s*,?\s*|leave\s+it\s*,?\s*|rehne\s+do\s*,?\s*)*(?:leave\s+it|forget\s+it|drop\s+it|never\s?mind|skip\s+it|rehne\s+do|rahne\s+do|chh?odo|chh?od\s+do|jaane\s+do|mat\s+karo|(?:don'?t|dont|do\s+not)\s+save(?:\s+(?:it|this|that))?|save\s+mat\s+karo|not\s+now|abhi\s+nahi)" + _TAIL, t, I):
        return ASK_DROP
    if re.search(r"\b(?:rate|price|daam|bhaa?v)\b.*\b(?:market|mandi|bazaa?r)\b|\b(?:market|mandi|bazaa?r)\b.*\b(?:rate|price|daam|bhaa?v)\b", t, I) and not re.search(r"\d", t):
        return NO_PRICE
    if re.search(r"\b(?:rate|price|daam|bhaa?v|mrp|cost)\b", t, I) and re.search(r"\b(?:next|agle|future|will\s+be|hoga|badhega|kal\s+ka|should|increase\s+or)\b", t, I) and not re.search(r"\d", t) \
            or re.search(r"\bwhat\s+(?:price\s+)?should\s+i\s+(?:sell|charge|keep)\b|\bkitne\s+(?:me|mein)\s+(?:bechu\w*|bechna)\b", t, I):
        return NO_PRICE
    if re.search(r"\d.*\b(?:nahi\s+nahi|nahin\s+nahin|no\s+no|no\s+sorry|sorry\s+no|oh\s+no|arre\s+nahi|nahi\s+sorry|sorry)\b[\s,.]*(?:only\s+|it\s+was\s+|sirf\s+)?\d", t, I):
        return CHANGED
    if book is not None and re.match(r"\s*(?:should\s+i|what\s+if|if\b|agar|kya\s+mujhe|can\s+i\s+(?:give|sell))\b", t, I) and re.search(r"\d", t):
        from app.chat import reading
        from app.chat.hinglish import normalise
        from app.ledger import book as L
        if L.items_in_text(book, normalise(t)) or re.search(rf"\d\s*(?:{reading.UNIT}|bori|peti|katta)\b", t, I):
            return NO_WHAT_IF
    if book is not None:
        from app.chat.hinglish import transliterate
        plain = transliterate(t)
        if re.search(r"\d", plain) and _TILL.search(plain) and _KEPT.search(plain) and not _SOLD.search(plain) and "?" not in plain:
            return TILL_CASH
        if re.search(r"\b(?:cheque|check|chek)\b.*\bbounce[ds]?\b|\bbounce[ds]?\b.*\b(?:cheque|check|chek)\b", plain, I) and "?" not in plain:
            return BOUNCED
        if re.search(r"\d", plain) and _SALES_MOVED.search(plain) and "?" not in plain and not re.search(r"\b(?:sold|becha|beche|bechi|kitn\w+|kyun?|kyon|how|why|did)\b", plain, I):
            return SALES_MOVED
        if _WRITE_OFF.search(plain) and "?" not in plain and not re.search(r"\b(?:nahi|nahin|not|never|didn'?t|don'?t)\b", plain, I):
            from app.ledger import book as L
            if (who := L.parties_in_text(book, plain)) and all(p.kind == "customer" for p in who):
                return WRITE_OFF
        if (settled := _all_paid(t, book)):
            return settled
    if re.search(r"\b(?:sales\s?(?:man|men|person|boy)|best\s+staff|which\s+staff|kis\s+(?:ladke|staff))\b", t, I) and re.search(r"\b(?:best|who|which|most|kaun)\b", t, I):
        return NO_STAFF
    if re.search(r"\bhow\s+(?:many\s+days|long)\b.*\blast\b|\bkitne\s+din\b.*\bchale", t, I):
        return NO_LAST
    return None


def corrects_open_slip(history: list[dict], book) -> bool:
    """"No, make it 3" after a slip: the new slip takes the old one's place, so both can't be confirmed."""
    bot = next((h["content"] for h in reversed(history[:-1]) if h["role"] == "assistant"), "")
    said = latin(history[-1]["content"].strip(), book)
    from app.chat.building import _ENTRY, PAID_HOW
    from app.chat.carry import _PRONOUN
    if "Confirm" in bot and PAID_HOW.fullmatch(said):
        return True                                        # "she paid by UPI", no amount: how this sale was paid
    if _PRONOUN.search(said) and _ENTRY.search(said):
        return False                                       # "he paid 6300 by UPI" is a second event: the sale before it still waits for its own Confirm
    return "Confirm" in bot and whole(history, book) != said


def whole(history: list[dict], book, deep: int = 5) -> str:
    """The last message with everything it leans on filled in, in the usual wording. Earlier messages are read the same way,
    so "sales today?", "and yesterday?", "last week" stays about sales."""
    from app.chat.carry import complete
    history = [*history[:-1], {**history[-1], "content": latin(history[-1]["content"].strip(), book)}]
    last = history[-1]["content"]
    if deep and len(history) > 1:
        past = [dict(h) for h in history[:-1]]
        at = next((i for i in range(len(past) - 1, -1, -1) if past[i]["role"] == "user"), None)
        if at is not None:
            past[at]["content"] = whole(past[:at + 1], book, deep - 1)
        history = [*past, history[-1]]
    mine = [h["content"] for h in history[:-1] if h["role"] == "user"]
    bot = next((h["content"] for h in reversed(history[:-1]) if h["role"] == "assistant"), "")
    if mine:
        from app.chat.building import piece
        if (built := piece(last, mine[-1], bot, book)):
            return built
    said = complete(history, book)
    return same_as(said, history, book) if said == last else said


def reading_numbers(text: str) -> list:
    from app.chat import reading
    return reading.numbers_in(reading.expand_numbers(text))


def same_as(text: str, history: list[dict], book) -> str:
    """The usual wording of this message, or the message itself."""
    from app.chat.hinglish import fix_spelling, transliterate
    from app.ledger import book as L
    if book is None or len(text) > 120:
        return text
    t = re.sub(r"\s+", " ", transliterate(text)).strip()
    full = lambda rx: re.fullmatch(f"(?:{rx})" + _TAIL, t, I)  # noqa: E731
    asked = [h["content"] for h in history[:-1] if h["role"] == "user"][-3:]
    bot = next((h["content"] for h in reversed(history[:-1]) if h["role"] == "assistant"), "")

    # ---- a slip on screen: "actually to Reddy" -------------------------------------------------------------
    if "Confirm" in bot and asked and (m := full(r"(?:no\s*,?\s*|sorry\s*,?\s*|nahi\s*,?\s*)?(?:actually\s*,?\s*|i\s+mean[t]?\s*,?\s*|matlab\s+|it\s+was\s+|it'?s\s+)*(?:to|from|for)?\s*(.+?)(?:\s+(?:ko|ne|se))?(?:\s+(?:not\s+.+|instead|nahi\s+.+))?")):
        a, b = L.party_mentions(book, asked[-1]), L.party_mentions(book, m[1])
        if len(a) == 1 and len(b) == 1 and not re.search(r"\?|\d", t) and re.match(r"(?:no|sorry|nahi|actually|i\s+mean|matlab|it)\b", t, I) and not re.sub(r"\W", "", m[1][:b[0][0]] + m[1][b[0][1]:]).lower().replace(
                "".join(b[0][2][0].name.lower().split()[1:]), ""):
            return asked[-1][:a[0][0]] + b[0][2][0].name + re.sub(r"^\s*" + re.escape(" ".join(a[0][2][0].name.split()[1:])), "", asked[-1][a[0][1]:], flags=I)

    # ---- everyone's dues ---------------------------------------------------------------------------------------
    if full(r"(?:mujhe\s+)?(?:kis\s?a?se|kin\s?se|kisse\s+kisse|kaun\s+kaun\s+se)\s+(?:kitne\s+|kitna\s+)?(?:paise|paisa)\s+(?:lene|lena|aane)(?:\s+(?:hain?|baaki))?|(?:total|kul|sab\s+ka|poora|market\s+(?:me|mein|ka))?\s*(?:market\s+(?:me|mein)\s+)?(?:kitna\s+)?udha+r\s+(?:kitna\s+)?(?:hai|baaki|pending)?\s*(?:market\s+(?:me|mein))?|"
            r"(?:total\s+)?(?:udha+r|dues)\s+(?:is\s+)?(?:outside|out|in\s+(?:the\s+)?market|baahar|bahar)(?:\s+right\s+now)?|total\s+udha+r\s+(?:outside|out|bahar)(?:\s+right\s+now)?|(?:oldest|old|sab\s?se\s+puran[ai])\s+(?:pending|unpaid|due)?\s*(?:bills?|dues|invoices?)(?:\s+(?:from|of)\s+customers?)?|"
            r"how\s+many\s+(?:customers?|people)\s+(?:have\s+(?:dues|pending|money)(?:\s+(?:pending|due|left))?|owe(?:\s+me)?(?:\s+money)?|are\s+(?:pending|due))|(?:how\s+much\s+(?:is\s+)?)?(?:total\s+)?(?:dues|pending|outstanding)\s+(?:from\s+)?(?:all\s+)?(?:customers?|market)|who\s+(?:all\s+)?(?:has|have)\s+(?:not\s+paid|dues|pending)"):
        return "Who owes me money?"
    if full(r"(?:which|what|whose|who|kiska|kaun\s?s[aei])\s+(?:is\s+(?:the\s+)?|customer\s+|supplier\s+|bill\s+|invoice\s+|payment\s+|ka\s+)*(?:is\s+)?(?:most\s+|the\s+most\s+|sabse\s+(?:zyada\s+)?)?(?:late|overdue|delayed)(?:\s+(?:ho\s+gaya|bill|payment|one))?(?:\s+hai)?|(?:who|which\s+customers?)\s+(?:is|are)\s+(?:the\s+)?(?:most\s+)?late(?:st)?"):
        return "Which supplier bills are overdue?" if re.search(r"\bsuppliers?\b", t, I) else "Which customers are overdue?"
    if (m := full(r"(?:show\s+|list\s+)?(?:the\s+|my\s+)?top\s+(\d+)\s+(?:people|customers?|parties|names?)?\s*(?:who|jo)?\s*(?:owes?|owing|with|by)\s*(?:me\s*)?(?:the\s+)?(?:most|dues|udha+r|highest\s+dues|highest\s+udha+r)?")):
        return f"Top {m[1]} customers who owe me the most"
    if full(r"(?:who|which\s+customer|kaun)\s+(?:owes?|has)\s+(?:me\s+)?(?:the\s+)?(?:most|highest|biggest)(?:\s+(?:money|dues|udha+r))?|sab\s?a?se\s+(?:zy[ao]a?da|jy[ao]a?da|bada)\s+(?:udha+r|baaki|baki|paisa)\s+(?:kis\s*(?:par|pe|ka|ke\s+(?:paas|upar))|kiska)(?:\s+hai)?|kis\s*(?:par|pe|ka)\s+sab\s?a?se\s+(?:zy[ao]a?da|jy[ao]a?da)\s+(?:udha+r|baaki|baki)(?:\s+hai)?"):
        return "Who owes me the most?"
    if full(r"(?:total|how\s+much)?\s*(?:i|we)\s+(?:have|need)\s+to\s+(?:pay|give)(?:\s+(?:to\s+)?(?:my\s+|all\s+)?suppliers?)?|(?:whom|who(?:\s+all)?|which\s+suppliers?)\s+(?:do\s+|must\s+|should\s+)?(?:i|we)\s+(?:have\s+to\s+|need\s+to\s+|must\s+)?(?:pay|owe)|(?:mujhe\s+)?(?:kis\s?ko|kin\s?ko|kis\s+kis\s+ko)\s+(?:kitne\s+|kitna\s+)?(?:paise|paisa)?\s*(?:dene|dena|chukane)(?:\s+(?:hain?|baaki))?"):
        return "How much do I owe suppliers?"
    if full(r"how\s+much\s+(?:do|must|should)?\s*(?:i|we)\s+(?:still\s+)?(?:have\s+to|need\s+to|must|got\s+to)?\s*(?:pay|give)\s+(?:to\s+)?(?:my\s+|all\s+|the\s+)?suppliers?|what\s+(?:do|all\s+do)\s+(?:i|we)\s+(?:have|need)\s+to\s+pay(?:\s+(?:this|next)\s+(?:week|month)|\s+today|\s+now)?|(?:mujhe\s+)?(?:suppliers?|sab)\s+ko\s+(?:kitna|kitne)\s+(?:paise\s+|paisa\s+)?(?:dena|dene)(?:\s+(?:hain?|baaki))?"):
        return "How much do I owe suppliers?"

    # ---- lists ---------------------------------------------------------------------------------------------------
    if (m := full(r"(?:show\s+|list\s+|give\s+)?(?:me\s+)?(?:list\s+(?:of\s+)?|all\s+(?:the\s+)?|who\s+are\s+)?(?:all\s+)?(?:my\s+|mere\s+|the\s+)?(customers?|suppliers?)(?:\s+(?:list|ki\s+list|names?))?")) and re.search(r"\b(?:list|show|all|who\s+are|names?|give)\b", t, I):
        return f"List all my {'suppliers' if m[1].lower().startswith('s') else 'customers'}"
    if full(r"(?:which|what|kaun\s?s[aei])\s+(?:items?|goods|products?|maal|cheez\w*)\s+(?:is|are|have|has)?\s*(?:finished|over|out\s+of\s+stock|nil|zero|khatam|empty|gone)(?:\s+(?:ho\s+gay[aei]))?|(?:what(?:'s| is)?|kya\s+kya)\s+(?:finished|out\s+of\s+stock|khatam(?:\s+(?:hai|ho\s+gaya))?)"):
        return "Which items are running low?"
    if full(r"(?:kaun\s?saa?|kaun\s?s[ei]|which|what|kya\s+kya)\s+(?:maal|samaan|saman|stock|items?|goods|cheez\w*)?\s*(?:kam|low|short|less)(?:\s+(?:hai|hain|pad\s+raha|ho\s+(?:gaya|raha)))?"):
        return "Which items are running low?"
    if full(r"(?:has|have|did)\s+(?:any\s?(?:one|body)|any\s+customers?)\s+(?:paid|pay|given|give)(?:\s+(?:me|us|money))?(?:\s+.*)?") and (w := _when(t)):
        return f"Who paid me {_in(w[0])}?"
    if full(r"(?:aaj|today)\s+(?:kitna|kitne|how\s+much)?\s*(?:cash|paisa|paise|nakad)\s+(?:aaya|aaye|came|hua)(?:\s+(?:gall?[ae]|counter)\s*(?:me|mein)?)?|(?:gall?[ae]|counter)\s+(?:me|mein)\s+(?:aaj\s+)?kitna\s+(?:cash|paisa|paise)?\s*(?:aaya|hai)?"):
        return "How much did I sell today?"
    if full(r"(?:sab\s?a?se\s+)?(?:bada|bade|bara|badaa)\s+(?:grahak|customer|kharidd?aar)\s*(?:kaun)?(?:\s+hai)?|(?:which|what)\s+(?:party|customer|person|grahak)\s+(?:bought|buys|took|takes)\s+(?:the\s+)?most(?:\s+.*)?"):
        return "Which customer bought the most?"
    if full(r"(?:sab\s?a?se\s+)(?:bada|zyada)\s+kharcha?\s*(?:kaun\s?sa)?(?:\s+(?:tha|hai))?"):
        return "What was my biggest expense?"
    if (m := full(r"(?:how'?s|how\s+is)\s+(?:the\s+|my\s+)?(?:business|shop|dukaa?n)(?:\s+(?:doing|going))?|(?:dhandha|dukaa?n|business)\s+kais[ai]\s+(?:chal\s+raha|chal\s+rahi|hai)")):
        return "How much did I sell this month?"

    # ---- time first, then what: "december kharcha", "salary paid in dec", "total purchase in december" --------------------
    if (w := _when(t)) and not re.search(r"\d{3,}", t):
        rest = re.sub(r"\b(?:in|on|for|of|the|my|ka|ki|ke|mein|me|kitna|kitni|hua|hui|tha|thi|hai|total|how\s+much|was|is|paid|any)\b|[?.!]", " ", w[1], flags=I).strip()
        rest = re.sub(r"\s+", " ", rest)
        if re.fullmatch(r"(?:counter|galla|cash\s+counter)?\s*(?:sales?|bikri)|counter", rest, I) and re.search(r"counter|galla", rest, I):
            return f"How much did I sell {_in(w[0])}?"
        if re.fullmatch(r"(?:money\s+)?(?:given|paid|sent|payments?(?:\s+made)?)?\s*(?:to\s+)?suppliers?\s*(?:ko)?\s*(?:paid|diy[ae]|payments?)?", rest, I) and re.search(r"\b(?:given|paid|sent|payments?|diy[ae])\b", t, I):
            return f"How much did I pay suppliers {_in(w[0])}?"
        if re.fullmatch(r"(?:kharch\w*|expenses?|kharach)", rest, I):
            return f"How much were my expenses {_in(w[0])}?"
        if re.fullmatch(r"(?:salar(?:y|ies)|rent|kiraya|electricity|bijli|petrol|transport|internet|tea)", rest, I) and not re.search(r"\d", w[1]):
            return f"How much did I spend on {rest} {_in(w[0])}?"
        if re.fullmatch(r"(?:purchases?|kharid\w*)", rest, I):
            return f"Total purchases {_in(w[0])}"
        if re.fullmatch(r"returns?|wapas\w*|wapsi", rest, I):
            return f"Goods returned by customers {_in(w[0])}?"
        if re.fullmatch(r"(?:how much )?(?:money|cash|payments?)?\s*(?:did )?customers?\s*(?:pay|paid|give|gave)?(?:\s+me)?", re.sub(r"\bhow\s+much\b", "", rest, flags=I).strip(), I) and re.search(r"\b(?:pay|paid|payments?|give|gave|money)\b", t, I):
            return f"Who paid me {_in(w[0])}?"
        if re.fullmatch(r"(?:who\s+|which\s+)?(?:biggest|best|top|largest|highest|main)\s+(?:\d+\s+)?(?:customers?|buyers?|grahak)", rest, I):
            return "Which customer bought the most?"
        if asked and not rest and (not re.search(r"\b(?:total|kul|altogether|in\s+all)\b", t, I) or re.search(r"\b(?:sell|sold|sales?|bikri|becha|buy|bought|kharida)\b", asked[-1], I)) and re.fullmatch(r"[a-z0-9 ]+", w[0], I) and len(t.split()) <= 4:       # "pichle hafte" on its own, after a question
            from app.chat.carry import _only_time
            if (old := _when(re.sub(r"[?]", "", transliterate(asked[-1])))) and old[1]:
                return f"{old[1]} {_in(w[0])}?"
            return f"{asked[-1].rstrip(' ?')} {_in(w[0])}?" if not _only_time(asked[-1]) else text
    if asked and full(r"(?:what|which|who)\s+(?:was|is)\s+(?:the\s+)?(?:biggest|highest|largest|smallest|lowest)(?:\s+(?:one|of\s+(?:them|these)))?") and not re.search(r"\bbank|statement", asked[-1], I):
        return "Which customer bought the most?"                # the honest "I can't rank yet"
    if full(r"(?:who\s+is\s+(?:my\s+)?|which\s+is\s+(?:my\s+)?|my\s+)?(?:the\s+)?(?:biggest|best|top|largest|main)\s+(?:\d+\s+)?(?:customers?|buyers?|grahak)"):
        return "Which customer bought the most?"

    # ---- one person ------------------------------------------------------------------------------------------------------
    spots = L.party_mentions(book, t)
    if len(spots) == 1 and len(spots[0][2]) == 1:
        a, b, (p,) = spots[0]
        for n in range(len(p.name), 0, -1):
            if t[a:a + n].lower() == p.name[:n].lower() and (n == len(p.name) or n >= b - a) and not re.match(r"\w", t[a + n:]):
                b = max(b, a + n)
                break
        around = re.sub(r"\s+", " ", f"{t[:a]} {{P}} {t[b:]}").strip().replace("’", "'").replace("{P} 's", "{P}'s")
        end = r"(?:\s+(?:abhi|now|ji|bhai|hai|please))*\s*[?.!]*"
        owed = f"How much does {p.name} owe me?" if p.kind == "customer" else f"How much do I owe {p.name}?"
        if re.fullmatch(r"(?:show\s+|open\s+|see\s+)?(?:me\s+)?\{P\}(?:'s|\s+ka|\s+ki)?\s+(?:account|khata|ledger|hisaab)" + end, around, I) or re.fullmatch(r"how\s+much\s+(?:money\s+)?(?:does\s+|do\s+|should\s+|must\s+)?\{P\}\s+(?:has|have|needs?|is)?\s*(?:still\s+)?(?:to\s+)?(?:give|pay|return|owe)(?:\s+(?:me|back))?" + end, around, I):
            return owed
        if re.match(r"(?:if|agar)\b", around, I) and reading_numbers(around) and re.search(r"\b(?:left|bach\w*|baaki|baki|remain\w*|pending|balance|due|owes?)\b", around, I):
            return owed                                    # what they owe now is a fact; the "if" is left to the owner
        if re.fullmatch(r"(?:aur\s+|and\s+|what\s+about\s+)?\{P\}\s*(?:ji\s+|bhai\s+)?" + _OWED + end, around, I) or re.fullmatch(_LATE.replace("{P}", r"\{P\}") + end, around, I) \
                or re.fullmatch(r"(?:has\s+)?\{P\}\s+(?:cleared?|settled?)(?:\s+(?:his|her|their|all)?\s*(?:dues|balance|account|khata))?\s*\?", around, I):
            return owed
        if (asked and re.fullmatch(r"(?:and\s+|aur\s+|the\s+|i\s+mean\s+)?\{P\}\s*(?:wal[aei]|ji|one|ka|ki|ke)?\s*[?.!]*", around, I) and re.search(r"Which\s+one\s+do\s+you\s+mean|Aap\s+kiski\s+baat|kaun\s?s[ae]", bot, I)):
            vague = L.party_mentions(book, asked[-1])
            if len(vague) == 1:
                x, y, _ = vague[0]
                return f"{asked[-1][:x]}{p.name}{asked[-1][y:]}"
    if len(spots) == 1 and len(spots[0][2]) > 1 and re.match(r"(?:if|agar)\b", t, I) and reading_numbers(t) and re.search(r"\b(?:left|bach\w*|baaki|baki|remain\w*|pending|balance|due|owes?)\b", t, I):
        a, b, _ = spots[0]
        return f"How much does {t[a:b]} owe me?"            # two people share the name: ask which one
    # ---- nobody named, but the last turn was about one person ------------------------------------------------------------------
    if asked and not spots:
        who = next((g[0] for text_ in reversed(asked) for _, _, g in [*L.party_mentions(book, text_)][:1] if len(g) == 1), None)
        if who is not None:
            buys = who.kind == "customer"
            if full(r"(?:and\s+|aur\s+)?(?:how\s+much\s+(?:is\s+)?(?:left|pending|due|baaki)|when\s+is\s+it\s+due|(?:kitna|kitne)\s+(?:baaki|baki|bacha)|due\s+date|kab\s+(?:tak\s+)?(?:dena|due)(?:\s+hai)?)"):
                return f"How much does {who.name} owe me?" if buys else f"How much do I owe {who.name}?"
            if full(r"(?:unse|usse|us\s+se|from\s+(?:them|him|her))\s+(?:kya\s+(?:kya\s+)?(?:kharida|liya|mangaya|aaya)|what\s+(?:did\s+i\s+)?(?:buy|bought))|what\s+did\s+i\s+(?:buy|get)\s+from\s+(?:them|him|her)"):
                return f"What did I buy from {who.name}?" if not buys else f"What did {who.name} buy?"
            if full(r"(?:last|aakhri|pichh?l[ai])\s+payment(?:\s+(?:kab\s+(?:kiya|diya|aaya|hua|ki)|when|date))?|when\s+(?:was\s+(?:the\s+)?last\s+payment|did\s+(?:i|he|she|they)\s+(?:last\s+)?pay)|(?:usne|unhone)\s+kab\s+(?:diya|diye)(?:\s+(?:tha|the))?(?:\s+(?:paisa|paise))?"):
                return f"How much did {who.name} pay me?" if buys else f"How much did I pay {who.name}?"

    # ---- one item -----------------------------------------------------------------------------------------------------------------------
    if not spots and not re.search(r"\d{2,}|\b(?:sold|sell|becha|bik\w*|aaya|aayi|received|diy[ae]|liya|returned?|paid)\b", t, I):
        from app.chat.hinglish import normalise
        for form in dict.fromkeys((t, fix_spelling(t), normalise(t))):
            items = L.item_mentions(book, form)
            if len(items) != 1:
                continue
            a, b, _ = items[0]
            around = re.sub(r"\s+", " ", f"{form[:a]} {{X}} {form[b:]}").strip()
            if re.fullmatch(r"(?:(?:is|are)\s+)?(?:the\s+|my\s+)?\{X\}\s*(?:ka|ki|ke)?\s*" + _STOCK + _TAIL + r"|stock\s+(?:kitn[aei]\s+)?(?:hai\s+|of\s+|in\s+)?\{X\}(?:\s+(?:ka|ki|ke))?" + _TAIL, around, I):
                return f"How much {form[a:b]} is left?"
    # ---- "how much in total?" -----------------------------------------------------------------------------------------------------------------
    if asked and full(r"(?:and\s+|so\s+|aur\s+)?(?:how\s+much\s+)?(?:in\s+|is\s+the\s+|the\s+|what'?s\s+the\s+)?(?:total|kul|altogether|in\s+all)(?:\s+(?:kitna|kitne|amount|hua|hai))?") and not re.search(r"Confirm", bot):
        return asked[-1]
    return text
