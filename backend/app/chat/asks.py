"""Questions about the shop's own book: who, what and when are read first, and every part must be used.

The old rules answered with whatever they had: a question about Khan's payments got the whole bank statement, "since
November" got one day, "Sharma" got the first Sharma. Here a part that can't be read is said so. An honest "I didn't get
that" beats a confident answer to another question. Figures come only from the tools."""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal

from app.chat import careful, periods, reading
from app.chat.agent import Reply
from app.chat.period_rules import when
from app.clock import today

I = re.IGNORECASE
_ASKS = re.compile(r"\?|\b(?:how\s+(?:much|many)|what|show|tell|total|last|which|who|whom|whose|when|did|does|has|have|is|was|were|are|am|list|stock|summary|report|average|least|worst|entry|invoice|kitn[aei]|kya|kisne|kisko|kiska|kab|batao|dikhao|average|compare)\b|"
                   r"\b(?:collected|received|recorded)\s+(?:today|yesterday|this|last|in|on)\b|^\s*(?:rent|salar(?:y|ies)|electricity|bijli|kiraya|transport|petrol|internet|recharge)\s+(?:in|this|last|for|on)\b|^\s*(?:bank\s+|opening\s+|closing\s+)?balance\b|^\s*(?:my\s+|all\s+|aaj\s+|today'?s?\s+)?(?:sales?|expenses?|bikri|kharch\w*|profit|dues|payments?|purchases?|receipts?|collections?|turnover|revenue|returns?|best|top)\b|\b(?:sales?|expenses?|bikri|kharcha|profit|balance|dues|history|hisaab)\s*$", I)
SOLD = re.compile(r"\b(?:sell|selling|sold|sales?|bikri|becha|beche|bechi|bika|biki|bike|turnover|revenue)\b", I)
SPENT = re.compile(r"\b(?:expenses?|kharch\w*|spent|spend|spending)\b", I)
PAID = re.compile(r"\b(?:pay|pays|paid|payments?|paisa|paise|diy[ae]|di|receipts?|collected|collections?|collect|received|mil[aei])\b", I)
BOUGHT = re.compile(r"\b(?:buy|bought|purchase[ds]?|take|took|taken|get|got|receiv\w+|came|come|arrived?|kharid\w*|liya|liye|li|aaya|aayi|aaye|mangaya|supplied|deliver\w*)\b", I)
PROFIT = re.compile(r"\b(?:profits?|munafa|margins?|net\s+worth|loss(?:es)?\s+or|earn(?:ed|ings?)?|kamai|kamaya)\b", I)
OWES = re.compile(r"\b(?:owes?|owed|dues?|outstanding|unpaid|baaki|baki|udhaa?r|lena|lene|dena|dene|receivables?|payables?|balance|hisaa?b|khata)\b", I)
OVERDUE = re.compile(r"\boverdue\b|\bpast\s+due\b|\blate\s+(?:paying|payment|payers?)\b", I)
RANKS = re.compile(r"\b(?:average|avg|highest|lowest|which\s+(?:day|month|week|customer|item)|per\s+(?:day|week|month|customer)|day\s?wise|item\s?wise|customer\s?wise|by\s+(?:customer|item|day|month)|least|slow(?:est)?|worst|"
                   r"compare\w*|comparison|versus|vs|than|better|increas\w*|decreas\w*|growing|growth|trend|percent\w*|%|target|ratio|how\s+many\s+days|no\s+sales|difference|best\s+(?:day|month|week|customer|\d+\s+days?))\b", I)
LIMITS = re.compile(r"\b(?:more\s+than|less\s+than|over|above|below|under|at\s+least|older\s+than|except|excluding|apart\s+from|without)\b", I)
MY_SUPPLIERS = re.compile(r"\b(?:do\s+(?:i|we)\s+owe|(?:i|we)\s+owe|suppliers?|payables?|i\s+have\s+to\s+pay|mujhe\s+(?:kitna\s+|kisko\s+)?dena)\b", I)
RANK_NO = ("I can't rank or compare days, months, customers or items on my own yet. Ask me one at a time, for example **How much did I sell in November?** "
           "and then **How much did I sell in December?**")
TWO_NO = "That's more than one question. Please ask one at a time, so I don't miss part of it."
LIMIT_NO = "I can't filter the list like that yet, so I haven't guessed. Ask **Who owes me money?** for everyone, with the amount and days overdue for each."
PROFIT_NO = ("I can't work out profit, because I don't know what your goods cost you. I can show your sales and your expenses, for example "
             "**How much did I sell last month?**")
PARTY_NO = ("I'm not sure what you'd like to know about **{who}**. You can ask **How much does {who} owe me?**, **How much did {who} pay last month?** or "
            "**What did {who} buy last month?**")
SUPPLIER_NO = ("I'm not sure what you'd like to know about **{who}**. You can ask **How much do I owe {who}?**, **How much did I pay {who} last month?** or "
               "**What did I buy from {who} last month?**")
BOOK_NOTE = "From entries saved in your book."

_NOT_NAME = careful._KNOWN | set("""owe owes owed pay pays much many how what when where why who whom which whose does did has have had been being total until till since ever still again left right remaining
last month week year today yesterday january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec monday tuesday wednesday thursday
friday saturday sunday overdue outstanding buy bought sell history statement details detail name number phone mobile whatsapp pending clear settled late reminder draft send message more less than most
kitna kitne kitni kaun kab kya batao dikhao lena dena baaki hisaab khata udhaar together both altogether exactly currently actually please tell show list about regarding
or but if then only him her them it one two three first invoices invoice bills""".split())


_SUBJECT = re.compile("|".join(r.pattern for r in (SOLD, SPENT, PAID, BOUGHT, PROFIT, OWES, OVERDUE)), I)
ADJUST = [("own_use", re.compile(r"\b(?:take|took|taken)\b.*\bhome\b|\bhome\s+use\b|\bown\s+use\b|\bghar\b", I)), ("stock_loss", re.compile(r"\b(?:damaged?|expired|wast(?:ed|e|age)|spoil\w*|lost|stolen|broken|kharab)\b", I)),
          ("sales_return", re.compile(r"\breturn(?:s|ed)?\b|\bwapas\b|\bcame\s+back\b", I))]


class Who:
    def __init__(self, parties=(), unknown="", unsure=()):
        self.parties, self.unknown, self.unsure = list(parties), unknown, list(unsure)


def who(book, text: str, kind: str | None = None) -> Who:
    """The people a question names: known ones, a name the book doesn't have, or a first name several share."""
    from app.ledger import book as L
    t, found, used = text, [], []
    goods = {w for i in book.items for w in re.findall(r"[a-z]+", i.name.lower())} | {a.lower() for i in book.items for a in i.aliases}
    for a, b, group in L.party_mentions(book, t):
        group = [p for p in group if kind is None or p.kind == kind] or group
        full = [p for p in group if t[a:].lower().startswith(p.name.lower())]
        if full:
            best = full[:1]
            b = a + len(best[0].name)
            if (m := re.match(rf"\s+({L._BUSINESS})\b", t[b:], I)) and m[1].lower() not in goods:
                return Who(unknown=f"{t[a:b]} {m[1]}")         # "Meena Stores" isn't Meena
        else:                                            # which of the Sharmas shares most of the words said next?
            said = re.findall(r"[A-Za-z0-9]+", t[a:])[:4]
            score = {p.name: next((n for n, (x, y) in enumerate(zip([*re.findall(r"[a-z0-9]+", p.name.lower()), ""], [*(w.lower() for w in said), ""])) if x != y), 9) for p in group}
            top = max(score.values())
            best = [p for p in group if score[p.name] == top]
            words = said[:top]
            nxt = said[top].lower() if len(said) > top else ""
            b = a + re.match(r"\W*".join(map(re.escape, words)) if words else "", t[a:]).end()
            between = re.match(r"\s+", t[b:])
            if nxt and between and nxt not in _NOT_NAME and not _SUBJECT.match(nxt) and nxt not in goods and not re.fullmatch(r"ji|bhai|didi|uncle|aunty|sir|madam", nxt) \
                    and not any(nxt.startswith(w[:5]) for p in best for w in p.name.lower().split()):
                return Who(unknown=f"{t[a:b]} {said[top]}")     # "Ramesh Yadav" isn't Ramesh Kumar, "Flat 303" isn't Flat 302
        if len(best) > 1:
            return Who(unsure=[p.name for p in best])
        if best and best[0] not in found:
            found.append(best[0])
        used.append((a, b))
    if not found:
        from app.chat.ledger_rules import _unknown_name
        m = re.search(r"\b(?:did|does|has|is)\s+((?!the\b|my\b|any\b)[A-Za-z][\w.'&-]*(?:\s+[\w.'&-]+){0,2}?)\s+(?:buy|bought|pay|paid|owe|take|taken|return\w*|give|given|clear\w*|settle\w*)\b", t, I)
        name = m[1] if m and m[1].split()[0].lower() not in _NOT_NAME and not L.parties_in_text(book, m[1]) else _unknown_name(book, t)
        if name and name.lower() not in _NOT_NAME and not _SUBJECT.match(name):
            return Who(unknown=name)
    if not found:                                          # "Nair" for Dr. Nair Clinic: any word of a name that only one name has
        for w in re.findall(r"[A-Za-z]{3,}", t):
            k = w.lower()
            if k in _NOT_NAME or k in goods or re.fullmatch(L._BUSINESS, k):
                continue
            hits = [p for p in book.parties if k in p.name.lower().split() and (kind is None or p.kind == kind)]
            if len(hits) == 1:
                if (m := re.search(rf"\b{re.escape(w)}\s+([A-Za-z]+)", t)) and re.fullmatch(L._BUSINESS, m[1], I) and m[1].lower() not in hits[0].name.lower():
                    return Who(unknown=m[0])               # "Meena Stores" isn't Meena
                found.append(hits[0])
                break
            if len(hits) > 1:
                return Who(unsure=[p.name for p in hits])
    return Who(found)


def _unsure(names: list[str]) -> str:
    return f"Which one do you mean: {' or '.join(names)}? Please say the full name."


def _nobody(name: str) -> str:
    return (f"I couldn't find anyone called “{name}” in your book. Records → Customers and suppliers lists "
            f"everyone. If they're new, say **Add customer {name}**.")


def answer(provider, book, question: str, typed: str, unknown, items_in, run, calls: list) -> Reply | None:
    """The reply, or None to let the older rules (stock, dues, reminders, cash flow) answer."""
    from app.ledger import book as L
    say = lambda text, sure=True: Reply(text, calls, confident=sure)  # noqa: E731
    both = f"{typed} \n {question}"
    nameless = careful._cut_names(typed, [p.name for p in book.parties], "Qzname")
    odd = reading.event_kind(nameless, nameless)
    if (odd in ("negative", "wrong") or odd == "plan" and reading.numbers_in(nameless)) and not re.search(r"\?|\bhow\s+(?:much|many)\b|\bkitn[aei]\b", typed, I):
        return None
    from app.chat.hinglish import HINDI_HINT, normalise
    if (out_of := re.search(r"\b(?:run|runs|running)\s+out\b|\bkhatam\s+hog[ai]\b|\bkab\s+tak\s+chaleg[ai]\b", typed, I)) and (gone := items_in(normalise(typed))):
        rows = [run("get_stock", {"item": it.name}) for it in gone[:3]]
        return say("I can't predict when it will run out yet. In stock now: " + ", ".join(f"{r['item']} {r['quantity']} {r['unit']}" for r in rows) + ".")
    if not _ASKS.search(typed) or re.search(r"\b(?:what\s+if|agar|if\s+i|if\s+we|afford|should|can\s+i|could|will|forecast|predict|recurring|cancel|undo|add|naya|nayi)\b", both, I):
        return None
    if re.search(r"\b(?:remind\w*|draft|follow\s?up|chase|phone\s+number|mobile|contact|reorder|low\s+stock|running\s+low)\b", both, I):
        return None
    if (plain := normalise(typed)) != typed and not HINDI_HINT.search(plain):
        typed = plain                                       # "market me kitna paisa fasa hai" is "Who owes me money?"
    if (m := re.search(r"\b((?:INV|BILL|OB\d*|BAL\d*)-[\w-]*\w)\b", typed, I)) and not re.search(r"\b(?:received|paid|against|for)\b.*\d{3,}.*\b(?:INV|BILL)", typed, I):
        out = run("get_invoice", {"invoice": m[1].upper()})
        if "error" in out:
            return say(out["error"], False)
        left = float(out["outstanding"]["value"])
        side = "from" if out["kind"] == "purchase" else "to"
        return say(f"**{out['invoice']}** {side} **{out['party']}**, {date.fromisoformat(out['date']):%d %b %Y}: {out['amount']['display']}. "
                   + (f"{out['outstanding']['display']} is still unpaid, due {date.fromisoformat(out['due']):%d %b %Y}." if left else "It is fully paid."))
    if re.search(r"^\s*(?:what\s+(?:was|is)\s+|show\s+(?:me\s+)?)?(?:the\s+|my\s+)?(?:last|latest|aakhri|pichhli)\s+entry\s*\??\s*$", typed, I) or (m := re.search(r"\b(?:show|what\s+(?:is|was)|see)\s+(?:entry\s+)?(E\d{1,5})\b", typed, I)):
        out = run("get_activity_log", {"limit": 50})
        want = m[1].upper() if m else None
        e = next((x for x in out["entries"] if want is None or x["id"] == want), None)
        if not out["entries"]:
            return say("No entries have been saved through the chat yet.")
        return say(f"**{e['id']}**: {e['summary'].split(';')[0]}" if e else "I couldn't find that entry. Records → Entries lists everything you have saved.")
    if (m := re.fullmatch(r"List all my (customers|suppliers)", typed.strip(), I)):
        names = run("get_people", {"kind": m[1].lower()[:-1]})["people"]
        return say(f"You have {len(names)} {m[1].lower()}:\n" + "\n".join(f"- {n}" for n in names) if names else f"You have no {m[1].lower()} in your book yet.")
    bank = bool(provider.tools.store.transactions)
    if (r := _biggest_expense(provider, book, typed, run, calls, bank)) is not None or (r := _by_way(provider, book, typed, run, calls, bank)) is not None:
        return r
    first = min((x.date for x in [*book.invoices, *book.cash_sales, *book.expenses, *book.payments, *book.movements]), default=None)
    found = periods.find(typed, first)
    rest = found.rest
    sold, spent, paid, bought = SOLD.search(rest), SPENT.search(rest), PAID.search(rest), BOUGHT.search(rest)
    profit, owes, overdue = PROFIT.search(rest), OWES.search(rest), OVERDUE.search(rest)
    top = re.search(r"\b(?:best|top|most|fastest)[\s-]*(?:sell\w*|sold)\b|\bsells?\s+(?:the\s+)?(?:most|best|fastest)\b|\bsabse\s+zyada\s+\w*\s*(?:bik|bech)\w*|\bsold\s+(?:the\s+)?most\b", rest, I)
    people = who(book, rest)
    if (people.unknown or people.unsure) and _SUBJECT.search(rest) and re.search(r"\?|\b(?:how|what|did|does|is|has|kitn[aei]|kya)\b", typed, I):
        return say(_nobody(people.unknown) if people.unknown else _unsure(people.unsure), False)
    if not people.parties and re.search(r"\b(?:he|she|him|her|uska|uski|uske|usko|usne)\b", rest, I) and _SUBJECT.search(rest):
        return say("Who do you mean? Please say the name, for example **How much does Sharma owe me?**", False)
    if reading.numbers_in(rest) and not LIMITS.search(rest) and not RANKS.search(rest) and not top and not overdue:
        return None                                         # "Has Sharma paid 5000?": the entry rules say it's a question and show the balance
    items = items_in(normalise(rest)) or items_in(rest)
    adjust = next((k for k, rx in ADJUST if rx.search(rest)), None)
    past_stock = items and found.span and found.span.end < today() and re.search(r"\b(?:stock|was\s+there|were\s+there|had|have|left|tha|thi|the)\b", rest, I) and not (sold or spent or bought)
    if past_stock:
        rows = [run("get_stock_on", {"item": it.name, "date": found.span.end.isoformat()}) for it in items[:3]]
        return say("\n".join(r["error"] if "error" in r else f"**{r['item']}**: {r['quantity']} {r['unit']} in stock at the end of {date.fromisoformat(r['as_of']):%d %b %Y}." for r in rows))
    if items and re.search(r"\bopening\s+stock\b", rest, I):
        return say("Opening stock of which day? For example **How much sugar was in stock on 1 Dec?**", False)
    if adjust and not (sold or spent or owes or overdue) and not re.search(r"\bpolicy\b", rest, I):
        if found.problem:
            return say(found.problem, False)
        one = people.parties[0] if people.parties else None
        kind = "purchase_return" if adjust == "sales_return" and (one and one.kind == "supplier" or re.search(r"\bsuppliers?\b|\bi\s+return", rest, I)) else adjust
        args = found.args() or {"start_date": (first or today()).isoformat(), "end_date": today().isoformat()}
        out = [run("get_returns_and_losses", {"kind": kind, **({"item": it.name} if it else {}), **({"party": one.name} if one else {}), **args}) for it in items[:3] or [None]]
        if "error" in out[0]:
            return say(out[0]["error"])
        at = when(out[0]["period"]) if found.args() else "so far"
        rows = [f"- {r['item']}: {r['quantity']} {r['unit']}" for o in out for r in o["items"]]
        money = sum((Decimal(o["amount"]["value"]) for o in out), Decimal(0))
        if not rows and not money:
            return say(f"{out[0]['what']}{' (' + one.name + ')' if one else ''} {at}: nothing recorded.")
        from app.engine.summary import inr
        return say("\n".join([f"{out[0]['what']}{' (' + one.name + ')' if one else ''} {at}:", *rows, *([f"- Money: {inr(money)}"] if money else []), BOOK_NOTE]))
    cat = L.expense_category(rest)
    if cat != L.OTHER_EXPENSE and not items and not (people.parties or sold or owes or profit) and not re.search(r"\b(?:rate|slab|due|collect\w*|biggest|next|suppl\w*)\b", rest, I) and not found.problem:
        whole = found.args() or {"start_date": (first or today()).isoformat(), "end_date": today().isoformat()}
        out = run("get_sales_and_expenses", whole)
        row = next((r for r in out.get("expenses_by_category", []) if r["category"] == cat), None)
        if row:                                             # the shop's own book knows; the bank statement is asked only when it doesn't
            return say(f"{cat} {when(out['period']) if found.span else 'so far'}: **{row['amount']['display']}**\n{BOOK_NOTE}")
        calls.pop()
        if not bank or (found.span and found.span.start > provider.tools.store.transactions[-1].date):
            return say(f"No {cat.lower()} expense is recorded in your book {when(out['period']) if 'period' in out and found.span else 'so far'}.")
    if re.search(r"\bbank\b|\bcash\b", rest, I) and re.search(r"\bbalance\b", rest, I) and bank and found.span and found.span.end >= provider.tools.store.transactions[-1].date:
        return provider._cash(calls)                        # the latest one there is; the answer names its date
    if re.search(r"\bbalance\b", rest, I) and not people.parties and (found.span or re.search(r"\bopening\b|\bend\s+of\b", rest, I)):
        return say("I can only show your latest bank balance, not a past one. Ask **How much cash do I have?**", False)
    if re.search(r"\b(?:summary|report)\b|\bhow\s+(?:did|was|is)\b.*\b(?:go|going|day|business|shop|dukaan)\b|\bhisaa?b\b", typed, I) and not people.parties and not (sold or spent or paid or bought) \
            and found.span and (found.span.end - found.span.start).days < 7:
        from app.chat.period_rules import _shop_total
        return _shop_total(book, "sales and expenses", found.args(), True, True, run, False, calls)
    if not items and not people.parties and re.search(r"\bpurchases?\b|\bwhat\s+(?:did|have)\s+(?:i|we)\s+(?:buy|bought)\b", rest, I) and not spent:
        return say(found.problem, False) if found.problem else say(RANK_NO, False) if RANKS.search(rest) else _bought(run, calls, [], None, found.args())
    everyone = {"start_date": (first or today()).isoformat(), "end_date": today().isoformat()}
    if items and not people.parties and not found.problem and (m := re.search(r"\b(?:who|which\s+(?:customers?|suppliers?)|kisne|kis\s?ne|kaun)\b.*?\b(bought|buys?|took|takes|purchased|liya|li|kharid\w*|suppl\w+|sells?\s+(?:me|us)|gives?|deliver\w*|deta|dete|lata|from)\b", rest, I)):
        return _by_person(run, calls, "sold" if re.match(r"bought|buy|took|take|purchased|li|kharid", m[1], I) else "received", items, found.args(), everyone)
    subject = sold or spent or paid or bought or profit or owes or overdue
    if not subject:
        if people.parties and not items and not re.search(r"\b(?:stock|entr(?:y|ies))\b", rest, I) and _ASKS.search(typed) and len(typed.split()) > 1:
            p = people.parties[0]
            return say((SUPPLIER_NO if p.kind == "supplier" else PARTY_NO).format(who=p.name), False) if not re.search(r"\b(?:phone|number|address)\b", rest, I) else None
        return None
    if re.search(r"\bbank\b|\bcash\s+(?:balance|do|in)\b|\bbiggest\b|\blargest\b|\btransactions?\b|\bsalar\w+\s+to\b", rest, I) and not people.parties:
        return None
    if typed.count("?") > 1 or (len({bool(x) and n for n, x in (("s", sold), ("o", owes or overdue), ("st", re.search(r"\b(?:left|stock)\b", rest, I)))} - {False, None}) > 1
                                and re.search(r"\b(?:and|aur)\b", rest, I)):
        return say(TWO_NO, False)
    if profit and not sold:
        return say(PROFIT_NO) if found.problem or True else None
    about_people = owes or paid or bought or sold or overdue
    if owes and items and not people.parties:
        return say("Whose dues? Please say the customer's or supplier's name as it is in Records.", False)
    if about_people and (people.unsure or people.unknown):
        return say(_unsure(people.unsure) if people.unsure else _nobody(people.unknown), False)
    if found.problem and (sold or spent or paid or bought) and not (RANKS.search(rest) and not top):
        return say(found.problem, False)
    if RANKS.search(rest) and not top and (sold or spent or bought or owes and not re.search(r"\bthan\b|\bwhich\s+customer\b", rest, I)):
        return say(RANK_NO, False)
    span = found.span
    args = found.args()
    last30 = {"start_date": (today() - timedelta(days=29)).isoformat(), "end_date": today().isoformat()}
    one = people.parties[0] if people.parties else None
    if len(people.parties) > 1 and not (owes and not LIMITS.search(rest)):
        return say("You named " + " and ".join(p.name for p in people.parties) + ". Please ask about one at a time.", False)

    # ---- dues ----------------------------------------------------------------------------------
    if overdue and not one:
        return _overdue(run, calls, suppliers=bool(MY_SUPPLIERS.search(rest) or re.search(r"\bbills?\b|\bi\s+have\b", rest, I)), rest=rest)
    if (owes or overdue) and not paid and not (sold or bought or spent):
        if not one and LIMITS.search(rest) or re.search(r"\bexcept\b|\bexcluding\b", rest, I) or not one and re.search(r"\b(?:oldest|older|biggest|most|how\s+many|when|top)\b", rest, I) or span and not one:
            limited = _limited(run, calls, rest)
            return limited or say(LIMIT_NO, False)
        if len(people.parties) > 1:
            lines = []
            for p in people.parties[:4]:
                out = run("get_balances", {"party": p.name})
                lines.append(f"**{p.name}** owes you **{out['owes_you']['display']}**." if "owes_you" in out else f"You owe **{p.name}** **{out['you_owe']['display']}**.")
            return say("\n".join(lines))
        if one:
            from app.chat.ledger_rules import dues_of
            return dues_of(run, one.name, calls)
        return None                                         # everyone: the dues rules know how to show that
    # ---- who paid, and how much ------------------------------------------------------------------
    if paid and not sold and not spent and not items:
        if one and one.kind == "supplier" or (not one and re.search(r"\b(?:i|we|did\s+i|suppliers?)\b.*\b(?:pay|paid)\b|\bsuppliers?\b", rest, I) and not re.search(r"\b(?:paid|pay)\s+me\b", rest, I)):
            if not one and not re.search(r"\bsuppliers?\b", rest, I):
                return None                                 # "how much did I pay": rent, bills, anyone; the other rules know those
            return _paid_out(run, calls, one, args, bank)
        if one or re.search(r"\b(?:customers?|who|me|received|receipts?|collect\w*|kisne|aaj|today|grahak)\b", rest, I) or span:
            if not one and re.search(r"\b(?:salary|rent|gst|tax|emi|loan|interest|refund|income|bill)\b", rest, I):
                return None
            return _paid_in(book, run, calls, one, args, bank)
        return None
    # ---- what was bought -----------------------------------------------------------------------------
    if bought and not sold and not (spent and not items) and (items or (one and one.kind == "supplier")) and not (one and one.kind == "customer"):
        return _bought(run, calls, items, one, args)
    if bought and one and one.kind == "customer" and not sold:
        if not items:
            return _bought_by(run, calls, one, args, everyone)
        sold = True
    # ---- what was sold --------------------------------------------------------------------------------
    if top:
        from app.chat.period_rules import _best_sellers
        out = run("get_best_sellers", args or last30)
        if not args and not out.get("items") and first:       # nothing in the last 30 days: the whole book, and the answer says so
            calls.pop()
            out = run("get_best_sellers", everyone)
        return _best_sellers(typed, lambda *_: out, calls)
    if sold and (items or one):
        if one and one.kind == "supplier":
            return say(f"{one.name} is a supplier in your book, so there are no sales to them. Ask **What did I buy from {one.name}?**", False)
        groups = [g for _, _, g in L.item_mentions(book, normalise(rest))]
        return _sold(run, calls, items, one, args, all_time=first, shared=any(len(g) > 1 for g in groups))
    if sold and not items and not one and (name := unknown(rest)) and name.lower() not in _NOT_NAME:
        return say(_nobody(name), False)
    if sold and reading.numbers_in(rest) and "?" not in typed and not re.match(r"\s*(?:how|what|which|kitn|show|tell)", typed, I):
        return None                                         # "sales 8500": an entry
    if sold or (spent and (book.expenses or not bank)):
        from app.chat.period_rules import _shop_total
        if reading.numbers_in(rest):
            return say(LIMIT_NO.split(". Ask")[0] + ".", False)
        span_args = args or {"start_date": today().isoformat(), "end_date": today().isoformat()}
        if not args and re.search(r"\b(?:total|all|kul)\b", rest, I) and first:
            span_args = {"start_date": first.isoformat(), "end_date": today().isoformat()}
        return _shop_total(book, typed, span_args, bool(sold), bool(spent), run, bank, calls)
    return None


_BIG = re.compile(r"\b(?:biggest|largest|highest|top|sabse\s+(?:bada|bade|badi|zyada))\b.*\b(?:expenses?|kharch\w*)\b", I)
_WAYS = [("upi", "UPI", r"\b(?:upi|gpay|google\s?pay|phonepe|paytm)\b", "upi"), ("card", "card", r"\bcards?\b", "card"), ("cash", "cash", r"\b(?:cash|nakad|nagad)\b", "")]
_CAME = re.compile(r"\b(?:sold|sell|sales?|bikri|becha|aay[ae]|aaya|came|come|received?|mil[ae])\b", I)


def _biggest_expense(provider, book, typed: str, run, calls: list, bank: bool) -> Reply | None:
    """The shop's own expenses, and beside them the bank's biggest payments: never "nothing today"."""
    if book is None or not _BIG.search(typed):
        return None
    found = periods.find(typed)
    if found.problem:
        return None
    args = found.span.args() if found.span else {}
    rows = run("get_largest_expenses", args)["expenses"]
    if not rows and bank:                                 # only the bank statement has any: its own answer says more
        calls.pop()
        return None
    lines = ["No expenses are saved in your book" + (" for those days." if found.span else " yet.")] if not rows else ["Biggest expenses in your book" + (f" {found.span.start:%d %b} to {found.span.end:%d %b %Y}" if found.span else " so far") + ":",
             *[f"- {date.fromisoformat(r['date']):%d %b}: **{r['amount']['display']}** · {r['category']}" for r in rows]]
    if bank:
        out = run("get_largest_transactions", {"direction": "outflow", "n": 3, **args})
        if out.get("transactions"):
            lines += ["Biggest payments in your bank statement:", *[f"- {date.fromisoformat(x['date']):%d %b}: **{x['amount']['display'].lstrip('-')}** · {x['description'][:45]}" for x in out["transactions"]]]
    return Reply("\n".join(lines), calls)


def _by_way(provider, book, typed: str, run, calls: list, bank: bool) -> Reply | None:
    """"UPI se kitna aaya": only what came by UPI, never everything."""
    from app.ledger import book as L
    way = next((w for w in _WAYS if re.search(w[2], typed, I)), None)
    if way is None or sum(bool(re.search(w[2], typed, I)) for w in _WAYS) > 1 or not _CAME.search(typed) or L.parties_in_text(book, typed) or L.items_in_text(book, typed) \
            or re.search(r"\b(?:balance|have|hai|flow|spen[dt]|paid|expenses?|deposit\w*|forecast)\b", typed, I):
        return None
    found = periods.find(typed)
    if found.problem or reading.numbers_in(found.rest):
        return None
    key, name, _, in_bank = way
    args = found.args() or {"start_date": "2000-01-01", "end_date": today().isoformat()}
    out = run("get_sales_and_expenses", args)
    at = when(out["period"]) if found.span else "so far"
    got = out["paid_by_method"].get(key)
    lines = [f"Sales paid by {name} {at}: **{got['display'] if got else '₹0.00'}**", "From entries saved in your book."]
    if bank and in_bank:
        tx = run("list_transactions", {**args, "direction": "inflow", "search": in_bank, "limit": 5})
        if tx.get("matched"):
            lines.append(f"Your bank statement shows **{tx['total_of_matched']['display']}** coming in by {name} over the same days, across {tx['matched']} entries. It may hold the same sales, so don't add the two.")
    return Reply("\n".join(lines), calls)


def _lines_when(out: dict) -> str:
    return when(out["period"])


def _paid_in(book, run, calls, one, args, bank) -> Reply:
    out = run("get_money_received", {**({"party": one.name} if one else {}), **(args or {"start_date": "2000-01-01", "end_date": today().isoformat()})})
    if "error" in out:
        return Reply(out["error"], calls)
    at = " " + when(out["period"]) if args else " so far"
    if not out["payments"]:
        return Reply((f"No payment from **{one.name}** is recorded in your book{at}." if one else f"No customer payment is recorded in your book{at}.")
                     + (" Your bank statement is separate: ask **What money came in?** for that." if bank and not one else ""), calls)
    head = (f"**{one.name}** paid you **{out['received_total']['display']}**{at}:" if one else f"Customers paid you **{out['received_total']['display']}**{at}:")
    rows = [f"- {date.fromisoformat(r['date']):%d %b}: {r['amount']['display']}" + ("" if one else f" from {r['party']}") for r in out["payments"][:8]]
    more = [f"- and {len(out['payments']) - 8} more"] if len(out["payments"]) > 8 else []
    return Reply("\n".join([head, *rows, *more, BOOK_NOTE]), calls)


def _paid_out(run, calls, one, args, bank) -> Reply | None:
    out = run("get_supplier_payments", args or {"start_date": "2000-01-01", "end_date": today().isoformat()})
    if "error" in out:
        return Reply(out["error"], calls)
    at = when(out["period"]) if args else "so far"
    if one:
        row = next((r for r in out["suppliers"] if r["party"] == one.name), None)
        return Reply(f"You paid **{one.name}** **{row['paid']['display']}** {at}.\n{BOOK_NOTE}" if row else f"No payment to **{one.name}** is recorded in your book {at}.", calls)
    if not out["suppliers"] and bank:
        calls.pop()
        return None
    return Reply("\n".join([f"Paid to suppliers {at}: **{out['paid_total']['display']}**", *[f"- {r['party']}: {r['paid']['display']}" for r in out["suppliers"]],
                            "These are from entries saved in your book; bank-statement spending is separate."]), calls)


def _by_person(run, calls, kind: str, items, args, everyone) -> Reply:
    """"Who bought candles?", "who supplies tea?"."""
    lines = []
    for it in items[:3]:
        out = run("get_goods_by_person", {"kind": kind, "item": it.name, **(args or everyone)})
        at = when(out["period"]) if args else "so far"
        verb = "bought" if kind == "sold" else "delivered"
        if not out["rows"]:
            lines.append(f"Nobody {verb} **{it.name}** {at}, as far as your book shows.")
            continue
        lines.append(f"**{it.name}** {at}:")
        lines += [f"- {r['party']} {verb} {r['quantity']} {r['unit']}, last on {date.fromisoformat(r['last']):%d %b %Y}" for r in out["rows"][:10]]
    return Reply("\n".join([*lines, BOOK_NOTE]), calls)


def _bought_by(run, calls, one, args, everyone) -> Reply:
    """"What did Gupta buy last month?": the goods, not only the amount."""
    out = run("get_goods_by_person", {"kind": "sold", "party": one.name, **(args or everyone)})
    money = run("get_sold", {"party": one.name, **(args or everyone)})
    if "error" in out or "error" in money:
        return Reply(out.get("error") or money["error"], calls)
    at = when(out["period"]) if args else "so far"
    if not out["rows"] and not float(money["sales_total"]["value"]):
        return Reply(f"No sale to **{one.name}** is recorded in your book {at}.", calls)
    rows = [f"- {r['item']}: {r['quantity']} {r['unit']}, last on {date.fromisoformat(r['last']):%d %b %Y}" for r in out["rows"][:12]]
    more = [f"- and {len(out['rows']) - 12} more"] if len(out["rows"]) > 12 else []
    back = [f"- Returned by customers: {money['returned_total']['display']}"] if float(money["returned_total"]["value"]) else []
    return Reply("\n".join([f"Sales to **{one.name}** {at}: **{money['sales_total']['display']}**", *rows, *more, *back, BOOK_NOTE]), calls)


def _bought(run, calls, items, one, args) -> Reply:
    lines = []
    for it in items[:3] or [None]:
        out = run("get_goods_received", {**({"item": it.name} if it else {}), **({"party": one.name} if one else {}), **(args or {"start_date": "2000-01-01", "end_date": today().isoformat()})})
        if "error" in out:
            return Reply(out["error"], calls)
        at = when(out["period"]) if args else "so far"
        frm = f" from **{one.name}**" if one else ""
        if not out["received"]:
            lines.append(f"Nothing received{frm} is recorded in your book {at}." if it is None else f"**{it.name}**: none received{frm} {at}.")
            continue
        if it is None and float(out["bills_total"]["value"]):
            lines.append(f"Supplier bills{frm} {at}: **{out['bills_total']['display']}**")
        last = {r["item"]: r["last"] for r in run("get_goods_by_person", {"kind": "received", "party": one.name, **({"item": it.name} if it else {}), **(args or {"start_date": "2000-01-01", "end_date": today().isoformat()})})["rows"]} if one else {}
        for r in out["received"][:12]:
            lines.append(f"- {r['item']}: {r['quantity']} {r['unit']}" + (f", last on {date.fromisoformat(last[r['item']]):%d %b %Y}" if r["item"] in last else "") if it is None
                         else f"**{r['item']}**: {r['quantity']} {r['unit']} received{frm} {at}." + (f" Last on {date.fromisoformat(last[r['item']]):%d %b %Y}." if r["item"] in last else ""))
        if len(out["received"]) > 12:
            lines.append(f"- and {len(out['received']) - 12} more items")
    return Reply("\n".join([*lines, BOOK_NOTE]), calls)


def _sold(run, calls, items, one, args, all_time, shared) -> Reply:
    whole = args or {"start_date": (all_time or today()).isoformat(), "end_date": today().isoformat()}
    lines, to = [], f" to **{one.name}**" if one else ""
    for it in items[:4] or [None]:
        out = run("get_sold", {**({"item": it.name} if it else {}), **({"party": one.name} if one else {}), **whole})
        if "error" in out:
            return Reply(out["error"], calls)
        at = when(out["period"]) if args else "so far"
        if it:
            lines.append(f"**{out['item']}**: " + (f"none sold{to} {at}." if out["quantity_sold"] == "0" else f"{out['quantity_sold']} {out['unit']} sold{to} {at}.")
                         + (f" {out['quantity_returned']} {out['unit']} came back." if out["quantity_returned"] != "0" else ""))
        else:
            lines.append(f"Sales to **{one.name}** {at}: **{out['sales_total']['display']}**")
            if float(out["returned_total"]["value"]):
                lines.append(f"- Returned by customers: {out['returned_total']['display']}")
    return Reply("\n".join([*lines, BOOK_NOTE]), calls)


def _overdue(run, calls, suppliers: bool, rest: str) -> Reply:
    out = run("get_balances", {})
    rows = [r for r in out["unpaid_purchase_bills" if suppliers else "unpaid_sales_invoices"] if r["days_overdue"]]
    if (m := re.search(r"(?:more\s+than|over|older\s+than)\s+(\d+)\s*days?|(\d+)\s*days?\s+(?:overdue|or\s+more)", rest, I)):
        rows = [r for r in rows if r["days_overdue"] > int(m[1] or m[2])]
    if not rows:
        return Reply("You have no overdue supplier bills." if suppliers else "No customer is overdue.", calls)
    from app.engine.summary import inr
    total = inr(sum((Decimal(r["outstanding"]["value"]) for r in rows), Decimal(0)))
    head = f"Overdue to suppliers: **{total}**" if suppliers else f"Overdue from customers: **{total}**"
    return Reply("\n".join([head, *[f"- **{r['party']}**: {r['outstanding']['display']} on {r['invoice']}, due {date.fromisoformat(r['due']):%d %b} · {r['days_overdue']} day{'' if r['days_overdue'] == 1 else 's'} overdue" for r in rows]]), calls)


def _limited(run, calls, rest: str) -> Reply | None:
    """"Who owes me more than 30000", "who owes the most": the same list, cut by a rule that was actually said."""
    suppliers = bool(MY_SUPPLIERS.search(rest))
    nums = reading.numbers_in(re.sub(r"\btop\s+\d+", " ", rest, flags=I))
    over = re.search(r"\b(?:more\s+than|over|above|at\s+least)\b", rest, I)
    under = re.search(r"\b(?:less\s+than|below|under)\b", rest, I)
    most = re.search(r"\b(?:most|biggest|highest)\b", rest, I)
    if (m := re.search(r"\b(?:older|more|over)\s+than\s+(\d+)\s*(days?|weeks?|months?)|\b(?:older|over)\s+(\d+)\s*(days?)", rest, I)):
        limit = int(m[1] or m[3]) * {"d": 1, "w": 7, "m": 30}[(m[2] or m[4])[0].lower()]
        out = run("get_balances", {})
        rows = [r for r in out["unpaid_purchase_bills" if suppliers else "unpaid_sales_invoices"] if (today() - date.fromisoformat(r["date"])).days > limit]
        if not rows:
            return Reply("Nobody matches that in your book.", calls)
        return Reply("\n".join(f"- **{r['party']}**: {r['outstanding']['display']} on {r['invoice']}, due {date.fromisoformat(r['due']):%d %b}" + (f" · {r['days_overdue']} day{'' if r['days_overdue'] == 1 else 's'} overdue" if r["days_overdue"] else "") for r in rows), calls)
    if not ((over or under) and len(nums) == 1 and not re.search(r"\bdays?\b", rest, I)) and not most:
        return None
    from app.engine.summary import inr
    out = run("get_balances", {})
    by: dict[str, Decimal] = {}
    for r in out["unpaid_purchase_bills" if suppliers else "unpaid_sales_invoices"]:
        by[r["party"]] = by.get(r["party"], Decimal(0)) + Decimal(r["outstanding"]["value"])
    rows = sorted(by.items(), key=lambda kv: -kv[1])
    if most:
        rows = rows[:int(n[1]) if (n := re.search(r"\btop\s+(\d{1,2})\b", rest, I)) else 1]
    elif over:
        rows = [r for r in rows if r[1] > nums[0]]
    else:
        rows = [r for r in rows if r[1] < nums[0]]
    if not rows:
        return Reply("Nobody matches that in your book.", calls)
    return Reply("\n".join([f"- **{k}**: {inr(v)}" for k, v in rows]), calls)
