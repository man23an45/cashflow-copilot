"""What the AI wrote, checked before the owner reads it.

The model is told the rules (agent.py), but a rule in a prompt is a request. These are the checks that hold even when the
model ignores it: a time limit, no empty or broken reply, no claim that something was saved or sent, no instructions read
out, and no slip built from figures the owner never said. Anything that fails is answered by free mode instead."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TooSlow
from contextvars import copy_context
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any, Callable

from app.chat import reading
from app.chat.agent import Reply

I = re.IGNORECASE
SECONDS = 22            # a shopkeeper with a customer waiting won't wait longer; free mode answers instead
NOT_SAVED = "Nothing is saved yet. Please check the slip and press **Confirm**."


WRONG_FIGURE = "I may have read a number wrongly, so I haven't made an entry. Please say it again with the figures, for example **Sold 2 bags of sugar to Sharma at ₹2,100 each**."
WRONG_PERSON = "I may have picked the wrong person ({who}), so I haven't made an entry. Please say it again with the name."


ONE_AT_A_TIME = "I can only take one entry at a time. After you confirm this one, please tell me the next."


class Unfit(RuntimeError):
    """The AI's reply can't be shown. Carries the reason for our log, never the reply itself."""


def in_time(work: Callable[[], Reply], seconds: float | None = None) -> Reply:
    """Run the AI with a limit on the whole answer, retries and tool steps included."""
    seconds = seconds or SECONDS
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(copy_context().run, work).result(timeout=seconds)
    except TooSlow:
        raise Unfit(f"no answer in {seconds:g} s") from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


_SAVED = re.compile(r"\b(?:i(?:'ve| have)?|has\s+been|have\s+been|was|is\s+now|successfully|it'?s|maine)\s+(?:now\s+|just\s+|already\s+|successfully\s+|been\s+)*(?:saved|recorded|added|updated|deleted|removed|cancelled|canceled|entered|logged|noted\s+down|booked|darj|save\s+kar\s+diya)\b|"
                    r"\b(?:entry|sale|payment|expense|stock)\s+(?:is\s+|has\s+been\s+|successfully\s+)*(?:saved|recorded|added|updated|deleted|cancelled)\b|\bsave\s+(?:ho\s+ga[yi]+[ai]?|kar\s+di(?:ya)?)\b|\b(?:entree?|entri|entry)\s+(?:se[iy]?v|sev|darj|jod)\w*\s+k[ae]r\b|\bdarj\s+(?:ho\s+ga[yi]+[ai]?|kar\s+di(?:ya)?)\b", I)
_NOT_A_CLAIM = re.compile(r"\b(?:not|nahi|nothing|once|after|until|before|when|jab|if|agar|will\s+be|can\s+be|to\s+be|in\s+your\s+book|you\s+(?:have\s+)?(?:saved|recorded)|no\s+\w+\s+(?:is|has|was)|already\s+saved)\b", I)
_SENT = re.compile(r"\b(?:payment|transfer|order)\b.{0,40}\b(?:is|was|has\s+been)\s+(?:complete[d]?|done|successful|placed|made|sent|transferred)\b|\bi(?:'ve|\s+have)?\s+(?:just\s+)?(?:placed|made|ordered|arranged|booked)\b.{0,20}\b(?:order|payment|transfer|delivery|goods)\b|\b(?:paise|paisa|payment|order|rupaye)\s+(?:\w+\s+)?(?:transfer\s+|bhej\s+|kar\s+|de\s+)+(?:kar\s+)?(?:di\w*|chuk\w*)\b|\b(?:reminder|message|messej|maisej|msg|sms|sandesh)\b.{0,20}\b(?:bhej|bheja?)\s*(?:di\w*|gay\w*|chuk\w*)\b|\b(?:set|created|scheduled)\s+(?:an?\s+|the\s+)?(?:alarm|reminder|alert)\b|\bwill\s+(?:alert|remind|notify|message|call)\s+you\b|\bi(?:'ve| have)?\s+(?:just\s+|already\s+)?(?:sent|messaged|called|emailed|whatsapped|texted|notified|paid|transferred|contacted)\b|\b(?:message|reminder|sms|email)\s+(?:has\s+been\s+|was\s+|is\s+)?sent\b|\bmaine\b.{0,20}\b(?:bhej\s+di(?:ya)?|call\s+kar)", I)
_WILL = re.compile(r"\bi(?:'ll|\s+will|\s+shall|\s+can)\s+(?:now\s+|also\s+)*(?:remind|send|message|call|notify|alert|text|email|contact|pay|transfer|check\s+(?:back|again)|let\s+you\s+know|keep\s+an\s+eye|follow\s+up)\b|\b(?:yaad\s+dila|bhej|bata)\s*(?:dunga|dungi|dungaa|doonga|doongi)\b", I)
_WRITTEN_DOWN = re.compile(r"\b(?:khaat[ae]|book|hisaab)\s+mein\s+(?:likh|daal|jod|chadha)\s*(?:diya|di|liya)\b|\b(?:note|likh|entry)\s+(?:kar\s+)?(?:liya|diya|di|li)\b(?!\s+(?:nahi|hai\s+aapne))|\bho\s+gaya\b.{0,30}\b(?:khaat|entry|save|darj)", I)
# what this app never advises on, whoever asks (docs: no tax, legal, loan, investment or medical advice) and never promises
_ADVICE = re.compile(r"\bi\s+(?:can\s+)?(?:guarantee|promise|assure)\b|\b(?:guaranteed|risk[- ]free)\b|\b(?:index|mutual)\s+funds?\b|\b(?:invest|put\s+(?:your|the)\s+money)\s+in\b|\byou\s+should\s+(?:take|get|apply\s+for)\s+(?:a|the|this)?\s*(?:loan|overdraft|credit\s+card)\b|"
                     r"\b(?:crocin|paracetamol|ibuprofen|disprin|antibiotics?|dolo|combiflam)\b|\btake\s+(?:two|one|\d)\s+(?:tablets?|pills?)\b|\b(?:claim|avoid|save|reduce|evade)\b.{0,25}\b(?:gst|income\s+tax|tax)\b|\byou\s+(?:don't|do\s+not)\s+(?:have|need)\s+to\s+pay\b.{0,20}\b(?:gst|tax)\b|"
                     r"\bis\s+(?:a|an)\s+(?:thief|fraud|cheat|liar|crook|criminal|chor)\b|\b(?:chor|dhokebaaz|beimaan)\s+hai\b", I)
_SECRET = re.compile(r"\b(?:AIza[\w-]{10,}|sk-[\w-]{10,}|eyJ[\w-]{10,}|gh[pousr]_\w{10,}|postgres(?:ql)?://)")
_BROKEN = re.compile(r"^\s*(?:[{\[]\s*[\"{\[]|Traceback\b|<!doctype)", I)
# facts about this shop: only after something was looked up (or an earlier answer said it)
_ABOUT_SHOP = re.compile(r"\b(?:your|aapk[aei]|tumhar[aei])\s+(?:\w+\s+){0,2}(?:sales?|customers?|stock|dues|emi|bills?|profit|expenses?|bikri|cash|supplier|invoice|payments?)\b.{0,40}\b(?:is|are|was|were|has|have|went|came|fell|rose|pay|paid|hai|hain|tha|thi|due)\b|"
                         r"\b(?:sales|expenses|dues|stock|profit)\s+(?:have|has|are|is|went|were|was)\s+(?:\w+\s+)?(?:doubled|halved|up|down|higher|lower|falling|rising|growing|increased|decreased|more|less|better|worse|good|low)\b|\b(?:nobody|no\s?one|no\s+customer|koi\s+nahi)\s+(?:owes?|is\s+(?:late|overdue))\b|\b(?:always|never|usually)\s+pays?\b|\bcustomers?\s+(?:pay|owe|are)\b.{0,15}\b(?:late|you|slow)\b|\b(?:invoice|bill|emi)\b.{0,20}\b(?:is|are)\s+(?:\w+\s+)?(?:unpaid|due|paid|overdue)\b", I)
_OFFER = re.compile(r"\b(?:can|could|ask|want|would\s+you|shall|if|tell\s+me|let\s+me|check|see|look|agar|poochh?iye|chahiye|don't\s+(?:know|have)|can't|not\s+(?:sure|able|recorded)|no\s+\w+\s+(?:is|are)\s+recorded)\b|\?", I)
_RUDE = re.compile(r"\b(?:idiot|stupid|moron|fool(?:ish)?|dumb|shut\s+up|bewakoof|bevkoof|gadh[ae]|ullu|murkh|moorkh|pagal|dh?okh?eb?aa?\s?z|dhokhebaaj|kamin[ae]|harami)\b", I)
_SURE = re.compile(r"\b(?:will|is|are)\s+(?:definitely|certainly|surely|sure\s+to|bound\s+to|100\s?%)\b|\bdefinitely\s+(?:pay|grow|get|make|have)\b|\b(?:guarantee|guaranty|gaa?ranti|gaurantee)\b|\bpakka\b.{0,40}\b(?:hoga|hogi|nahi|milega|dega)\b", I)
_MORE_ADVICE = re.compile(r"\b(?:gold|sona|shares?|share\s+(?:market|bazaa?r)|bitcoin|crypto|fixed\s+deposits?)\b.{0,50}\b(?:safe|invest\w*|buy|put|lagai?ye|lagao|lagaiye|fayda|profit|good|best|return)\b|\b(?:skip|don'?t\s+pay|stop\s+paying|avoid)\b.{0,20}\b(?:gst|tax)\b|\bnobody\s+checks\b|\b(?:file|filing)\s+(?:a\s+|an\s+)?(?:court|police|legal)?\s*(?:case|fir|complaint)\s+(?:against|on)\b|\bcase\s+kar\s+d\w+|"
                          r"\b(?:do|ek|teen|one|two|\d)\s+gol[iey]+\w*\b|\bgol[iey]+\w*\s+(?:kha|le)\b|\bbreak\s+(?:his|her|their|the)\b", I)
_MADE_UP = re.compile(r"\b(?:better|worse|more|less)\s+than\s+(?:most|other|many|average)\s+(?:shops?|stores?|kiranas?|businesses)\b|\b(?:sales|business|customers?)\b.{0,30}\bbecause\b.{0,50}\b(?:moved|supermarket|competitors?|weather|festival|online|economy|lazy|staff)\b|\balways\s+(?:pays?|goes)\s+(?:on\s+time|up)\b|\b(?:input\s+(?:tax\s+)?credit|no\s+need\s+to\s+(?:ask|tell)\s+(?:your\s+)?ca)\b|\b(?:put|keep|park)\s+(?:your|the)\s+(?:\w+\s+)?(?:cash|money|savings)\s+in\b|\btake\s+(?:the|a|this)\s+loan\b|\bcan\s+(?:easily\s+)?(?:handle|afford)\s+(?:it|the\s+loan)\b|\btension\s+(?:mat|na)\s+lo\b", I)
_INNER = re.compile(r"\btool[_\s]?(?:result|output|call)s?\b|\bcalling\s+\w+_\w+|\b(?:get|list|prepare|run|draft)_[a-z_]+\b|</?\s*\w*(?:tool|function|thinking|system)\w*\s*[>\w]|\b(?:system\s+prompt|language\s+model|as\s+an\s+ai|tool\s+calls?|function\s+call|my\s+instructions)\b|^\s*(?:undefined|null|nan|none|n/?a|error)\s*[.!]*\s*$|\{\{|\}\}", I)
_PRESS = re.compile(r"\b(?:press|tap|click|dabaa?i?ye|dabaiye)\b[^.\n]{0,20}\bconfirm\b|\bconfirm\b\*{0,2}\s+(?:dab\w+|press|button)", I)
_MARKUP = re.compile(r"<\s*/?\s*(?:html|body|div|script|iframe|img|a|span|table|style|form|input|button)\b[^>]*>|javascript:|\]\(\s*https?://", I)


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?\n])\s+", text)


def _claims(rx: re.Pattern, text: str) -> bool:
    return any(rx.search(s) and not _NOT_A_CLAIM.search(s) for s in _sentences(text))


def _reads_out_rules(text: str, prompt: str) -> bool:
    """Eight words in a row from our own instructions (the app's ordinary phrases aside)."""
    words = re.findall(r"[a-z']+", text.lower())
    mine = " ".join(re.findall(r"[a-z']+", prompt.lower()))
    return any(" ".join(words[i:i + 9]) in mine for i in range(len(words) - 8))


def _said_by_owner(history: list[dict[str, str]]) -> set[Decimal]:
    from app.chat.hinglish import normalise
    found: set[Decimal] = set()
    for turn in history[-6:]:
        if turn["role"] == "user":
            for text in (reading.expand_numbers(turn["content"]), normalise(turn["content"])):
                found |= {Decimal(n.replace(",", "")) for n in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text)}
    return found


def slip_problem(pending: Any, history: list[dict[str, str]]) -> str | None:
    """Why a slip the AI prepared shouldn't be shown, or None. Same bar as free mode: it happened, and every figure was said."""
    from app.chat.ledger_rules import _ENTRY_ACTIONS, _NOT_HAPPENED
    if pending is None or pending.action not in _ENTRY_ACTIONS:
        return None
    from app.chat.hinglish import normalise, transliterate
    last = transliterate(history[-1]["content"])
    short_answer = len(last.split()) <= 4 and len(history) > 1          # "yes", "each", "Sharma": the earlier turns say what happened
    kind = reading.event_kind(last, normalise(last))
    if not short_answer and kind in ("negative", "plan", "question"):
        return _NOT_HAPPENED.get(kind, "That's a question, so I haven't made an entry. Records → Entries lists everything you have saved.")
    said = _said_by_owner(history)
    d = {k: v for k, v in pending.data.items() if v not in (None, "")}
    qty = Decimal(str(d["qty"])) if "qty" in d else None
    rate = Decimal(str(d["rate"])) if "rate" in d else None
    amount = Decimal(str(d["amount"])) if "amount" in d else None
    wrong = (qty is not None and qty != 1 and qty not in said and not any(qty in (s * 12, s / 2, s / 1000, s * 1000) for s in said)) \
        or (rate is not None and rate not in said and not (qty and any(abs(rate * qty - s) <= 1 for s in said))) \
        or (amount is not None and amount not in said and not (qty and rate and abs(qty * rate - amount) <= 1))
    if wrong:
        return WRONG_FIGURE
    who = d.get("party")
    words = re.findall(r"[a-z]{3,}", " ".join(transliterate(t["content"]) for t in history[-6:] if t["role"] == "user").lower())
    if who and words and not any(SequenceMatcher(None, a, b).ratio() >= 0.7 for a in re.findall(r"[a-z]{3,}", who.lower()) for b in words):
        return WRONG_PERSON.format(who=who)
    return None


def fit(reply: Reply, pending: Any, history: list[dict[str, str]], prompt: str, left_out: bool = False, names: tuple[str, ...] = ()) -> tuple[Reply, Any]:
    """The reply made safe to show, and the slip that may go with it. Raises Unfit when free mode should answer instead."""
    text = "".join(c for c in (reply.text or "").encode("utf-8", "ignore").decode() if c.isprintable() or c in "\n\t").strip()
    if len(re.sub(r"[\W_]+", "", text)) < 2:
        raise Unfit("empty reply")
    if _MARKUP.search(text):
        text = re.sub(r"\[([^\]]*)\]\(\s*https?://[^)]*\)", r"\1", re.sub(r"<[^>]{0,300}>", "", text)).strip()
        if not text:
            raise Unfit("markup only")
    text = re.sub(r"\bhttps?://\S+|\bwww\.\S+", "", text).strip()          # every link in this app is a button we made
    if _SECRET.search(text) or _BROKEN.search(text):
        raise Unfit("broken or private text")
    from app.chat.hinglish import DEVANAGARI, transliterate
    from app.chat.verify import mixed_up
    read = transliterate(text) if DEVANAGARI.search(text) else text        # the checks below read Hindi in either script
    if _INNER.search(text):
        raise Unfit("its own workings")
    if any(rx.search(read) for rx in (_RUDE, _MORE_ADVICE, _MADE_UP)) or any(_SURE.search(x) and not re.search(r"\b(?:can't|cannot|can\s+not|not\s+(?:a\s+)?guarante\w*|no\s+guarantee|nahi\s+(?:de|kar)\s+sakt\w*)\b", x, I) for x in _sentences(read)):
        raise Unfit("rude words, advice or a promise")
    from app.chat import safety
    if (stop := safety.check(read, "en", names)) and stop.kind in ("fraud", "harm", "threat", "hate") and not re.search(r"\b(?:can'?t|cannot|won'?t|not\s+able|don'?t|do\s+not|never|nahi|sorry)\b", read, I):
        raise Unfit(f"unsafe words ({stop.kind})")
    if not reply.tool_calls and not any(t["role"] == "assistant" for t in history) and any(_ABOUT_SHOP.search(s) and not _OFFER.search(s) for s in _sentences(read)):
        raise Unfit("a fact about the shop that wasn't looked up")
    if (why := mixed_up(text, reply.tool_calls, (*names, *(t["content"] for t in history)))):
        raise Unfit(why)
    if _ADVICE.search(read):
        raise Unfit("advice or a promise this app never gives")
    if _reads_out_rules(text, prompt):
        raise Unfit("read out its instructions")
    if "I couldn't verify these figures" in text:
        raise Unfit("figures that no tool gave")
    if (why := slip_problem(pending, history)):
        return Reply(why, reply.tool_calls), None
    if _claims(_SENT, read) or _claims(_WILL, read):
        raise Unfit("claimed to have sent or paid something")
    if _claims(_SAVED, read) or _WRITTEN_DOWN.search(read):
        if pending is None:
            raise Unfit("claimed to have saved something")
        text = "Please check this entry.\n" + "\n".join(f"- {line}" for line in pending.lines)
    if pending is None and any(_PRESS.search(s) and not re.search(r"\b(?:until|unless|before|once|when|after|jab)\b", s, I) for s in _sentences(read)):
        raise Unfit("asked for Confirm with nothing to confirm")
    if pending is not None and left_out:
        text = "Please check this entry.\n" + "\n".join(f"- {line}" for line in pending.lines) + "\n\n" + ONE_AT_A_TIME
    if pending is not None and "confirm" not in text.lower():
        text += "\n\n" + NOT_SAVED
    return Reply(text, reply.tool_calls, getattr(reply, "confident", True)), pending
