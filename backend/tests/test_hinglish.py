"""Hinglish understanding (Notion #37): 65+ real-style phrasings, each with the
result it must give. Questions and plans in Hindi never become entries."""
import pytest

from app.chat.hinglish import normalise
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger.sample import sample_book
from app.store import TransactionStore

# (message, expected): expected is ("slip", action, {data subset}) or ("answer", substring) or ("none",) = no slip
CASES = [
 # stock questions
 ("kitna sugar bacha hai", ("answer", "14 bags")),
 ("sugar kitna hai stock me", ("answer", "14 bags")),
 ("basmati kitne cartons bache hain", ("answer", "32 cartons")),
 ("tel kitna bacha hai", ("answer", "13 tins")),
 ("kya kya khatam ho raha hai", ("answer", "below the reorder level")),
 ("kaunsa maal kam hai", ("answer", "below the reorder level")),
 ("stock kam kis cheez ka hai", ("answer", "below the reorder level")),
 # goods received
 ("Patel Traders se 20 cartons basmati aaya", ("slip", "receive_goods", {"sku": "RICE-BAS", "qty": "20"})),
 ("Mehta Agro se 10 tin tel aaye", ("slip", "receive_goods", {"qty": "10"})),
 ("20 bag sugar aaya Shree Sugar Co se", ("slip", "receive_goods", {"sku": "SUGAR", "qty": "20"})),
 ("Shree Sugar Co se 20 bags sugar mila 1800 ke rate se", ("slip", "receive_goods", {"qty": "20", "rate": "1800.00"})),
 # sales on credit
 ("Sharma Stores ko 5 tin tel bech diya 2300 ke rate pe", ("slip", "sell_goods", {"party": "Sharma Stores", "rate": "2300.00"})),
 ("Gupta Kirana ko 3 bag sugar diya udhaar pe 2100 rate", ("slip", "sell_goods", {"party": "Gupta Kirana", "rate": "2100.00"})),
 ("Reddy Supermart ko 2 cartons basmati bheja", ("slip", "sell_goods", {"party": "Reddy Supermart", "qty": "2"})),
 # counter sales
 ("aaj 8500 ki bikri hui UPI se", ("slip", "cash_sale", {"amount": "8500.00", "method": "upi"})),
 ("aaj ki bikri 12000 cash", ("slip", "cash_sale", {"amount": "12000.00", "method": "cash"})),
 ("aaj ki bikri 9800 thi, 3000 UPI se", ("slip", "cash_sale", {"amount": "9800.00"})),
 ("kal ki bikri 7000", ("slip", "cash_sale", {"amount": "7000.00"})),
 ("galla me 6500 aaye aaj", ("slip", "cash_sale", {"amount": "6500.00"})),
 ("2 bag sugar becha 2100 ke rate se cash me", ("slip", "cash_sale", {"sku": "SUGAR", "amount": "4200.00", "method": "cash"})),
 ("ek bag sugar 2100 me becha gpay pe", ("slip", "cash_sale", {"sku": "SUGAR", "amount": "2100.00", "method": "upi"})),
 # payments in
 ("Sharma ne 5000 diye", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "5000.00"})),
 ("Sharma Stores ne ₹5,000 de diye", ("slip", "payment_in", {"party": "Sharma Stores"})),
 ("Gupta Kirana se 10000 mile", ("slip", "payment_in", {"party": "Gupta Kirana", "amount": "10000.00"})),
 ("Reddy ka 27000 aa gaya", ("slip", "payment_in", {"party": "Reddy Supermart", "amount": "27000.00"})),
 ("Gupta ne 2000 bheje UPI pe", ("slip", "payment_in", {"party": "Gupta Kirana", "amount": "2000.00"})),
 # payments out
 ("Patel Traders ko 12000 de diye", ("slip", "payment_out", {"party": "Patel Traders", "amount": "12000.00"})),
 ("Patel ko 10000 bheje", ("slip", "payment_out", {"party": "Patel Traders", "amount": "10000.00"})),
 ("Patel Traders ka 5000 chuka diya", ("slip", "payment_out", {"party": "Patel Traders", "amount": "5000.00"})),
 ("Mehta Agro ka 5000 chuka diya", ("answer", "no unpaid bills")),
 ("Shree Sugar Co ko 3000 transfer kiye", ("answer", "no unpaid bills")),
 # expenses
 ("bijli ka bill 2000 bhara", ("slip", "expense", {"amount": "2000.00", "category": "Electricity & utilities"})),
 ("Rent 15000 diya", ("slip", "expense", {"amount": "15000.00", "category": "Rent"})),
 ("kiraya 15000 de diya", ("slip", "expense", {"category": "Rent"})),
 ("helper ki tankhwah 9000 di", ("slip", "expense", {"category": "Salaries & wages", "amount": "9000.00"})),
 ("chai pani 200 kharcha", ("slip", "expense", {"category": "Tea, food & staff", "amount": "200.00"})),
 ("tempo bhada 1200 UPI se diya", ("slip", "expense", {"category": "Transport & delivery", "method": None})),
 ("500 ka petrol dalwaya", ("slip", "expense", {"category": "Transport & delivery", "amount": "500.00"})),
 # dues and follow-ups
 ("kisne paise dene hain", ("answer", "₹95,500.00")),
 ("mujhe kitna lena hai", ("answer", "₹95,500.00")),
 ("kis kis se paise lene hain", ("answer", "₹95,500.00")),
 ("Sharma ka kitna baki hai", ("answer", "₹36,000.00")),
 ("mujhe kitna dena hai suppliers ko", ("answer", "₹34,000.00")),
 ("aaj kisko yaad dilana hai", ("answer", "Follow up")),
 ("kisko phone karna hai paise ke liye", ("answer", "Follow up")),
 ("Reddy ko reminder bhejo", ("answer", "Namaste Reddy Supermart")),
 # sales / expenses questions (empty book today)
 ("aaj kitna becha", ("answer", "Nothing recorded today")),
 ("aaj ki bikri kitni hui", ("answer", "Nothing recorded today")),
 # old dues / new parties
 ("Ramesh se 8000 lene hain", ("slip", "opening_due", {"party": "Ramesh", "kind": "customer"})),
 ("Patel Traders ka 12000 dena hai", ("slip", "opening_due", {"party": "Patel Traders", "kind": "supplier"})),
 ("Ramesh ka purana 8000 baki hai", ("slip", "opening_due", {"party": "Ramesh", "amount": "8000.00"})),
 ("naya customer Ramesh Kumar 98765 43210", ("slip", "add_party", {"name": "Ramesh Kumar", "kind": "customer"})),
 ("naya supplier Shree Ganesh Traders", ("slip", "add_party", {"kind": "supplier"})),
 ("naya item Surf Excel 24 packets hai", ("slip", "add_item", {"name": "Surf Excel", "unit": "packets"})),
 # corrections need an entry first; checked separately
 # hypotheticals and questions: never a slip
 ("agar Sharma 5000 de de to kya hoga", ("none",)),
 ("kya main 20 bag sugar mangwa sakta hoon", ("none",)),
 ("Patel ko 12000 de doon kya", ("none",)),
 ("50000 ka kharcha kar sakta hoon kya agle hafte", ("none",)),
 ("agar Reddy 15 din late de to", ("none",)),
 ("sugar mangwaun ya nahi", ("none",)),
 ("kya mujhe loan lena chahiye", ("answer", "outside what I can help with")),
 # out of scope
 ("cricket ka score kya hai", ("answer", "outside what I can help with")),
 ("GST kitna lagega is pe", ("answer", "CA")),
 # greetings / help
 ("namaste", ("answer", "")),
 ("kya kya kar sakte ho", ("answer", "")),
]



def ask(q):
    runner = ToolRunner(TransactionStore(book=sample_book()))
    reply = RulesProvider(runner).respond([{"role": "user", "content": q}])
    return reply, runner.pending


def test_at_least_60_phrasings():
    assert len(CASES) >= 60


@pytest.mark.parametrize("q, exp", CASES, ids=[c[0][:40] for c in CASES])
def test_hinglish(q, exp):
    r, p = ask(q)
    if exp[0] == "slip":
        assert p is not None and p.action == exp[1], (q, normalise(q), r.text[:120])
        for k, v in exp[2].items():
            if v is not None:
                assert str(p.data.get(k)) == v, (q, k, p.data)
    elif exp[0] == "answer":
        assert p is None and exp[1] in r.text, (q, normalise(q), r.text[:160])
    else:
        assert p is None, (q, normalise(q), p and p.action)


ENGLISH = ["Received 20 bags of sugar from Shree Sugar Co at ₹1,800 each", "Paid Patel Traders ₹12,000",
           "Who owes me money?", "Sold 5 tins of oil to Sharma Stores for ₹2,300 each",
           "Can I afford to spend ₹50,000 next week?", "How much did I sell today?", "Add customer Ramesh Kumar",
           "Paid ₹2,000 electricity bill", "What if Bluewave pays 15 days late?", "undo the last entry"]


@pytest.mark.parametrize("q", ENGLISH)
def test_english_passes_through_unchanged(q):
    assert normalise(q) == q


def test_yesterday_and_today():
    _, p = ask("kal ki bikri 7000")
    from datetime import date, timedelta
    assert p.data["date"] == (date.today() - timedelta(days=1)).isoformat()
    _, p = ask("aaj ki bikri 12000 cash")
    assert p.data["date"] == date.today().isoformat()


# Voice input in Hindi arrives in Devanagari (#41)
@pytest.mark.parametrize("q, exp", [
    ("शर्मा ने 5000 दिए", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "5000.00"})),
    ("कितना चीनी बचा है", ("answer", "14 bags")),
    ("पटेल ट्रेडर्स से 20 बोरी चीनी आया", ("slip", "receive_goods", {"party": "Patel Traders", "qty": "20"})),
    ("आज की बिक्री 8500 यूपीआई से", ("slip", "cash_sale", {"amount": "8500.00", "method": "upi"})),
    ("बिजली का बिल 2000 भरा", ("slip", "expense", {"category": "Electricity & utilities"})),
    ("किसने पैसे देने हैं", ("answer", "₹95,500.00")),
    ("Sharma ne ५००० diye", ("slip", "payment_in", {"amount": "5000.00"})),
    ("अगर शर्मा 5000 दे दे तो क्या होगा", ("none",)),
])
def test_devanagari_voice(q, exp):
    test_hinglish(q, exp)
