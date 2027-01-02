"""Free mode: answer common questions without any AI model.

Questions are matched to tools with simple patterns, and answers are written
from templates using the tools' figures. It understands far less than a
language model, so unmatched questions get a short list of things to try.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.chat.agent import Provider, Reply
from app.clock import today as _today

_THANKS = re.compile(r"\s*(?:ok(?:ay)?[\s,]+)?(?:many\s+)?(?:thanks?(?:\s+(?:you|a\s+lot|so\s+much|bhai|ji|boss|sir|dear|yaar|friend))*|thank\s*u|thx|ty|shukriya|dhanya[vw]a+d|bye|good\s*night|alvida)[\s!.]*(?:ji|bhai)?[\s!.]*$", re.IGNORECASE)
_FINE = re.compile(r"\s*(?:ok(?:ay)?|k|hmm+|accha|achha|acha|theek(?:\s+hai)?|thik(?:\s+hai)?|great|nice|good|fine|sahi(?:\s+hai)?|badhiya|cool|got\s+it|samajh\s+gaya)[\s!.]*(?:ji|bhai)?[\s!.]*$", re.IGNORECASE)
_YES = re.compile(r"\s*(?:(?:yes|ha+n|ji|ok(?:ay)?)[\s,]+){0,2}(?:yes|yeah|yep|y|ha+n|ji(?:\s+ha+n)?|haan?\s+ji|sure|confirm(?:\s+(?:it|karo|kar\s+do))?|save(?:\s+(?:it|karo|kar\s+do|please))?|do\s+it|go\s+ahead|kar\s+do|correct|right)[\s!.]*$", re.IGNORECASE)


def _small_talk(said: str, history: list[dict[str, str]]) -> str | None:
    """"Thanks", "ok" and "yes" are not questions. A typed yes never saves: only Confirm on the slip does."""
    from app.chat.hinglish import transliterate
    said = re.sub(r"\bhaa+n?\b", "haan", transliterate(said))
    bot = next((t["content"] for t in reversed(history[:-1]) if t["role"] == "assistant"), "")
    slip = bool(re.search(r"\bConfirm\b.{0,40}$|Nothing is saved until you press Confirm|jab\s+tak\s+aap\s+Confirm", bot, re.IGNORECASE | re.DOTALL))
    if slip and (_YES.match(said) or _FINE.match(said)):
        return "To save it, please press **Confirm** on the slip. I never save from a typed message."
    if _THANKS.match(said):
        return "You're welcome! Your book is here whenever you need it."
    if _FINE.match(said) or _YES.match(said):
        return "All right. Tell me a sale, payment or expense, or ask about your stock and dues."
    return None


# a question about the shop's own people and goods is never answered with the bank statement's totals
_SHOP_WORDS = re.compile(r"\b(?:customers?|suppliers?|suppl(?:y|ied)|who\s+supplies|returns?|returned|items?|goods|purchases?|in\s+total|entries|last\s+(?:sale|entry))\b", re.IGNORECASE)
_BANK_WORDS = re.compile(r"\b(?:bank|statement|account|cash\s?flow|balance|transactions?|money\s+(?:in|out|came|went)|forecast|what\s+if|if|spen[dt]|pay\s+late|late|paid\s+me)\b", re.IGNORECASE)
# with a shop's book open, the bank statement answers only when money in the bank is what was asked about
_MONEY_QUESTION = re.compile(r"\b(?:bank|statement|accounts?|cash|cash\s?flow|balance|transactions?|money|paisa|paise|forecast|predict\w*|projection|what\s+if|agar|if|afford|spen[dt]|spending|expenses?|kharch\w*|summary|overall|income|inflows?|outflows?|receipts?|received|paid|pay|payments?|recurring|regular|"
                             r"subscriptions?|emi|loan|rent|salar\w*|wages?|gst|tax\w*|tds|refunds?|interest|charges|fees|utilit\w*|electric\w*|internet|broadband|phone|travel|fuel|petrol|uber|software|marketing|ads?|food|meals?|office|amazon|atm|fixed|monthly\s+(?:bill|cost|payment)|net|profit|biggest|largest|low|short|"
                             r"how\s+(?:did|was|were|is)\b(?=.*\b(?:i|we|go|going|january|february|march|april|may|june|july|august|september|october|november|december|month|quarter|year|week|business)\b)|came\s+in|kaisa\s+raha|delay\w*|late|skip|next\s+\d+\s+days)\b", re.IGNORECASE)
NOT_BANK = ("I didn't understand that one, so I haven't guessed. Try **Who owes me money?**, **How much did I sell last month?**, **What did I buy in December?** "
            "or **How much sugar is left?**")
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9

CATEGORY_WORDS = [
    (r"salar|wage|payroll|staff", "Salaries & wages"),
    (r"\brent\b|\blease\b", "Rent"),
    (r"\bgst\b|\btax|tds", "Taxes & GST"),
    (r"\bemi\b|loan", "Loan EMI & repayments"),
    (r"marketing|\bads?\b|advert", "Marketing & ads"),
    (r"software|subscription|saas|tools?\b", "Software & subscriptions"),
    (r"electric|utilit|internet|broadband|phone|mobile bill", "Utilities & telecom"),
    (r"travel|uber|ola\b|flight|fuel|petrol", "Travel & transport"),
    (r"food|swiggy|zomato|meal|lunch", "Food & meals"),
    (r"bank charge|charges|fees", "Bank charges"),
    (r"\batm\b|cash withdraw", "Cash withdrawal"),
    (r"\binterest\b", "Interest income"),
    (r"refund", "Refunds & reversals"),
    (r"office|supplies|amazon|flipkart", "Office & supplies"),
    (r"\b(?:spen[dt]|paid|pay|payments?|cost)\b.*(?:suppliers?\b|wholesale|distributors?\b)", "Stock & suppliers"),
]

# "can I afford to lend 50k", "is it okay if I buy a laptop for 1.2L", "if we receive 2L"...
MONEY_VERBS = (r"\b(spend|spent|buy|purchase|pay|lend|lent|led|loan|give|invest|afford|hire|donate|"
               r"advance|withdraw|receive|get paid|comes? in|win|earn)\b")

# Signs a question needs real understanding (reasons, advice, comparisons, several
# parts, or a follow-up that leans on earlier messages): in hybrid mode these go to the AI.
COMPLEX = re.compile(
    r"\b(why|explain|compare|comparison|versus|vs\.?|should|advice|advise|recommend|suggest|"
    r"reliab\w*|trend|pattern|unusual|anomal\w*|odd|wrong|mistake|reduce|cut down|save|improve|"
    r"optimi[sz]e|hire|hiring|salary hike|raise|increment|per month|a month|monthly|every week|"
    r"each month|loan|invest|tax|plan|strategy|risk|worried|concern|how come|what does|mean|"
    r"which (client|customer|vendor|supplier|month|week|category)|most|least|average|percent|%|"
    r"growth|grow|compared|than|both|all of|each|every)\b"
)
FOLLOW_UP = re.compile(r"^(and|also|what about|how about|same|then|ok|okay|so|but)\b|"
                       r"\b(that|those|them|it|this one|these)\b")
STRONG_INTENTS = [
    re.compile(r"what if|delay|postpone|late|\bskip\b"),
    re.compile(r"forecast|predict|projection|run (out|short)|next \d* ?(day|week|month)|in \d+ days|"
               r"coming (week|month)|future|\b(30|60|90) days?\b|low cash|dip below|fall below"),
    re.compile(r"recurring|subscriptions?\b|regular (payment|bill|cost)|fixed (cost|expense)"),
    re.compile(r"balance|how much (cash|money) (do|have|is)|cash (do i have|right now|today)|current cash"),
    re.compile(r"biggest|largest|\btop\b|highest|major"),
    re.compile(r"who paid|paid me|received|receipts|\bincome\b|inflows?|customers|clients"),
]


# Everyday shop questions that use "should" but need no judgement.
ROUTINE_SHOULD = re.compile(r"\b(who|what) should i (follow up|call|remind|chase|contact|reorder|order|buy|restock)\b")


def is_simple(question: str, has_history: bool = False) -> bool:
    """True if free mode can answer this well on its own (one clear intent, no nuance)."""
    t = question.lower().strip()
    t_check = ROUTINE_SHOULD.sub("", t)
    if len(t) > 140 or t.count("?") > 1 or COMPLEX.search(t_check):
        return False
    if has_history and len(t) < 60 and FOLLOW_UP.search(t):
        return False
    hits = [i for i, rx in enumerate(STRONG_INTENTS) if rx.search(t)]
    if hits and hits[0] == 0:            # "what if …": naming a subscription or a period is fine
        hits = [h for h in hits if h not in (1, 2)]
    if len(hits) > 1:
        return False
    # "If Bluewave stops paying, will I…": a scenario free mode can't model unless it's the
    # simple "what if…" / "can I afford to spend ₹X" shape it understands.
    if re.search(r"\bif\b", t) and not re.match(r"\s*what if", t) and not (
            re.search(MONEY_VERBS, t) and _amount(t)):
        return False
    return True


HELP = (
    "I'm in free mode (no AI), so I understand questions like these:\n"
    "- **How much cash do I have?**\n"
    "- **How did November go?** or **summary of last month**\n"
    "- **What were my biggest expenses?** / **Who paid me?**\n"
    "- **How much did I spend on salaries?** (or rent, GST, marketing…)\n"
    "- **What are my recurring payments?**\n"
    "- **Forecast the next 60 days** / **Will I run short below ₹2 lakh?**\n"
    "- **What if Acme pays 15 days late?** / **What if I spend ₹1.5 lakh on 10 Dec?**"
)


def _amount(text: str) -> Decimal | None:
    """'₹1.5 lakh' -> 150000, '2L' -> 200000, '50k' -> 50000, '1,20,000' -> 120000."""
    found = list(re.finditer(r"(₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|l\b|k\b|thousand|cr\b|crores?)?",
                             text, re.IGNORECASE))
    if not found:
        return None
    m = next((x for x in found if x.group(1) or x.group(3)), None) or \
        max(found, key=lambda x: Decimal(x.group(2).replace(",", "")))
    n = Decimal(m.group(2).replace(",", ""))
    unit = (m.group(3) or "").lower()
    if unit.startswith(("lakh", "lac")) or unit == "l":
        n *= 100000
    elif unit in ("k", "thousand"):
        n *= 1000
    elif unit.startswith("cr"):
        n *= 10000000
    return n


def _money_after(text: str, words: str) -> Decimal | None:
    m = re.search(rf"(?:{words})\s*(?:of|is|at|=)?\s*((?:₹|rs\.?|inr)?\s*\d[\d,]*(?:\.\d+)?\s*"
                  rf"(?:lakhs?|lacs?|l\b|k\b|thousand|cr\b|crores?)?)", text, re.IGNORECASE)
    return _amount(m.group(1)) if m else None


def _date_in(text: str, today: date) -> date | None:
    for m in re.finditer(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})", text, re.IGNORECASE):
        if m.group(2).lower() not in MONTHS:
            continue
        mon = MONTHS[m.group(2).lower()]
        year = today.year if mon >= today.month else today.year + 1
        return date(year, mon, min(int(m.group(1)), calendar.monthrange(year, mon)[1]))
    return None


class RulesProvider(Provider):
    name = "rules"

    def respond(self, history: list[dict[str, str]]) -> Reply:
        from app.chat.hinglish import normalise
        from app.chat.names import Shield
        from app.chat.reading import drop_remark
        from app.ledger.book import effective
        from app.chat.ledger_rules import GREETING, OUT_OF_SCOPE, REDIRECT, ledger_help, ledger_reply

        book = self.tools.store.book
        from app.chat.phrases import refuse, tidy, whole
        if book is not None and (no := refuse(history[-1]["content"], history, book)):
            return Reply(no, [])
        try:
            said = tidy(drop_remark(whole(history, book)), book)
        except ValueError as exc:                            # "31 Feb": that day doesn't exist
            return Reply(str(exc), [], confident=False)
        shield = Shield(effective(book) if book is not None else None, said)   # "Milk 500 ml" is a name: its 500 is not an amount
        calls: list[dict[str, Any]] = []
        try:
            q = normalise(shield.text)                       # Hinglish → the English the rules know
        except ValueError as exc:                            # "30 feb ko": that day doesn't exist
            return Reply(str(exc), calls, confident=False)
        if OUT_OF_SCOPE.search(q):
            return Reply(REDIRECT, calls)
        if GREETING.match(q):
            return Reply("Namaste! " + (ledger_help(book) if book is not None else HELP), calls)
        if (words := _small_talk(history[-1]["content"], history)):
            asked = next((t["content"] for t in reversed(history[:-1]) if t["role"] == "assistant"), "").rstrip().endswith("?")
            return Reply(words, calls, confident=not (asked and words.startswith("All right")))      # "yes" to an AI's own question is for the AI
        if book is not None:
            try:
                r = ledger_reply(self, q, shield.text, shield)
            except ValueError as exc:
                return Reply(shield.open(str(exc)), calls, confident=False)
            if r is not None:
                return r
        q = shield.open(q)
        t = q.lower()
        cov = self.tools.get_data_coverage()
        if book is not None and (r := self._about_the_book(shield, q, calls)) is not None:
            return r
        if book is not None and not _MONEY_QUESTION.search(q):
            return Reply(ledger_help(book) if not re.search(r"\?|\b(?:how|what|who|which|when|did|kitn\w*|kaun|kya|kab)\b", q, re.IGNORECASE) else NOT_BANK, calls, confident=False)
        if book is not None and _SHOP_WORDS.search(q) and not _BANK_WORDS.search(q):
            return Reply(NOT_BANK, calls, confident=False)
        if not cov["loaded"]:
            if self.tools.store.registers and re.search(r"balance|cash|bank|forecast|next \d+ days|run (?:out|short)", t):
                return Reply("Your sales file doesn't show a bank balance, so I can't tell your cash or forecast it. Add a bank statement to see that.", calls)
            if book is not None:
                return Reply(ledger_help(book), calls, confident=False)
            return Reply("Please upload a bank statement CSV first (or try the sample data), "
                         "then ask me about your cash flow.", calls)
        first, last = date.fromisoformat(cov["from"]), date.fromisoformat(cov["to"])

        try:
            past = re.search(r"\b(did|was|were|spent|paid|received|last|past|so far|in (?:20\d\d|" + "|".join(MONTHS) + r"))\b", t) and not re.search(r"\bif\b|\bwill\b|afford|forecast", t)
            if re.search(r"what if|delay|postpone|\blate\b|\bskip\b", t) or (not past and
                    re.search(MONEY_VERBS, t) and _amount(re.sub(r"\d+\s*(days?|weeks?)", "", t))):
                return self._what_if(t, last, calls)
            if not past and re.search(r"forecast|predict|projection|run (out|short)|next \d* ?(day|week|month)|"
                         r"in \d+ days|will i|coming (week|month)|future|enough (cash|money)|"
                         r"\b(30|60|90) days?\b|low cash|dip below|fall below", t):
                return self._forecast(t, calls)
            if re.search(r"recurring|subscriptions?\b|regular (payment|bill|cost)|fixed (cost|expense)|"
                         r"every month|monthly (bill|payment|cost)", t):
                return self._recurring(calls)
            if re.search(r"balance|how much (cash|money) (do|have|is)|cash (do i have|right now|today|"
                         r"in (the |my )?(bank|account))|current cash", t):
                return self._cash(calls)
            start, end, label, note = self._period(t, first, last)
            if note and start is None:
                return Reply(note, calls, confident=False)
            self._note = note
            if re.search(r"biggest|largest|\btop\b|highest|major", t):
                inflow = bool(re.search(r"income|receipt|received|paid me|client|customer|inflow|earn", t))
                return self._noted(self._largest("inflow" if inflow else "outflow", start, end, label, calls))
            if re.search(r"who paid|paid me|received|receipts|\bincome\b|inflows?|customers|clients|"
                         r"money (in|came)", t):
                return self._noted(self._inflows(start, end, label, calls))
            if re.search(r"\battendance\b|\bleave\b|\bexpiry\s+date", t):
                return Reply("I don't keep that. I know your stock, sales, dues, payments, expenses and bank statement.", calls, confident=False)
            for pattern, category in CATEGORY_WORDS:
                if re.search(pattern, t):
                    return self._noted(self._category(category, start, end, label, calls))
            if (on := re.search(r"\bspen[dt]\b.*?\bon\s+(?:the\s+|my\s+)?([a-z]{3,})", t)) and on.group(1) not in MONTHS and not start:
                return Reply(f"I can't see “{on.group(1)}” on its own in your bank statement. I can show a type of spending, for example **How much did I spend on rent?** "
                             "or **What were my biggest expenses?**", calls, confident=False)
            if re.search(r"summary|overall|how (did|was|is)|spen[dt]|expenses?|cash ?flow|profit|net|"
                         r"month|week|quarter|year|money (out|go)", t) or start:
                if book is not None and not re.search(r"\b(?:summary|overall|how|spen[dt]|expenses?|cash|money|bank|net|profit|statement|kaisa|income|came)\b", t):
                    return Reply(NOT_BANK, calls, confident=False)
                return self._noted(self._summary(start, end, label, calls))
        except ValueError as exc:
            return Reply(str(exc), calls, confident=False)
        return Reply(ledger_help(book) if book is not None else HELP, calls, confident=False)

    def respond_if_confident(self, history: list[dict[str, str]]) -> Reply | None:
        """Hybrid mode: an instant free answer if this question is clearly one free mode
        handles well; None means "send it to the AI"."""
        from app.chat.hinglish import normalise
        last = history[-1]["content"].strip()
        from app.chat.phrases import latin, refuse, whole
        book = self.tools.store.book
        try:
            said = whole(history, book)
        except ValueError:
            return self.respond(history)
        if book is not None and refuse(last, history, book):
            return self.respond(history)
        q = normalise(said)
        # an entry free mode can read is never worth a wait: the slip shows everything, and nothing is saved without Confirm
        from app.chat.building import _ENTRY
        from app.chat.ledger_rules import _NOT_HAPPENED
        if book is not None and "?" not in last and _ENTRY.search(q):
            first = self.respond(history)
            if self.tools.pending is not None or first.text in _NOT_HAPPENED.values():
                return first
            self.tools.pending = None
        if not is_simple(q, has_history=len(history) > 1 and said == latin(last, book)):      # a follow-up we could complete stands on its own
            return None
        reply = self.respond(history)
        return reply if reply.confident else None

    # ---- period parsing -------------------------------------------------
    _note = ""

    def _about_the_book(self, shield, q: str, calls: list) -> Reply | None:
        """A person or an item was named and the shop rules had no answer: the bank statement's totals aren't one."""
        from app.chat import asks
        w = asks.who(shield.book, shield.text)
        if re.search(r"\bwhat if\b|\bif\b|afford|forecast|\blate\b", q, re.IGNORECASE):
            return None
        from app.chat import reading
        from app.chat.ledger_rules import _NOT_HAPPENED
        kind = reading.event_kind(shield.text, q)
        if (w.parties or w.unknown) and kind in ("negative", "plan") and reading.numbers_in(q):
            return Reply(_NOT_HAPPENED[kind], calls, confident=False)
        if reading.numbers_in(q) and not asks._ASKS.search(shield.text) and "?" not in shield.text and not re.search(r"^\s*(?:forecast|next|will|compare|top|biggest)\b", q, re.IGNORECASE):
            from app.chat.careful import NOT_READ
            from app.chat.ledger_rules import _sort_of
            if kind == "happened" and len(several := _sort_of(shield.book, q.lower())) > 1 and not w.unknown:      # "6 metres of silk": which one?
                return Reply(shield.open(f"Which item do you mean: {' or '.join(i.name for i in several[:6])}? Nothing has been recorded yet."), calls, confident=False)
            return Reply(_NOT_HAPPENED[kind] if kind in ("negative", "plan") else NOT_READ, calls, confident=False)
        if w.parties:
            p = w.parties[0]
            return Reply(shield.open((asks.SUPPLIER_NO if p.kind == "supplier" else asks.PARTY_NO).format(who=p.name)), calls, confident=False)
        return None

    def _period(self, t: str, first: date, last: date) -> tuple[str | None, str | None, str, str]:
        """(from, to, its name, a note when the statement doesn't cover it)."""
        from app.chat import periods
        whole = f"{first:%d %b %Y} to {last:%d %b %Y}"
        got = periods.find(t, first)
        if got.problem:
            return None, None, whole, got.problem
        if got.span is None:
            return None, None, whole, ""
        s, e = got.span
        full = s.day == 1 and (s.year, s.month) == (e.year, e.month)
        name = f"{calendar.month_name[s.month]} {s.year}" if full else f"{s:%d %b %Y}" if s == e else f"{s:%d %b %Y} to {e:%d %b %Y}"
        if s > last:
            m = date(last.year, last.month, 1)
            return m.isoformat(), last.isoformat(), f"{calendar.month_name[m.month]} {m.year}", \
                f"Your bank statement ends on {last:%d %b %Y}, so it has nothing for {name}. This is the last month it covers."
        if e < first:
            return None, None, whole, f"Your bank statement starts on {first:%d %b %Y}, so it has nothing for {name}."
        note = f"Your bank statement ends on {last:%d %b %Y}, so this counts up to that day." if e > last and s <= last and not full else ""
        return s.isoformat(), e.isoformat(), name, note

    def _noted(self, r: Reply) -> Reply:
        if self._note and r.confident:
            r.text = self._note + "\n\n" + r.text
        self._note = ""
        return r

    # ---- answers ----------------------------------------------------------
    def _cash(self, calls) -> Reply:
        out = self._run("get_cash_position", {}, calls)
        if "error" in out:
            return Reply(out["error"], calls)
        d = date.fromisoformat(out["as_of"])
        both = (f" That adds up the {out['accounts']} bank accounts in your statements." if out.get("accounts") else "")
        return Reply(f"Your bank balance was **{out['balance']['display']}** on {d:%d %b %Y}, "
                     "the latest date in your statements." + both, calls)

    def _summary(self, start, end, label, calls) -> Reply:
        args = {k: v for k, v in (("start_date", start), ("end_date", end)) if v}
        out = self._run("get_cashflow_summary", args, calls)
        if "error" in out:
            return Reply(f"{out['error']} Your data covers {label}.", calls)
        grew = not out["net"]["value"].startswith("-")
        spend = [(k, v) for k, v in out["by_category"].items() if v["value"].startswith("-")][:4]
        lines = [f"For **{label}**: money in **{out['money_in']['display']}**, money out "
                 f"**{out['money_out']['display']}**, so cash {'grew' if grew else 'fell'} by "
                 f"**{out['net']['display'].lstrip('-')}**."]
        if spend:
            lines.append("Biggest spending areas:")
            lines += [f"- {k}: {v['display'].lstrip('-')}" for k, v in spend]
        if out["closing_balance"]:
            lines.append(f"Closing balance: {out['closing_balance']['display']}.")
        return Reply("\n".join(lines), calls)

    def _largest(self, direction, start, end, label, calls) -> Reply:
        args = {"direction": direction, "n": 5}
        args.update({k: v for k, v in (("start_date", start), ("end_date", end)) if v})
        out = self._run("get_largest_transactions", args, calls)
        if "error" in out:
            return Reply(out["error"], calls)
        if not out["transactions"]:
            return Reply(f"No {'money in' if direction == 'inflow' else 'payments'} in {label}.", calls)
        title = "Largest amounts received" if direction == "inflow" else "Biggest payments"
        lines = [f"{title} for **{label}**:"]
        for tx in out["transactions"]:
            d = date.fromisoformat(tx["date"])
            lines.append(f"- {d:%d %b}: **{tx['amount']['display'].lstrip('-')}** · {tx['category']} "
                         f"· {tx['description'][:45]}")
        return Reply("\n".join(lines), calls)

    def _inflows(self, start, end, label, calls) -> Reply:
        args = {"direction": "inflow", "limit": 8}
        args.update({k: v for k, v in (("start_date", start), ("end_date", end)) if v})
        out = self._run("list_transactions", args, calls)
        if "error" in out:
            return Reply(out["error"], calls)
        lines = [f"You received **{out['total_of_matched']['display']}** across {out['matched']} "
                 f"payments in **{label}**. Most recent:"]
        for tx in out["transactions"]:
            d = date.fromisoformat(tx["date"])
            lines.append(f"- {d:%d %b}: {tx['amount']['display']} · {tx['description'][:50]}")
        return Reply("\n".join(lines), calls)

    def _category(self, category, start, end, label, calls) -> Reply:
        args = {"category": category, "limit": 6}
        args.update({k: v for k, v in (("start_date", start), ("end_date", end)) if v})
        out = self._run("list_transactions", args, calls)
        if "error" in out:
            return Reply(out["error"], calls)
        if out["matched"] == 0:
            return Reply(f"I found nothing categorised as {category} in {label}.", calls)
        verb = "received" if not out["total_of_matched"]["value"].startswith("-") else "spent"
        lines = [f"You {verb} **{out['total_of_matched']['display'].lstrip('-')}** on {category} "
                 f"in **{label}** ({out['matched']} transactions)."]
        for tx in out["transactions"]:
            d = date.fromisoformat(tx["date"])
            lines.append(f"- {d:%d %b}: {tx['amount']['display'].lstrip('-')} · {tx['description'][:50]}")
        return Reply("\n".join(lines), calls)

    def _recurring(self, calls) -> Reply:
        out = self._run("get_recurring_items", {}, calls)
        if "error" in out:
            return Reply(out["error"], calls)
        if not out["items"]:
            return Reply("I couldn't spot recurring payments yet. I need at least two months of "
                         "statements to see a pattern.", calls)
        outs = [i for i in out["items"] if i["direction"] == "outflow"]
        ins = [i for i in out["items"] if i["direction"] == "inflow"]
        lines = [f"Your regular monthly payments add up to about **{out['monthly_fixed_out']['display']}**."]
        for i in outs[:8]:
            nd = date.fromisoformat(i["next_due"]) if i["next_due"] else None
            lines.append(f"- {i['name']}: {i['typical_amount']['display'].lstrip('-')}"
                         f"{' (varies)' if i['amount_varies'] else ''}"
                         f"{f', next around {nd:%d %b}' if nd else ''}")
        if ins:
            lines.append(f"Regular money coming in: about **{out['monthly_regular_in']['display']}** a month "
                         f"from {', '.join(i['name'] for i in ins[:4])}.")
        return Reply("\n".join(lines), calls)

    def _forecast(self, t: str, calls) -> Reply:
        if re.search(r"\b(?:for|in)\s+(?:" + "|".join(MONTHS) + r")\b", t):
            return Reply("I can only look ahead a number of days from your last statement, not at one month. Ask **Forecast the next 60 days**.", calls, confident=False)
        m = re.search(r"(\d+)\s*days?", t)
        days = int(m.group(1)) if m else (90 if "quarter" in t or "3 months" in t else
                                          60 if "2 months" in t else 7 if "week" in t else 30)
        days = max(1, min(days, 180))
        threshold = _money_after(t, r"below|under|less than|threshold|minimum|min")
        args: dict[str, Any] = {"days": days}
        if threshold is not None:
            args["min_balance"] = float(threshold)
        if re.search(r"worst|conservative|no new (client|income|payment)", t):
            args["conservative"] = True
        out = self._run("get_forecast", args, calls)
        if "error" in out:
            return Reply(out["error"], calls)
        until = date.fromisoformat(out["until"])
        low = date.fromisoformat(out["lowest_on"])
        old = _today() - date.fromisoformat(out["as_of"])
        lines = [f"Over the next {days} days (to {until:%d %b %Y}) your balance is projected to go from "
                 f"{out['start_balance']['display']} to **{out['end_balance']['display']}**.",
                 f"- Lowest point: **{out['lowest_balance']['display']}** around {low:%d %b}"]
        if out["min_balance_alert"]:
            if out["first_date_below_alert"]:
                b = date.fromisoformat(out["first_date_below_alert"])
                lines.append(f"- ⚠ It drops below {out['min_balance_alert']['display']} around **{b:%d %b}**")
            else:
                lines.append(f"- It stays above {out['min_balance_alert']['display']} the whole time")
        lines.append(f"- Regular payments due: {out['recurring_out']['display']}; regular money expected: "
                     f"{out['recurring_in']['display']}")
        if old.days > 7:
            if until < _today():
                lines.insert(0, f"Your statement ends on {date.fromisoformat(out['as_of']):%d %b %Y}, so this estimate only reaches days that have already passed. Please add a newer statement.")
            lines.append(f"- This counts from {date.fromisoformat(out['as_of']):%d %b %Y}, the last date in your statement. "
                         "Add a newer statement for a fresh forecast.")
        lines.append("Estimate: " + out["assumptions"][2].rstrip(".").lower() +
                     "; recurring items on their usual dates.")
        return Reply("\n".join(lines), calls)

    def _what_if(self, t: str, last: date, calls) -> Reply:
        if re.search(r"%|\bper\s?cent\b|\bgoes? up\b|\bgoes? down\b|\bincreases?\b|\bdrops?\b|\bfalls?\b|\bdoubles?\b|\bhalves\b|\b(?:a|per|every|each) month\b|\bmonthly\b", t):
            return Reply("I can only try one payment or one late customer at a time, not a percentage or a monthly change. For example **what if I spend ₹20,000 on "
                         "10 Jan?** or **what if Acme pays 15 days late?**", calls, confident=False)
        rec = self.tools.get_recurring_items()
        # "what if Sharma pays late" is about money coming in, never about an employee's salary
        pays_late = re.search(r"\bpays?\b|\bpaying\b|\bpayment\b", t) and re.search(r"\blate\b|delay", t) \
            and not re.search(r"\b(i|we)\s+(pay|delay)", t)
        names = [i["name"] for i in rec.get("items", [])
                 if not (pays_late and i.get("direction") == "outflow")
                 and (i.get("category") != "Salaries & wages" or re.search(r"salar|wage|staff", t))]
        def said(n: str) -> int:        # how much of this name is in the question: "Bank interest" is not "Bank charges"
            words = [w for w in n.lower().split() if len(w) > 3 and w not in {"salary", "payment", "challan"}]
            return sum(bool(re.search(rf"\b{re.escape(w)}\b", t)) for w in words) + 5 * (n.lower() in t)
        target = max(names, key=said, default=None)
        target = target if target and said(target) else None
        if target is None and pays_late and not re.search(r"\b(rent|gst|emi|salar\w*|wages?|electric\w*)\b", t):
            regular = [i["name"] for i in rec.get("items", []) if i.get("direction") == "inflow"]
            return Reply("I can only delay regular money that shows up in your bank statement"
                         + (f": {', '.join(regular[:5])}." if regular else ", and I don't see any yet.")
                         + " For anyone else, try an amount, for example **what if I receive ₹20,000 on 10 Dec?**", calls,
                         confident=False)
        if target is None:
            for pattern, category in CATEGORY_WORDS:
                if re.search(pattern, t) and any(i["category"] == category for i in rec.get("items", [])):
                    target = category
                    break
        days_m = re.search(r"(\d+)\s*(days?|weeks?)", t)
        changes: list[dict[str, Any]] = []
        if target and re.search(r"delay|late|postpone|push", t):
            n = int(days_m.group(1)) if days_m else 15
            if days_m and days_m.group(2).startswith("week"):
                n *= 7
            changes.append({"kind": "delay", "name": target, "days": n})
        elif target and re.search(r"stop|cancel|remove|skip|don't pay|lose", t):
            changes.append({"kind": "remove", "name": target})
        else:
            cleaned = re.sub(r"\d+\s*(days?|weeks?)", "", t)
            cleaned = re.sub(r"\b(on|by)\s+\d{1,2}(st|nd|rd|th)?\s+[a-z]{3,9}", "", cleaned)
            cleaned = re.sub(r"\b\d{1,2}(st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\b", "", cleaned)
            if re.search(r"\beach\b", cleaned) and len(re.findall(r"\d[\d,]*", cleaned)) > 1:
                return Reply("What's the total for all of them? For example **Can I afford to pay ₹1,50,000 next week?**", calls,
                             confident=False)
            amt = _amount(cleaned)
            if amt is None:
                return Reply("Tell me what to change, for example: **what if Acme pays 15 days late?**, "
                             "**what if I stop the Google subscription?** or **what if I spend ₹1.5 lakh "
                             "on 10 Dec?**", calls, confident=False)
            incoming = bool(re.search(r"receive|get paid|\bsell|\bsold\b|\bsale\b|comes? in|\bwin\b|earn|inflow|new client", t))
            when = _date_in(t, last) or (max(_today(), last) + timedelta(days=1) if "tomorrow" in t else None) or last + timedelta(days=7)
            label = ("loan to someone" if re.search(r"\b(lend|lent|led|loan)\b", t) else
                     "receipt" if incoming else "payment")
            changes.append({"kind": "one_off", "name": "Planned " + label,
                            "amount": float(amt if incoming else -amt), "date": when.isoformat()})
        # look far enough ahead to include the planned day (statements may end weeks before it)
        days = 30
        if changes[0].get("date"):
            days = min(366, max(30, (date.fromisoformat(changes[0]["date"]) - last).days + 7))
        out = self._run("run_what_if", {"changes": changes, "days": days}, calls)
        if "error" in out:
            hint = "" if "balance" in out["error"] else " Ask **what are my recurring payments?** to see the names I use."
            return Reply(out["error"] + hint, calls, confident=False)
        s = out["scenario"]
        low = date.fromisoformat(s["lowest_on"])
        what = s["assumptions"][-1]
        verdict = ""
        if re.search(r"okay|ok\b|fine|afford|safe|can i|should i|enough", t):
            lowest = Decimal(s["lowest_balance"]["value"])
            if lowest < 0:
                verdict = "⚠ **Not on current numbers:** your balance would go negative. "
            else:
                verdict = (f"**Your balance stays positive** (lowest about {s['lowest_balance']['display']}). "
                           "Whether that's comfortable depends on the cash buffer you want to keep. ")
        return Reply(
            verdict +
            f"**{what}.** Over the next {days} days:\n"
            f"- Lowest balance: **{s['lowest_balance']['display']}** around {low:%d %b} "
            f"(normally {out['baseline']['lowest_balance']['display']})\n"
            f"- Balance on {date.fromisoformat(s['until']):%d %b}: {s['end_balance']['display']} "
            f"(normally {out['baseline']['end_balance']['display']})", calls)
