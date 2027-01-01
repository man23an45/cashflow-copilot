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

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9

CATEGORY_WORDS = [
    (r"salar|wage|payroll|staff", "Salaries & wages"),
    (r"\brent\b|lease", "Rent"),
    (r"\bgst\b|\btax|tds", "Taxes & GST"),
    (r"\bemi\b|loan", "Loan EMI & repayments"),
    (r"marketing|\bads?\b|advert", "Marketing & ads"),
    (r"software|subscription|saas|tools?\b", "Software & subscriptions"),
    (r"electric|utilit|internet|broadband|phone|mobile bill", "Utilities & telecom"),
    (r"travel|uber|ola\b|flight|fuel|petrol", "Travel & transport"),
    (r"food|swiggy|zomato|meal|lunch", "Food & meals"),
    (r"bank charge|charges|fees", "Bank charges"),
    (r"\batm\b|cash withdraw", "Cash withdrawal"),
    (r"interest", "Interest income"),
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

        said = drop_remark(history[-1]["content"].strip())
        book = self.tools.store.book
        shield = Shield(effective(book) if book is not None else None, said)   # "Milk 500 ml" is a name: its 500 is not an amount
        q = normalise(shield.text)                           # Hinglish → the English the rules know
        calls: list[dict[str, Any]] = []
        if OUT_OF_SCOPE.search(q):
            return Reply(REDIRECT, calls)
        if GREETING.match(q):
            return Reply("Namaste! " + (ledger_help(book) if book is not None else HELP), calls)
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
        if not cov["loaded"]:
            if book is not None:
                return Reply(ledger_help(book), calls, confident=False)
            return Reply("Please upload a bank statement CSV first (or try the sample data), "
                         "then ask me about your cash flow.", calls)
        first, last = date.fromisoformat(cov["from"]), date.fromisoformat(cov["to"])

        try:
            if re.search(r"what if|delay|postpone|late|\bskip\b", t) or (
                    re.search(MONEY_VERBS, t) and _amount(re.sub(r"\d+\s*(days?|weeks?)", "", t))):
                return self._what_if(t, last, calls)
            if re.search(r"forecast|predict|projection|run (out|short)|next \d* ?(day|week|month)|"
                         r"in \d+ days|will i|coming (week|month)|future|enough (cash|money)|"
                         r"\b(30|60|90) days?\b|low cash|dip below|fall below", t):
                return self._forecast(t, calls)
            if re.search(r"recurring|subscriptions?\b|regular (payment|bill|cost)|fixed (cost|expense)|"
                         r"every month|monthly (bill|payment|cost)", t):
                return self._recurring(calls)
            if re.search(r"balance|how much (cash|money) (do|have|is)|cash (do i have|right now|today|"
                         r"in (the |my )?(bank|account))|current cash", t):
                return self._cash(calls)
            start, end, label = self._period(t, first, last)
            if re.search(r"biggest|largest|\btop\b|highest|major", t):
                inflow = bool(re.search(r"income|receipt|received|paid me|client|customer|inflow|earn", t))
                return self._largest("inflow" if inflow else "outflow", start, end, label, calls)
            if re.search(r"who paid|paid me|received|receipts|\bincome\b|inflows?|customers|clients|"
                         r"money (in|came)", t):
                return self._inflows(start, end, label, calls)
            for pattern, category in CATEGORY_WORDS:
                if re.search(pattern, t):
                    return self._category(category, start, end, label, calls)
            if re.search(r"summary|overall|how (did|was|is)|spen[dt]|expenses?|cash ?flow|profit|net|"
                         r"month|week|quarter|year|money (out|go)", t) or start:
                return self._summary(start, end, label, calls)
        except ValueError as exc:
            return Reply(str(exc), calls, confident=False)
        return Reply(HELP, calls, confident=False)

    def respond_if_confident(self, history: list[dict[str, str]]) -> Reply | None:
        """Hybrid mode: an instant free answer if this question is clearly one free mode
        handles well; None means "send it to the AI"."""
        from app.chat.hinglish import normalise
        q = normalise(history[-1]["content"].strip())
        if not is_simple(q, has_history=len(history) > 1):
            return None
        reply = self.respond(history)
        return reply if reply.confident else None

    # ---- period parsing -------------------------------------------------
    def _period(self, t: str, first: date, last: date) -> tuple[str | None, str | None, str]:
        def month_range(y: int, m: int) -> tuple[str, str, str]:
            s, e = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
            return s.isoformat(), e.isoformat(), f"{calendar.month_name[m]} {y}"
        if "last month" in t or "previous month" in t:
            prev = date(last.year, last.month, 1) - timedelta(days=1)
            # if the latest month is complete, "last month" means the latest month in the data
            if last.day >= 28:
                return month_range(last.year, last.month)
            return month_range(prev.year, prev.month)
        if "this month" in t:
            return month_range(last.year, last.month)
        for word in sorted(MONTHS, key=len, reverse=True):
            if re.search(rf"\b{word}\b", t):
                m = MONTHS[word]
                y = last.year if m <= last.month else last.year - 1
                return month_range(y, m)
        mdays = re.search(r"last (\d+) days", t)
        if mdays:
            s = last - timedelta(days=int(mdays.group(1)) - 1)
            return s.isoformat(), last.isoformat(), f"the last {mdays.group(1)} days"
        return None, None, f"{first:%d %b %Y} to {last:%d %b %Y}"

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
            lines.append(f"- This counts from {date.fromisoformat(out['as_of']):%d %b %Y}, the last date in your statement. "
                         "Add a newer statement for a fresh forecast.")
        lines.append("Estimate: " + out["assumptions"][2].rstrip(".").lower() +
                     "; recurring items on their usual dates.")
        return Reply("\n".join(lines), calls)

    def _what_if(self, t: str, last: date, calls) -> Reply:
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
            when = _date_in(t, last) or last + timedelta(days=7)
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
