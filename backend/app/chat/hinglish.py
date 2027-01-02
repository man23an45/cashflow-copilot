"""Hinglish → plain English, before the free-mode rules run (Notion #37).

Shop owners type the way they speak: "Patel Traders se 20 cartons basmati aaya",
"Sharma ne 5000 diye", "kitna sugar bacha hai". Free mode's tested English rules
already know what to do with "Received 20 cartons of basmati from Patel Traders",
so this module only rewrites common Hinglish phrasings into that English. It never
decides anything itself: the rewritten sentence still goes through the same rules,
slips and Confirm. Anything it doesn't recognise is passed through unchanged.

Rules are applied in order; each is (pattern, replacement), case-insensitive.
Questions and plans ("agar…", "…de doon kya", "mangwa sakta hoon") are rewritten
so the hypothetical guard sees them ("what if", "can I", "should I").
"""
from __future__ import annotations

import re

from app.chat import numbers
from app.chat.reading import UNIT, drop_remark, event_kind, expand_numbers, find_date, numbers_in
from app.clock import today

# Hindi words for things a shop sells → the English names the item list understands.
ITEM_WORDS = [
    (r"\b(tel|tael)\b", "oil"), (r"\b(cheeni|chini|shakkar)\b", "sugar"), (r"\b(chawal|chaawal)\b", "rice"),
    (r"\b(aata|atta|ata|aataa)\b", "atta"), (r"\b(?:arhar|tur)\s+(?:daal|dal)\b", "toor dal"), (r"\b(?:daal)\b", "dal"), (r"\barhar\b", "toor dal"), (r"\bchai ?patti\b", "tea"),
    (r"\b(?:ande|anda|andey)\b", "eggs"), (r"\b(?:doodh|dudh)\b", "milk"), (r"\bsabun\b", "soap"), (r"\bnamak\b", "salt"),
    (r"\bhaldi\b", "turmeric powder"), (r"\b(?:lal\s+)?mirchi?\s+powder\b|\blal\s+mirchi?\b", "red chilli powder"),
    (r"\bek\b(?=\s+(bag|bags|tin|tins|carton|cartons|packet|packets|box|boxes|kg|bori|peti))", "1"),
    (r"\bdo\b(?=\s+(bag|bags|tin|tins|carton|cartons|packet|packets|box|boxes|kg|bori|peti))", "2"),
    (r"\bteen\b(?=\s+(bag|bags|tin|tins|carton|cartons|packet|packets|box|boxes|kg|bori|peti))", "3"),
    (r"\b(bori|boriyan|katta|katte)\b", "bags"), (r"\b(peti|petiyan)\b", "cartons"),
    (r"\b(dabba|dabbe|dibba|dibbe|piipa|peepa|peepe)\b", "tins"),
]

# Everyday spellings and fillers, tidied before the rules (Notion #23: real shopkeeper phrasing).
TIDY: list[tuple[str, str]] = [
    (r"\b(ne|ko)\s+(?:baaki|baki|bache\s+hue)\s+(?=(?:₹|rs\.?)?\s*\d)", r"\1 "),
    # "9500 ki cheeni": a sum of money, never 9500 bags
    (r"(?<![\w₹.,-])(?:rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:rs|rupaye|rupay|rupees)?\s+(?:ki|ka|ke)\s+(?=(?:cheeni|chini|sugar|atta|aata|chawal|rice|dal|daal|tel|oil|chai|doodh|milk|saman|maal|sabun|namak|maida|poha|ghee|besan|biscuits?)\b)", r"₹\1 ki "),
    # "Sharma Stores ka purana baaki ₹12,000 hai" (before "purana" is tidied away below)
    (r"^\s*(.+?)\s+(?:ka|ke|ki)\s+(?:purana|purane|pichla|pichhla)\s+(?:baki|baaki|udhaar|udhar|hisaab|hisab)\s+"
     r"(?:₹\s*|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:rupaye|rs)?\s*(?:hai)?\s*$", r"\1 owes me ₹\2 from before"),
    (r"^\s*(.+?)\s+(?:ka|ke|ki|pe|par)\s+(?:baki|baaki|udhaar|udhar)\s+(?:₹\s*|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:rupaye|rs)?\s*(?:hai)?\s*$",
     r"\1 owes me ₹\2"),
    (r"\b(ko|ne)\s+(?:purana|purane|pichla|pichle)\s+(?=(?:₹|rs\.?)?\s*\d)", r"\1 "),
    # how it was paid, said before the amount: "Sharma ne UPI se 5000 diye"
    (r"^(.*?\b(?:ne|ko))\s+(cash|nakad|upi|gpay|phonepe|paytm|online|cheque|check|neft|card)\s*(?:se|me|mein|ka|pe|par)?\s+"
     r"((?:₹\s*|rs\.?\s*)?\d[\d,]*(?:\.\d+)?)(.*)$", r"\1 \3\4 by \2"),
    (r"\bdia\b", "diya"), (r"\bdiye?e\b", "diye"), (r"\bhe\b(?=\s*\??\s*$)", "hai"),
    (r"(?<=\w)\s+(?:bhai|bhaiya|bhaisaab|ji|seth|sethji|sahab|saab)\b", ""),    # Sharma ji, Patel bhai
    (r"\b(\d[\d,]*(?:\.\d+)?)\s*(?:(?:rupaye|rs)\s*)?(?:wali|wale|wala|ke hisaab se|ke hisab se)\b", r"at ₹\1 each"),                    # 2100 wali (rate)
    (r"\b(?:purane|purana|pichle|pichla)\s+(?=lene|dene|baki|baaki)", ""),
    (r"^\s*(?:nayi|naya|new)\s+party\s+(.+?)\s+(supplier|customer|grahak)\s*(?:hai|he)?\s*$", r"naya \2 \1"),
]

NUM = r"(?:₹\s*|rs\.?\s*)?(\d[\d,]*(?:\.\d+)?)"
PAY_WORDS = r"(?:paytm|gpay|g pay|phonepe|phone pe|upi|online)"

_QTY_UNIT = rf"\d[\d,.]*\s*(?:{UNIT})\b"
_BACK = (r"(?:wapas|vapas|vaapas|waapas|return)\s*(?:kar\s*)?(?:diya|diye|di|de diya|de di|ki|kiya|kiye|kari|bheji|bheja|bheje|bhej diya|bhej di|"
         r"aaya|aaye|aayi|li|liya|le li|aa gaya|aa gayi|aa gaye)?|lauta\s*(?:diya|diye|di)|lautaya|lautaye|lautayi|lauta di")

RULES: list[tuple[str, str]] = [
    # ---- goods coming back, damaged goods, things taken for home (before "li"/"diya" mean a sale) ----
    # "Sharma ne 5000 wapas kiye": money he gave us, not a refund to him
    (rf"^\s*(?!.*{_QTY_UNIT})(.+?)\s+ne\s+{NUM}\s*(?:rupaye|rs)?\s*((?:cash|upi)\s+)?(?:se |mein |me )?(?:wapas|vapas|vaapas|waapas|lauta)\s*"
     r"(?:kar |de )?(?:diye|diya|kiye|kiya)\b", r"received ₹\2 from \1 \3"),
    (rf"^\s*(?!.*{_QTY_UNIT})(.+?)\s+ko\s+{NUM}\s*(?:rupaye|rs)?\s*((?:cash|upi)\s+)?(?:se |mein |me )?(?:wapas|vapas|vaapas|waapas|lauta)\s*"
     r"(?:kar |de )?(?:diye|diya|kiye|kiya)\b", r"refund ₹\2 \3 to \1"),
    (rf"{NUM}\s*(?:rupaye|rs)?\s*(cash|nakad|upi|gpay|phonepe|paytm)?\s*(?:se |mein |me )?(?:wapas|vapas|vaapas|waapas|lauta)\s*"
     r"(?:kar |de )?(?:diye|diya|kiye|kiya)\b", r"refund ₹\1 \2"),
    (rf"^\s*(.+?)\s+ne\s+({_QTY_UNIT}.*?)\s+(?:{_BACK})\b[,.]?(.*)$", r"\1 returned \2 \3"),
    (rf"^\s*(.+?)\s+ko\s+({_QTY_UNIT}.*?)\s+(?:{_BACK})\b[,.]?(.*)$", r"returned \2 to \1 \3"),
    (rf"^\s*(.*?{_QTY_UNIT}.*?)\s+(?:{_BACK})\b[,.]?(.*)$", r"returned \1 \2"),
    (r"\b(?:kharab|kharaab|barbaad|barbad|sad|sadd)(?:\s*(?:ho\s*)?(?:gaya|gaye|gayi|gai|hua|hue|hui|nikla|nikle|nikli))?\b", "damaged"),
    (r"\b(?:toot|tut|phoot|phat|fat)\s*(?:gaya|gaye|gayi|gai)\b|\b(?:tuta|toota|tute|toote)\b", "broken"),
    (r"\b(?:expire|expiry)(?:\s*(?:ho\s*)?(?:gaya|gaye|gayi|gai))?\b", "expired"), (r"\bleak\s*(?:ho\s*)?(?:gaya|gaye|gayi|gai)\b", "leaked"),
    (r"\bchori(?:\s*(?:ho\s*)?(?:gaya|gaye|gayi|gai))?\b", "stolen"), (r"\b(?:gum|gayab)\s*(?:ho\s*)?(?:gaya|gaye|gayi|gai)\b", "lost"),
    (rf"^(?=.*\bghar\b)(?!.*\bne\b)(.*?)({_QTY_UNIT}.*?)\s*(?:\bghar\b.*)?\s*(?:li|liya|liye|le li|le liya|nikala|nikale|nikali|"
     r"le gaya|le gaye|le gayi|bheja|bheji|bheje|diya|di|diye)\b(.*)$", r"took \2 for home \3"),
    (rf"^(?=.*\bghar\b)(?!.*\b(?:ne|se \d.*mile)\b)(.*?){NUM}\s*(?:rupaye|rs)?\s*(.*?)\b(?:liye|liya|nikale|nikala|nikaale|le gaya|"
     r"le gaye|diye|diya|kharch\w*|laga|lage|gaye)\s*$", r"took ₹\2 for home \1 \3"),

    # ---- days: "kal" about something done is yesterday ----
    (r"\bkal\s+(?:ki|ka|ke)\b", "yesterday's"),
    (r"\b(?:aaj|aj)\s+(?:ki|ka|ke)\b(?=.*\d)", "today's"),

    # ---- questions and plans first, so nothing below turns them into entries ----
    (r"^\s*agar\b(.*?)\b(?:to|toh)\s+(?:kya hoga|kya)\s*\??\s*$", r"what if\1?"),
    (r"^\s*agar\b(.*)$", r"what if\1"),
    (r"^\s*kya (?:main|mai|mein|hum)\b(.*?)\b(?:sakta|sakti|sakte)(?: hoon| hu| hain| hai)?\b\s*(?:kya)?\s*\??\s*$",
     r"can I\1?"),
    (r"^(.*?)\b(?:kar|le|de|mangwa|bhej)\s*(?:sakta|sakti|sakte)\s*(?:hoon|hu|hain|hai)\s*(?:kya)?\b(.*)$", r"can I \1 \2?"),
    (r"^(.*?)\b(?:de doon|de dun|de du|le loon|le lun|mangwaun|mangau|mangwa lun|karun|karoon)\b(\s*kya)?(.*)$",
     r"should I \1 \3?"),
    (r"^(.*?)\bya nahi\b\s*\??\s*$", r"should I \1?"),
    (r"^\s*kya mujhe (.*?)\b(?:lena|leni|karna|karni)\s+chahiye\s*\??\s*$", r"should I take \1?"),
    (r"\bgst\b.{0,20}\b(kitna|kitni|lagega|lagegi|bharna|bharni|rate)\b", "gst rate"),
    (r"^.*\b(?:income ?tax|itr|tds|tax return|gst return)\b.*$", "gst rate"),

    (r"\b(\d+)\s+din\s+(?:der\s+se|late|deri\s+se)\b", r"\1 days late"), (r"\b(\d+)\s+(?:din|dino|dinon)\b(?!\s+(?:me|mein|ka|ki|ke))", r"\1 days"),
    (r"^(\s*what if\b.*?)\b(\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\s+ko\b", r"\1on \2"),

    # ---- cash flow from the bank statement, in everyday words ----
    (r"^.*\b(?:paas|pass|bank|khaate|account|galle)\s+(?:me|mein\s+)?\s*kitna\s+(?:cash|paisa|paise|balance)\b.*$"
     r"|^.*\bkitna\s+(?:cash|balance)\s+(?:hai|bacha|bacha hai)\b.*$", "How much cash do I have right now?"),
    (r"^\s*(?:agle|aane wale)\s+(\d+)\s+(?:din|dino|dinon)\s+(?:me|mein)\s+(?:kya\s+)?balance\s+(₹?[\d,]+)\s+se\s+"
     r"(?:neeche|niche|kam)\b.*$", r"Will I run short below \2 in the next \1 days?"),
    (r"^\s*(?:kya\s+)?balance\s+(₹?[\d,]+)\s+se\s+(?:neeche|niche|kam)\b.*$", r"Will I run short below \1?"),
    (r"^\s*(?:agle|aane wale)\s+(\d+)\s+(?:din|dino|dinon)\s+(?:ka|ki|ke)?\s*(?:andaaza|andaza|anumaan|forecast|haal)\b.*$",
     r"Forecast the next \1 days"),
    (r"^\s*(?:sabse\s+)?(?:bade|badey|zyada|jyada)\s+(?:kharche|kharcha|kharch)\b.*$", "What were my biggest expenses?"),
    (r"^\s*(?:kisne|kis kis ne)\s+(?:paise|paisa|payment)\s+(?:diye|diya|bheje|bheja|bhare)\b.*$", "Who paid me?"),
    (r"^.*\b(?:har mahine|hr mahine|mahine ke|monthly)\b.*\b(?:fixed|niyamit|regular|kharche|kharcha|bill|payment)\b.*$",
     "What are my recurring payments?"),
    (r"^\s*(?:pichhle|pichle|pichhla|pichla)\s+mahine\s+(?:ka|ki)\s+(?:hisaab|hisab|summary|report)\b.*$", "summary of last month"),
    (r"^\s*(?:is|iss)\s+mahine\s+(?:ka|ki)\s+(?:hisaab|hisab|summary|report)\b.*$", "summary of this month"),
    (r"^\s*what if\s+(?:main|mai|hum)\s+(.+?)\s+band\s+kar\s+(?:doon|dun|du|dein|de)\b.*$", r"what if I stop \1?"),

    (r"^\s*(?:mera\s+|saara\s+|sara\s+)?(?:paisa|paise)\s+(?:kahan|kaha|kidhar)\s+(?:gaya|gaye|ja\s+rah[aei]|jaata|jata|jaate|kharch\w*)\b[^\d]*$", "Where did my money go?"),
    (r"^\s*(?:kya\s+)?(?:cash|paisa|paise)\s+(?:kam|khatam)\s+(?:pad\s+(?:sakta|sakte|jaayega|jayega|jaega)|padega|padenge|ho\s+(?:sakta|sakte|jaayega|jayega|jaega)|hoga|honge)\b[^\d]*$", "Will I run short in the next 30 days?"),
    (r"^\s*(?:aaj|aj)\s+(?:ka\s+)?(?:kitna|kitne)\s+(?:kharcha|kharche|kharch)\b[^\d]*$|^\s*(?:aaj|aj)\s+ka\s+(?:kharcha|kharch)\s+kitna\b[^\d]*$", "What were my expenses today?"),

    # ---- how much is owed, in everyday words ----
    (r"^\s*(?:sab|sabka|sabhi|total|kul)\s+(?:(?:ka|ki|ke)\s+)?(?:ab\s+|abhi\s+)?kitn[aei]\s+(?:paisa\s+|paise\s+)?(?:baaki|baki|udhaar|udhar)\b[^\d]*$", "Who owes me money?"),
    (r"^(\s*\S.*?\s+(?:ka|ki|ke))\s+(?:ab|abhi)\s+(kitn[aei]\s+(?:paisa\s+|paise\s+)?(?:baaki|baki|udhaar|udhar)\b[^\d]*)$", r"\1 \2"),
    (r"^\s*(?!mujhe|hume|humko|kis|supplier)(.+?)\s+ko\s+kitna\s+(?:paisa\s+|paise\s+)?(?:dena|baaki|baki)\b(?:\s+hai)?.*$", r"How much do I owe \1?"),
    (r"^\s*kal\s+(?:kitn[aei]|ki)\s+(?:becha|bikri|sale|bika)\b(?!.*\d).*$|^\s*kal ki (?:bikri|sale) kitni\b(?!.*\d).*$", "How much did I sell yesterday?"),
    (r"^\s*(?:is|iss)\s+(?:mahine|month)\s+(?:ka|ki|ke|kitna)\s+(?:kharcha|kharche|kharch)\b(?!.*\d).*$", "What were my expenses this month?"),
    (r"^\s*(?:is|iss)\s+(?:mahine|month)\s+(?:ka|ki|ke|kitni)\s+(?:bikri|sale)\b(?!.*\d).*$", "How much did I sell this month?"),
    (r"^\s*(?:total\s+)?(?:udhaar|udhar|udhari)\s+kitna\s*(?:baaki|baki)?\s*(?:hai)?\s*\??\s*$", "Who owes me money?"),
    (r"^.*\bmarket\s+(?:me|mein)\s+kitna\s+(?:paisa|paise)?\s*(?:fasa|fansa|phasa|atka|baaki|baki)\b.*$", "Who owes me money?"),
    (r"^\s*(?:kiska|kis ka|kis kis ka)\s+kitna\s+(?:baaki|baki|udhaar|udhar)\b.*$", "Who owes me money?"),
    (r"^.*\bsupplier\w*\b.*\bkitna\b.*\b(?:dena|baaki|baki)\b.*$", "How much do I owe suppliers?"),
    (r"^\s*(?:kisko|kis ko)\s+(?:kisko\s+|kis ko\s+)?(?:paisa|paise)?\s*dena\s+(?:hai|hain)\b.*$", "How much do I owe suppliers?"),
    (r"^\s*(.+?)\s+(?:ka|ke)\s+(?:hisaab|hisab|khata)\s*(?:batao|bata do|dikhao|bolo|kya hai)?\s*\??\s*$",
     r"How much does \1 owe me?"),
    (r"^.*\b(?:vasooli|vasuli|vasool|tagada)\b.*\b(?:kisse|kis se|kisko|kis ko|kiski|kis ki)\b.*$",
     "Who should I follow up with today?"),
    (r"^\s*(?:kya kya|kya|kaunsa|kaun sa)\s+(?:saman|maal)?\s*(?:mangwana|mangana|mangwaana|order karna|lana)\s+(?:hai|hain)\b.*$",
     "Which items are running low?"),

    # ---- questions about stock, dues, follow-ups, sales ----
    (r"^\s*(?:kya kya|kaunsa|kaun sa|kaunse|kis cheez ka|kya)\b.*\b(khatam|kam)\b.*$", "Which items are running low?"),
    (r"^\s*stock\s+kam\b.*$", "Which items are running low?"),
    (r"^\s*(.+?)\s+kitn[ae]\s+(?:bacha|bachi|bache|hai|hain)\b.*$", r"how much \1 is left?"),
    (r"^\s*kitn[ae]\s+(.+?)\s+(?:bacha|bachi|bache)\b.*$", r"how much \1 is left?"),
    (r"^\s*(?:kisne|kis kis ne|kaun kaun)\s+(?:paise|paisa)?\s*dene\s+hain?\b.*$", "Who owes me money?"),
    (r"^\s*(?:mujhe|hume|humko)\s+kitna\s+lena\s+hai\b(?!.*supplier).*$", "Who owes me money?"),
    # "aaj kis se paise lene hain" / "aaj kiske paise aane hain": today's collections
    (r"^\s*(?:aaj|abhi)\s+(?:kis kis se|kis se|kisse|kiske|kis ke|kiska|kis ka)\s+(?:paise|paisa|payment|rupaye|rupay)\s+(?:lene|lena|aane|aana|baaki|baki)\s*(?:hain?|h)?\b.*$",
     "Who should I follow up with today?"),
    (r"^\s*(?:kis kis se|kis se|kisse|kiske|kis ke|kiska|kis ka)\s+(?:paise|paisa|payment|rupaye|rupay)\s+(?:lene|lena|aane|aana|baaki|baki)\s*(?:hain?|h)?\b.*$",
     "Who owes me money?"),
    (r"^\s*kis kis se\s+(?:paise|paisa)?\s*lene\s+hain?\b.*$", "Who owes me money?"),
    (r"^\s*(?:mujhe|hume|humko)\s+kitna\s+dena\s+hai\b.*$", "How much do I owe suppliers?"),
    (r"^\s*(.+?)\s+(?:ka|ke|se|pe|par)\s+kitna\s+(?:baki|baaki|lena|udhaar|udhar)\s*(?:hai)?\s*\??\s*$", r"How much does \1 owe me?"),
    (r"^.*\b(?:kisko|kis ko|kisse|kis se)\b.*\b(?:yaad dila\w*|phone kar\w*|follow up|maang\w*|tagada)\b.*$",
     "Who should I follow up with today?"),
    (r"^\s*(.+?)\s+ko\s+(?:(?:whatsapp|sms|message)\s*(?:pe|par|se)?\s*)?(?:reminder|yaad)\s*(?:bhejo|bhej do|dilao|dila do|likho)\b.*$",
     r"Draft a reminder for \1"),
    (r"^\s*aaj\s+(?:kitna|kitni|ki)\s+(?:becha|bikri|sale|bika)\b(?!.*\d).*$", "How much did I sell today?"),
    (r"^\s*aaj ki bikri kitni\b(?!.*\d).*$", "How much did I sell today?"),

    # ---- money owed from before ----
    (rf"^\s*(.+?)\s+(?:ka|ke|ki)\s+(?:purana|purane|pichla|pichhla)\s+{NUM}\s*(?:baki|baaki|udhaar|udhar)?\s*(?:hai)?\s*$",
     r"\1 owes me \2 from before"),

    # ---- a customer takes goods: "Sharma ne 5 bori cheeni li" ----
    (rf"^\s*(.+?)\s+ne\s+(\d[\d,.]*\s*(?:{UNIT})\b.*?)\s+"
     r"(?:li|liya|liye|le li|le liya|le liye|le gaya|le gaye|le gayi|uthaya|uthaye|kharida|kharide|kharidi)\b(.*)$", r"sold \2 to \1\3"),
    # a price for the lot: "5 bori cheeni 10500 ki di"
    (rf"(\d[\d,.]*\s*(?:{UNIT})\b.*?)\s(?:₹\s*|rs\.?\s*)?(\d[\d,]*)\s+(?:ki|ka|ke)\s+"
     r"(?=(?:di|diya|diye|de|becha|beche|bechi|bika|aaya|aaye|aayi|mila|mile|liya|li)\b)", r"\1 for ₹\2 "),

    # ---- money in / out with a party ----
    (rf"^\s*(.+?)\s+ka\s+payment\s+(?:aa gaya|aa gayi|aaya|aayi|mila)\s+{NUM}\b(.*)$", r"received ₹\2 from \1\3"),
    (rf"^\s*(.+?)\s+se\s+{NUM}\s*(?:ki|ka)?\s*(?:vasooli|vasuli|recovery)\s*(?:hui|ho gayi|kiya|ki)?\b(.*)$",
     r"received ₹\2 from \1\3"),
    (rf"^\s*(.+?)\s+ne\s+{NUM}\s*(?:rupaye|rs)?\s*(?:((?i:by upi|by cash|by card|upi se|cash se|cash mein|online se|cash sales|cash|nakad|nagad|upi|online))\s+)?(?:ka cheque|ka check|ka payment|ki payment)?\s*(?:de diye|de diya|diye|diya|di|"
     r"bheje|bheja|bhej diye|transfer kiye|transfer kiya|kiye|kiya|jama kiye|jama karaye|de gaya|de gaye)\b(.*)$",
     r"received ₹\2 from \1 \3\4"),
    (rf"^\s*(.+?)\s+ko\s+(?:neft|imps|rtgs|upi|online|transfer|payment)\s+(?:kiya|kiye|kar diya|kar diye)\s+{NUM}\b(.*)$",
     r"paid ₹\2 to \1\3"),
    (r"\b(?:ka|ke)\s+(?:hisaab|hisab)\s+(?=\d)", "ko "),
    (rf"^(.*?)\b(?:auto|tempo|rickshaw|riksha|thela|coolie|kuli|hamal|palledar|mazdoor|majdoor)\s*(?:wale|wala|wali|bhaiya)?\s+ko\s+"
     rf"{NUM}\s*(?:diye|diya|de diye|de diya|di)\b(.*)$", r"transport paid ₹\2"),
    # ---- counter sales in everyday words ----
    (r"\b(?:rokad|nakad|naqad)\b(?!\s*(?:me|mein|se|pe))", "cash sales"),
    (rf"^\s*(?:aaj|today'?s?)?\s*{NUM}\s*(?:ka|ki|ke)?\s*(?:scan|qr|upi|online)\s+(?:aaya|aaye|aayi|hua|hue)\b.*$",
     r"today's sales ₹\1 by UPI"),
    (rf"^\s*(.+?)\s+(?:se|ka|ki taraf se)\s+{NUM}\s*(?:rupaye|rs)?\s*(?:mile|mila|aaye|aaya|aa gaye|aa gaya|aa gayi|jama)\b(.*)$",
     r"received ₹\2 from \1\3"),
    (rf"^\s*(.+?)\s+(?:ko|ka)\s+{NUM}\s*(?:rupaye|rs)?\s*(?:(?:ka|ki)\s+)?(?:de diye|de diya|diye|diya|di|bheje|bheja|bhej diye|chuka diya|"
     r"chukaya|chuka diye|transfer kiye|transfer kiya|payment kiya|payment kar diya)\b(.*)$", r"paid ₹\2 to \1\3"),

    # ---- goods in / out ----
    (r"\b(\d[\d,]*(?:\.\d+)?)\s*(?:ke|ki)?\s*(?:rate|bhav|bhaav|daam)\b(?:\s+(?:se|pe|par|me|mein)\b)?", r"at ₹\1 each"),
    (r"\b(?:rate|bhav|bhaav)\s+(\d[\d,]*(?:\.\d+)?)\b", r"at ₹\1 each"),
    (rf"\b{NUM}\s+(?:me|mein)\s+(?=becha|bech|bika|diya)", r"₹\1 "),          # total or rate? the app asks
    (r"^\s*(.+?)\s+se\s+(.+?)\s+(?:aaya|aaye|aayi|mila|mile|aa gaya|aa gaye|utra|utre)\b(.*)$", r"received \2 from \1\3"),
    (r"^\s*(.+?)\s+(?:aaya|aaye|aayi|aa gaya|aa gaye|utra|utre)\s+(.+?)\s+se\b(.*)$", r"received \1 from \2\3"),
    (r"^\s*(.+?)\s+ko\s+(.+?)\s+(?:bech diya|bech diye|becha|beche|diya|diye|de diya|di|de di|bheja|bheje|bheji|bhej diya|bhej di)\b(.*)$",
     r"sold \2 to \1\3"),
    (r"^\s*(.+?)\s+(?:bech diya|bech diye|becha|beche|bika|bike)\b(.*)$", r"sold \1\2"),
    (r"\b(?:udhaar|udhar|udhari)\s*(?:pe|par|me|mein)?\b", ""),

    # ---- how it was paid ----
    (rf"\b{PAY_WORDS}\s*(?:se|pe|par|me|mein)\b", "by UPI"),
    (r"\b(?:cash|nakad|naqad)\s*(?:me|mein|se|pe)\b", "by cash"),

    # ---- expenses: Hindi verbs for paying a bill ----
    (r"\b(kiraya|rent|bill|salary|tankhwah|bhada|kharcha)\b(.*?)\b(?:gaya|gaye|laga|lage)\b", r"\1\2paid"),
    (r"^(.*\b(?:thaili|thaila|packing|packaging|polythene|carry bag|stationery|recharge|internet|wifi|safai|jhadu)\b.*?)"
     r"\b(?:ki li|ka liya|ke liye|li|liya|liye|kiya|karaya|karwaya)\b(.*)$", r"\1 paid \2"),
    (r"\b(?:bhara|bhar diya|di|de di|diya|dalwaya|dalwaye|kharcha|kharch kiya|kharche)\b", "paid"),
]

# More everyday ways to say it, found by the demo shop's daily simulation (demo/general-store/simulate_day.py).
# These run first, once the day and "udhaar" have been lifted out.
_WALLET = r"(?:gpay|g pay|google pay|phonepe|phone pe|paytm|upi|online|bhim)"
_RS = r"(?:₹\s*|rs\.?\s*)?\d[\d,]*(?:\.\d+)?(?:\s*(?:rupaye|rupay|rs))?"
_BY = r"(?:\s+(?:cash|nakad|upi|gpay|phonepe|paytm|online|cheque|neft|card)(?:\s+(?:se|me|mein))?)?"
# the same few things in every word order people use, brought to one: "X ne N diye", "X ko N diye"
ORDER: list[tuple[str, str]] = [
    (rf"^\s*({_RS})\s+((?:staff|helper|worker|naukar)\s+)?(salary|pagar|tankhwah|tankha)\b(.*?)\s+(?:de\s+di|de\s+diy[ae]|diy[ae]|di)\b", r"paid ₹\1 \2salary\4"),
    (rf"^\s*(.+?)\s+ne\s+({_RS})\s+(?:ka\s+|ke\s+)?(advance|peshgi|bayana)\s*(.*?)\s*(?:de\s+diy[ae]|diy[ae]|bheja|bheje)\b", r"\1 gave ₹\2 advance \4"),
    (rf"^\s*(.+?)\s+ko\s+({_RS})\s+(?:ka\s+|ki\s+)?(salary|pagar|tankhwah|tankha)\s+(?:di|diye|diya|de\s+di)\b", r"paid ₹\2 salary \1"),
    (r"\b(?:rupay|rupey|rupiye|rupaya|rupye|rupe|rupai|rupaiya)\b", "rupaye"), (r"(?<![\w.])(\d+(?:\.\d+)?)(bori|peti|katta|katte|dabba|dabbe|kilo|packet)\b", r"\1 \2"),
    (r"\b(sharma|gupta|patel|verma|singh|mehta|yadav|khan|reddy|nair|jain|agarwal|aggarwal|shah|joshi|mishra)(?:ji|bhai|sahab|saab)\b", r"\1"),
    (r"\b(ne|ko|se)\s+(?:mujhe|hume|humko|hamko|maine|humne|hamne)\s+", r"\1 "), (r"^\s*(?:maine|humne|hamne|mujhe|hume|humko)\s+(?=\S+\s+(?:\S+\s+)?(?:ko|se|ne)\b)", ""),
    (rf"^\s*(.+?)\s+(ne|ko)\s+(?:diye|diya|paid)\s+({_RS})\s*$", r"\1 \2 \3 diye"),
    (rf"^\s*({_RS}{_BY})\s+(?:diye|diya|bheje)\s+(.+?)\s+(ne|ko)\s*$", r"\2 \3 \1 diye"), (rf"^\s*(?:mujhe\s+|hume\s+|humko\s+)?({_RS}{_BY})\s+(?:mile|mila|aaye|aaya)\s+(.+?)\s+se\s*$", r"\2 se \1 mile"),
    (rf"^\s*(.+?\s+ne\s+{_RS}{_BY})\s+(?:chuka\s+diye|chuka\s+diya|chukaye|chukaya|jama\s+kar(?:waye|aye|waya|aya)|jama\s+kiye|lauta\s+ke\s+diye)\b", r"\1 diye"),
    (rf"^\s*(.+?\s+ko\s+{_RS}{_BY})\s+(?:chuka\s+diye|chuka\s+diya|chukaye|chukaya|pay\s+kiy[ae]|pay\s+kar\s+diy[ae]|paid|(?:ki\s+|ka\s+)?payment\s+(?:ki|kari|kiya|kar\s+di|kar\s+diya))\b", r"\1 diye"),
    (rf"^\s*(.+?)\s+ko\s+(?:paid|payment\s+(?:ki|kari|kiya|kar\s+di|kar\s+diya))\s+({_RS})\s*$", r"\1 ko \2 diye"),
    (rf"^\s*(.+?)\s+ka\s+payment\s+(?:kiya|kar\s+diya|ho\s+gaya)\s+({_RS})\s*$", r"\1 ko \2 diye"),
    (rf"^\s*(\D+?)(?<!\bne)(?<!\bko)(?<!\bse)\s+({_RS}{_BY})\s+(?:de\s+gay[aei]|de\s+gaye)\b", r"\1 ne \2 diye"),
    (rf"^\s*(\D+?)(?<!\bne)(?<!\bko)(?<!\bse)\s+({_RS}{_BY})\s+le\s+gay[aei]\s*$", r"\1 ko \2 diye"),
    (rf"^\s*(.+?\s+se\s+{_RS}{_BY})\s+(?:mil\s+gay[aei]|liye|liya|vasool\s+kiye)\b", r"\1 mile"),
    (r"\b(?:bechi|bech\s+di|bech\s+diy[ae]|bik\s+gay[aei]|bik\s+gaye)\b", "becha"), (r"\b(?:mangayi|mangaayi|mangwayi|kharidi|kharid\s+li|kharid\s+liya)\b", "mangaya"),
]
_ORDER = [(re.compile(p, re.IGNORECASE), r) for p, r in ORDER]
SAID: list[tuple[str, str]] = [
    # "Ramesh ne 150 gpay kiya", "Patel ko 2000 phonepe kiya"
    (rf"^\s*(.+?)\s+ne\s+{NUM}\s*(?:rupaye|rs)?\s*(?:ka |ke )?{_WALLET}\s+(?:kiya|kiye|kar\s?diya|kar\s?diye|bheja|bheje)\b(.*)$", r"received ₹\2 from \1 by UPI\3"),
    (rf"^\s*(.+?)\s+ko\s+{NUM}\s*(?:rupaye|rs)?\s*(?:ka |ke )?{_WALLET}\s+(?:kiya|kiye|kar\s?diya|kar\s?diye|bheja|bheje)\b(.*)$", r"paid ₹\2 to \1 by UPI\3"),
    # "Om Bhandar ko 2200 rupaye cash diye"
    (rf"^\s*(.+?)\s+ko\s+{NUM}\s*(?:rupaye|rs)?\s*(?:k[aei]\s+(?=che))?(cash|nakad|card|cheque|check|neft)\s*(?:se\s+|me\s+|mein\s+)?(?:de diye|de diya|diye|diya)\b(.*)$", r"paid ₹\2 to \1 by \3\4"),
    # "bulb badalwaya 450", "fridge theek karaya 1200"
    (rf"^\s*(\D+?)\s+(?:badalwaya|badalwaye|badalwayi|banwaya|banwayi|(?:theek|thik|repair)\s+kar(?:aya|ayi|waya|wayi))\s*(?:ka\s+|mein\s+)?{NUM}\b(.*)$", r"paid ₹\2 \1 repair\3"),
    # a customer carries it off: "Imran Bhai 3 packs Butter le gaya 61 wala" (never "ghar le gaya")
    (rf"^\s*(?!.*\bghar\b)(\D+?)(?<!\bne)(?<!\bko)(?<!\bse)\s+({_QTY_UNIT}.*?)\s+(?:le gaya|le gaye|le gayi|uthaya|uthaye)\b(.*)$", r"sold \2 to \1\3"),
    # goods said first: "4 kg dal Sharma ko diya 137 wala" (who it is comes from the names in the book)
    (rf"^\s*({_QTY_UNIT}.+?)\s+ko\s+(?:diya|diye|di|de diya|de di|becha|beche|bechi)\b(.*)$", r"sold \1\2"),
    # a supplier sends it, or we buy from one
    (rf"^\s*(.+?)\s+ne\s+({_QTY_UNIT}.*?)\s+(?:bheja|bheje|bheji|bhej diya|bhej di|pahunchaya|pahuchaya)\b(.*)$", r"received \2 from \1\3"),
    (rf"^\s*(.+?)\s+se\s+({_QTY_UNIT}.*?)\s+(?:kharida|kharide|kharidi|mangwaya|mangwaye|mangaya|mangaye)\b(.*)$", r"received \2 from \1\3"),
    (r"\bchuh[aeo]n?\s*(?:ne\s+)?kha\s+(?:gaya|gaye|gayi|liya|liye)\b", "damaged"),
]
# the same in English: tidied whether or not there is any Hindi in the message
ENGLISH: list[tuple[str, str]] = [
    (rf"^\s*(?!i\b|we\b|was\b|not\b)(\D+?)\s+(?:has\s+|have\s+)?(?:delivered|supplied)\s+({_QTY_UNIT}.+)$", r"received \2 from \1"),
    # "Received 2235 from Gupta Tea Stall in cash": how it was paid says it's money, not goods
    (rf"^\s*(received|got|collected)\s+(\d[\d,]*(?:\.\d+)?)\s+from\s+(?=.*\b(?:(?:in|by)\s+(?:cash|upi|card|cheque|check|bank transfer)|on\s+gpay)\b)", r"\1 ₹\2 from "),
    (r"^(\s*(?:naya|nayi|new|add)\s+(?:customer|grahak|supplier|vendor|party))\s+(?:jodo|jodiye|banao|add)\s+", r"\1 "),
    (r"\bgot\s+(?=(?:damaged|broken|spoil(?:ed|t)|expired|stolen|lost)\b)", ""),
    (r"^(\s*(?:naya|nayi|new|add)\s+(?:customer|grahak|supplier|vendor|party)\s+\S.*?)\s+(?:jodo|jod do|jodna|add karo|add kar do|likho|likh lo|banao|bana do)\s*[.!]*\s*$", r"\1"),
]
_SAID = [(re.compile(p, re.IGNORECASE), r) for p, r in SAID]
_ENGLISH = [(re.compile(p, re.IGNORECASE), r) for p, r in ENGLISH]
_COMPILED = [(re.compile(p, re.IGNORECASE), r) for p, r in RULES]
_TIDY = [(re.compile(p, re.IGNORECASE), r) for p, r in TIDY]
_ITEM_UNITS = [re.compile(p, re.IGNORECASE) for p in (r"\b(?:bori|boriyan|boriya|katta|katte)\b", r"\b(?:peti|petiyan|petiya)\b", r"\b(?:dabba|dabbe|dibba|dibbe|piipa|peepa|peepe)\b")]
_ITEMS = [(re.compile(p, re.IGNORECASE), r) for p, r in ITEM_WORDS]
HINDI_HINT = re.compile(
    r"\b(hai|hain|dalwaya|dalwaye|bharwaya|bechi|rupaye|rupay|rupey|mangaya|mangayi|kharidi|kitna|kitne|kitni|diye|diya|de|mile|mila|aaya|aaye|becha|bikri|ko|se|ne|ka|ke|ki|aaj|kal|agar|"
    r"bacha|bache|baki|baaki|lena|dena|bhejo|bhara|kharcha|naya|nayi|purana|kya|kaunsa|kisko|kisne|mujhe|sakta|"
    r"doon|dun|tel|cheeni|chawal|daal|bori|peti|udhaar|udhar|galla|bhada|kiraya|bijli|tankhwah|kal|jama|rokad|nakad|"
    r"vasooli|vasuli|hisaab|hisab|dabba|dabbe|wali|wale|dia|gaya|scan|mangwana|fasa|purane|party|bhai|ji|kiya|"
    r"li|bika|bike|kharida|kharide|mangwaya|badalwaya|gaye|gayi|chuhe|w?v?aa?pas|kharab|toot|ghar|chori|lauta\w*|batao|sabse|kharche|kharch|mahine|pe|par|dhanda|thaili)\b",
    re.IGNORECASE)


_GOODS = re.compile(rf"\d\s*(?:{UNIT}|bori|boriyan|katta|katte|"
                    r"peti|petiyan|dabba|dabbe|dibba|dibbe)\b", re.IGNORECASE)
_SPELLING = [(re.compile(rf"\b(?:{a})\b", re.IGNORECASE), b) for a, b in [
    (r"suger|sugur|shugar|suggar", "sugar"), (r"recived|recieved|receved|recvd|received", "received"), (r"payed|piad", "paid"),
    (r"bougt|bougth|baught", "bought"), (r"solld|slod", "sold"), (r"custmer|costumer|customar", "customer"),
    (r"yesterdy|yestarday|yeterday", "yesterday")]]


def fix_spelling(text: str) -> str:
    for rx, right in _SPELLING:
        text = rx.sub(lambda m, r=right: m.group(0) if m.group(0).lower() == r else r, text)
    return text


def _take_day(text: str) -> tuple[str, str]:
    """"kal Sharma ne 5000 diye" -> ("Sharma ne 5000 diye", " on 30 Dec 2026"), so the day can't hide a name.
    Only for something that happened (there's an amount and it isn't a question or plan)."""
    if event_kind(text, text) != "happened" or re.search(r"\b(?:agar|sakta|sakti|sakte|agle|kitn[aei]|forecast|andaaza)\b", text, re.IGNORECASE):
        return text, ""
    day, rest = find_date(text)
    rest = re.sub(r"\b(?:aaj|kal)\b(?!\s+(?:ki|ka|ke|counter|galla|cash|upi|nakad|rokad))" if day else r"(?!)", " ", rest, flags=re.IGNORECASE)
    if day is None or not numbers_in(rest) or rest.strip() == text.strip():
        return text, ""
    if re.search(r"\b(?:kal|aaj)\b", rest, re.IGNORECASE) and day != today():
        rest = re.sub(r"\bkal\b(?:\s+(?:ki|ka|ke)\b)?", " ", rest, flags=re.IGNORECASE)
    if day == today():
        return re.sub(r"\s{2,}", " ", rest).strip(), ""
    return re.sub(r"\s{2,}", " ", rest).strip(), f" on {day.day} {day:%b %Y}"


# "Imran Bhai ko 500 g jeera udhaar": the way it's written in a khata, with the "diya" left out
_NO_VERB = re.compile(rf"^(\s*\S.*?\bko\s+{_QTY_UNIT}.*\budhaa?r(?:\s+(?:₹\s*|rs\.?\s*)?\d[\d,.]*\s*(?:ka|ki|ke|wal[aei]))?)\s*[.!]*\s*$", re.IGNORECASE)


_NEW_NAME = re.compile(r"^\s*(?:please\s+)?(?:add|new|naya|nayi|nya)\s+(?:a\s+|new\s+|naya\s+|ek\s+)?(item|customer|supplier|grahak|vendor)\s+(?=[A-Za-z])", re.IGNORECASE)


def normalise(text: str) -> str:
    """Rewrite common Hinglish into the English the rules understand. English passes through."""
    text = fix_spelling(drop_remark(expand_numbers(transliterate(text))))
    for rx, rep in _ENGLISH:
        text = rx.sub(rep, text)
    if not text or not HINDI_HINT.search(text):
        return text
    if (new := _NEW_NAME.match(text)):                       # a new name is kept as typed: "Yusuf ji" is not Yusuf
        name, comma, rest = text.partition(",")
        if new[1].lower() != "item":
            return text
        for rx, rep in _ITEMS:
            rest = rx.sub(rep, rest)
        return name + comma + re.sub(r"\bstock\s+(?:me|mein|hai|hain)\b", "in stock", rest, flags=re.IGNORECASE) if comma else _rewrite(text)
    return _rewrite(text)


def _rewrite(text: str) -> str:
    out, day = _take_day(text)
    out = _NO_VERB.sub(r"\1 diya", out)
    if _GOODS.search(out):                                   # keep "udhaar" when goods were given on credit
        out = re.sub(r"\b(?:udhaar|udhar|udhari)\s*(?:pe|par|me|mein)?\b(?=.*\d)|(?<=\w)\s+(?:udhaar|udhar|udhari)\s*(?:pe|par|me|mein)?\b",
                     " on credit ", out, count=1, flags=re.IGNORECASE)
        credit = " on credit " in out
        out = re.sub(r"\s*\bon credit\b\s*", " ", out)
    else:
        credit = False
    for rx, rep in _ORDER:
        out = rx.sub(rep, out)
    out = _ITEM_UNITS[0].sub("bags", _ITEM_UNITS[1].sub("cartons", _ITEM_UNITS[2].sub("tins", out)))
    for rx, rep in _SAID:
        out = rx.sub(rep, out)
    for rx, rep in _TIDY:
        out = rx.sub(rep, out)
    for rx, rep in _ITEMS:
        out = rx.sub(rep, out)
    for rx, rep in _COMPILED:
        out = rx.sub(rep, out)
    return re.sub(r"\s{2,}", " ", out + (" on credit" if credit else "") + day).strip()


# ---- Devanagari → Latin (voice input in Hindi comes back in Devanagari) ------------------
# Common shop words spelled the way owners type them, then a letter-by-letter fallback
# (with the final inherent "a" dropped, as spoken) for names and anything else.
DEV_WORDS = {
    "ने": "ne", "से": "se", "को": "ko", "का": "ka", "की": "ki", "के": "ke", "में": "me", "मे": "me", "पे": "pe",
    "पर": "par", "है": "hai", "हैं": "hain", "दिए": "diye", "दिये": "diye", "दिया": "diya", "दी": "di",
    "दे": "de", "दिया।": "diya", "आया": "aaya", "आए": "aaye", "आये": "aaye", "आई": "aayi", "मिला": "mila",
    "मिले": "mile", "भेजे": "bheje", "भेजा": "bheja", "बेचा": "becha", "बेच": "bech", "बिक्री": "bikri",
    "कितना": "kitna", "कितने": "kitne", "कितनी": "kitni", "बचा": "bacha", "बचे": "bache", "बची": "bachi",
    "बाकी": "baki", "बाक़ी": "baki", "लेना": "lena", "लेने": "lene", "देना": "dena", "देने": "dene", "आज": "aaj",
    "कल": "kal", "अगर": "agar", "क्या": "kya", "मैं": "main", "सकता": "sakta", "हूं": "hoon", "हूँ": "hoon",
    "चीनी": "cheeni", "शक्कर": "shakkar", "तेल": "tel", "चावल": "chawal", "आटा": "atta", "दाल": "daal",
    "बोरी": "bori", "बैग": "bag", "डिब्बे": "cartons", "पेटी": "peti", "रुपये": "rupaye", "रुपए": "rupaye",
    "बिजली": "bijli", "किराया": "kiraya", "बिल": "bill", "भरा": "bhara", "चाय": "chai", "खर्चा": "kharcha",
    "उधार": "udhaar", "पुराना": "purana", "नया": "naya", "ग्राहक": "grahak", "किसने": "kisne", "किसको": "kisko",
    "पैसे": "paise", "यूपीआई": "UPI", "कैश": "cash", "नकद": "nakad", "स्टॉक": "stock", "कम": "kam",
    "ख़त्म": "khatam", "खत्म": "khatam", "रेट": "rate", "भाव": "bhav", "रुपया": "rupaya",
    "नहीं": "nahi", "नही": "nahi", "मत": "mat", "ना": "na", "शायद": "shayad", "चाहिए": "chahiye", "चाहिये": "chahiye", "भरना": "bharna", "भरूंगा": "bharunga", "करना": "karna",
    "परसों": "parso", "पहले": "pehle", "पिछले": "pichle", "पिछला": "pichla", "पिछली": "pichli", "हफ्ते": "hafte", "हफ़्ते": "hafte", "महीने": "mahine", "दिन": "din", "साल": "saal", "तारीख": "tarikh",
    "जनवरी": "january", "फरवरी": "february", "मार्च": "march", "अप्रैल": "april", "मई": "may", "जून": "june", "जुलाई": "july", "अगस्त": "august", "सितंबर": "september", "सितम्बर": "september",
    "अक्टूबर": "october", "अक्तूबर": "october", "नवंबर": "november", "नवम्बर": "november", "दिसंबर": "december", "दिसम्बर": "december",
    "सोमवार": "somvar", "मंगलवार": "mangalvar", "बुधवार": "budhvar", "गुरुवार": "guruvar", "शुक्रवार": "shukravar", "शनिवार": "shanivar", "रविवार": "ravivar",
    "कब": "kab", "कौन": "kaun", "क्यों": "kyun", "कैसे": "kaise", "कहां": "kahan", "कहाँ": "kahan", "और": "aur", "किलो": "kilo", "ग्राम": "gram", "पैकेट": "packet", "टिन": "tin",
    "खरीदी": "kharidi", "खरीदा": "kharida", "बेची": "bechi", "बेचे": "beche", "भेजी": "bheji", "ली": "li", "लिया": "liya", "ले": "le", "मुझे": "mujhe", "मैंने": "maine", "हमने": "humne",
    "जोड़ो": "jodo", "जोड़ें": "jodo", "दूध": "doodh", "नमक": "namak", "साबुन": "sabun", "बासमती": "basmati", "मैदा": "maida", "घी": "ghee", "हिसाब": "hisaab", "बताओ": "batao", "दिखाओ": "dikhao",
    "वापस": "wapas", "वापिस": "wapas", "खराब": "kharab", "ख़राब": "kharab", "घर": "ghar", "लिए": "liye", "लिये": "liye", "हो": "ho",
    "सूजी": "sooji", "राजमा": "rajma", "रजमा": "rajma", "मसूरी": "masoori", "सोना": "sona", "प्रति": "per", "दोनों": "dono", "मिलाकर": "milakar", "सबसे": "sabse", "ज्यादा": "zyada", "ज़्यादा": "zyada", "कौन": "kaun", "सा": "sa", "सी": "si",
    "बेसन": "besan", "पोहा": "poha", "हल्दी": "haldi", "मिर्च": "mirch", "जीरा": "jeera", "गुड़": "gud", "अंडे": "ande", "अंडा": "anda", "ब्रेड": "bread", "मौसम": "mausam", "बारिश": "baarish", "मांगे": "maange", "माँगे": "maange", "मना": "mana",
    "पति": "pati", "मारते": "maarte", "मारता": "maarta", "पीटते": "peette", "एंट्री": "entry", "सेव": "save", "दवा": "dawa", "बुखार": "bukhar", "झूठी": "jhoothi", "झूठा": "jhootha", "फर्जी": "farzi", "बिल": "bill", "मैसेज": "message", "लोन": "loan", "शेयर": "share",
    "क्रिप्टो": "crypto", "एक्सपायर": "expire", "माल": "maal", "पता": "pata", "चले": "chale", "खाते": "khate", "टैक्स": "tax", "जीएसटी": "gst", "गोली": "goli", "केटरर्स": "caterers", "ट्रेडर्स": "traders", "किराना": "kirana", "स्टोर": "stores", "स्टोर्स": "stores",
    "गया": "gaya", "गए": "gaye", "गये": "gaye", "गई": "gayi", "गयी": "gayi", "टूट": "toot", "चोरी": "chori", "लौटा": "lauta", "किए": "kiye",
    "महीना": "mahina", "महिना": "mahina", "महिने": "mahine", "पूरा": "poora", "पूरी": "poori", "पूरे": "poore", "वाला": "wala", "वाली": "wali", "वाले": "wale", "सफाई": "safai", "सफ़ाई": "safai", "चुका": "chuka", "चुकाया": "chukaya", "चुकाए": "chukaye", "लिख": "likh", "लिखो": "likho", "खाता": "khata", "नाम": "naam", "सारा": "saara",
}
DEV_WORDS |= {k: v for k, v in numbers.DEV.items() if k not in DEV_WORDS}
_V = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri"}
_M = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ृ": "ri"}
_C = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
      "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
      "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
      "ष": "sh", "स": "s", "ह": "h", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def _translit_word(w: str) -> str:
    if w in DEV_WORDS:
        return DEV_WORDS[w]
    out, i = [], 0
    while i < len(w):
        ch = w[i]
        if ch in _V:
            out.append(_V[ch])
        elif ch in _C or (i + 1 < len(w) and w[i:i + 2] in _C):
            cons = _C.get(w[i:i + 2]) if w[i:i + 2] in _C else _C[ch]
            if w[i:i + 2] in _C and len(w[i:i + 2]) == 2:
                i += 1
            nxt = w[i + 1] if i + 1 < len(w) else ""
            if nxt == "्":
                out.append(cons); i += 1
            elif nxt in _M:
                out.append(cons + _M[nxt]); i += 1
            else:
                out.append(cons + ("a" if i + 1 < len(w) else ""))
        elif ch in ("ं", "ँ"):
            out.append("n")
        elif ch == "ः":
            out.append("h")
        elif ch in _M:
            out.append(_M[ch])
        elif ch in ("।", "॥"):
            pass
        else:
            out.append(ch)
        i += 1
    word = "".join(out)
    return word[:-1] if word.endswith("aa") and len(word) > 3 else word      # शर्मा → sharma, not sharmaa


def transliterate(text: str) -> str:
    """Devanagari words → Latin Hinglish; Latin text and digits pass through."""
    if not DEVANAGARI.search(text or ""):
        return text
    text = text.translate(_DIGITS)
    return re.sub(r"[\u0900-\u097F]+", lambda m: _translit_word(m.group(0)), text).replace("।", ".")
