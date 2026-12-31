"""Everyday shopkeeper Hinglish (Notion #23): 65 messages written from how kirana owners
talk about udhaar, jama, baaki, hisaab, vasooli, galla/rokad and maal, with fillers like
"bhai"/"ji", spellings like "dia", and amounts like "2k" or "1.5 lakh". Each must give the
same result as the plain-English version. Plans and future promises never become entries."""
import pytest

from tests.test_hinglish import test_hinglish as check

EVERYDAY = [
 # jama / payment received (udhaar coming back)
 ("Sharma ka 5000 jama karo", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "5000.00"})),
 ("Gupta Kirana se 3000 jama hue", ("slip", "payment_in", {"party": "Gupta Kirana", "amount": "3000.00"})),
 ("Reddy bhai ka 10000 aaya phonepe pe", ("slip", "payment_in", {"party": "Reddy Supermart", "amount": "10000.00"})),
 ("Sharma ji ne 2500 de diye cash me", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "2500.00"})),
 ("Gupta ka payment aa gaya 4000", ("slip", "payment_in", {"party": "Gupta Kirana", "amount": "4000.00"})),
 ("Sharma se 6000 ki vasooli hui", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "6000.00"})),
 ("Reddy Supermart ne 15000 ka cheque diya", ("slip", "payment_in", {"party": "Reddy Supermart", "amount": "15000.00"})),
 ("sharma ne 1500 dia", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "1500.00"})),
 ("Gupta ne 2k bheje gpay se", ("slip", "payment_in", {"party": "Gupta Kirana", "amount": "2000.00"})),
 # udhaar given (goods on credit)
 ("Sharma ko 2 bori cheeni udhaar di 2100 wali", ("slip", "sell_goods", {"party": "Sharma Stores", "qty": "2"})),
 ("Gupta Kirana ko 4 peti chai bheji 3200 rate", ("slip", "sell_goods", {"party": "Gupta Kirana", "qty": "4"})),
 ("Reddy ko 3 bag atta diya udhar pe", ("slip", "sell_goods", {"party": "Reddy Supermart", "qty": "3"})),
 ("Sharma Stores ko 2 dabba tel bheja 2300 ke bhav se", ("slip", "sell_goods", {"party": "Sharma Stores", "rate": "2300.00"})),
 # maal aaya
 ("Patel Traders se maal aaya 15 carton basmati", ("slip", "receive_goods", {"sku": "RICE-BAS", "qty": "15"})),
 ("Mehta Agro se 8 dabbe tel aaye 1950 ke", ("slip", "receive_goods", {"sku": "OIL-SUN", "qty": "8"})),
 ("Shree Sugar Co se 25 bori cheeni aayi", ("slip", "receive_goods", {"sku": "SUGAR", "qty": "25"})),
 ("Assam Tea Traders se 6 peti chai aayi", ("slip", "receive_goods", {"sku": "TEA", "qty": "6"})),
 ("Patel se 10 katta dal aaya", ("slip", "receive_goods", {"sku": "DAL-TOOR", "qty": "10"})),
 # supplier payments
 ("Patel Traders ka hisaab 8000 de diya", ("slip", "payment_out", {"party": "Patel Traders", "amount": "8000.00"})),
 ("Patel bhai ko 5000 ka payment kiya", ("slip", "payment_out", {"party": "Patel Traders", "amount": "5000.00"})),
 ("Patel Traders ko NEFT kiya 20000", ("slip", "payment_out", {"party": "Patel Traders", "amount": "20000.00"})),
 # counter sales / galla
 ("aaj galla 11200 ka hua", ("slip", "cash_sale", {"amount": "11200.00"})),
 ("aaj ka rokad 9000", ("slip", "cash_sale", {"amount": "9000.00", "method": "cash"})),
 ("aaj nakad bikri 7500 hui", ("slip", "cash_sale", {"amount": "7500.00", "method": "cash"})),
 ("aaj counter pe 14000 ka dhanda hua", ("slip", "cash_sale", {"amount": "14000.00"})),
 ("aaj 6000 ka scan aaya QR pe", ("slip", "cash_sale", {"amount": "6000.00", "method": "upi"})),
 ("kal 8200 ki sale hui thi", ("slip", "cash_sale", {"amount": "8200.00"})),
 ("aaj ki sale 10500 rahi", ("slip", "cash_sale", {"amount": "10500.00"})),
 # kharcha
 ("light bill 2300 bhar diya", ("slip", "expense", {"amount": "2300.00", "category": "Electricity & utilities"})),
 ("dukaan ka kiraya 18000 gaya", ("slip", "expense", {"amount": "18000.00", "category": "Rent"})),
 ("ladke ki salary 8000 di", ("slip", "expense", {"amount": "8000.00", "category": "Salaries & wages"})),
 ("chai nashta 150 ka kharcha", ("slip", "expense", {"amount": "150.00", "category": "Tea, food & staff"})),
 ("auto wale ko 300 diye maal lane ke", ("slip", "expense", {"amount": "300.00", "category": "Transport & delivery"})),
 ("thaili aur packing 450 ki li", ("slip", "expense", {"amount": "450.00"})),
 ("mobile recharge 299 kiya", ("slip", "expense", {"amount": "299.00"})),
 # stock questions
 ("cheeni kitni bachi hai", ("answer", "14 bags")),
 ("sugar ka stock kitna hai bhai", ("answer", "14 bags")),
 ("chawal kitna pada hai", ("answer", "32 cartons")),
 ("tel ke kitne dabbe hain", ("answer", "13 tins")),
 ("kya kya mangwana hai", ("answer", "below the reorder level")),
 ("kaunsa saman khatam hone wala hai", ("answer", "below the reorder level")),
 # dues / hisaab questions
 ("udhaar kitna baaki hai", ("answer", "₹95,500.00")),
 ("market me kitna paisa fasa hai", ("answer", "₹95,500.00")),
 ("kiska kitna baaki hai", ("answer", "₹95,500.00")),
 ("Sharma ka hisaab batao", ("answer", "₹36,000.00")),
 ("Sharma pe kitna udhaar hai", ("answer", "₹36,000.00")),
 ("supplier ka kitna dena baaki hai", ("answer", "₹34,000.00")),
 ("kisko kisko paisa dena hai", ("answer", "₹34,000.00")),
 ("vasooli kisse karni hai", ("answer", "Follow up")),
 ("Sharma ko yaad dila do paise ke liye", ("answer", "Namaste Sharma Stores")),
 ("Gupta ko whatsapp pe reminder bhej do", ("answer", "Namaste Gupta Kirana")),
 # new people / old dues
 ("Suresh bhai se 4500 purane lene hain", ("slip", "opening_due", {"party": "Suresh", "kind": "customer"})),
 ("naya grahak Anil 9812345678", ("slip", "add_party", {"name": "Anil", "kind": "customer"})),
 ("nayi party Balaji Traders supplier hai", ("slip", "add_party", {"kind": "supplier"})),
 # plans and what-ifs: never a slip
 ("agar Gupta paisa na de to kya hoga", ("none",)),
 ("socha hai 30 bori cheeni mangwa loon", ("none",)),
 ("kya Patel ko abhi payment karna chahiye", ("none",)),
 ("agle mahine 40000 ka maal le sakta hoon kya", ("none",)),
 ("Diwali pe 50 bag atta mangau kya", ("none",)),
 # out of scope / advice
 ("share market me paisa lagaun kya", ("answer", "outside what I can help with")),
 ("GST return kab bharna hai", ("answer", "CA")),
 ("income tax kitna banega", ("answer", "CA")),
 # greetings
 ("ram ram bhai", ("answer", "")),
 ("haan bhai kaise ho", ("answer", "")),
 ("shukriya", ("answer", "")),
]

GUARDS = [
    ("Patel ko 5000 ka payment karna hai", ("none",)),
    ("kal Sharma 5000 dega", ("none",)),
    ("Sharma 5000 dene wala hai", ("none",)),
    ("Reddy ka payment kab aayega", ("none",)),
    ("Sharma ji ne 2k diye", ("slip", "payment_in", {"party": "Sharma Stores", "amount": "2000.00"})),
    ("Patel Traders ko 0.3 lakh de diye", ("slip", "payment_out", {"party": "Patel Traders", "amount": "30000.00"})),
    ("Gupta pe kitna baaki", ("answer", "₹32,500.00")),
]


def test_at_least_60_everyday():
    assert len(EVERYDAY) >= 60


@pytest.mark.parametrize("q, exp", EVERYDAY + GUARDS, ids=[c[0][:40] for c in EVERYDAY + GUARDS])
def test_everyday(q, exp):
    check(q, exp)


import pytest as _pytest
from app.chat.hinglish import normalise as _norm

@_pytest.mark.parametrize("msg,want", [
    ("aaj kis se paise lene hain", "Who should I follow up with today?"),
    ("Aaj kisse paise lene hai?", "Who should I follow up with today?"),
    ("aaj kiske paise aane hain", "Who should I follow up with today?"),
    ("kis se paise lene hain", "Who owes me money?"),
    ("kiska paisa baaki hai", "Who owes me money?"),
    ("kis se paisa lena hai", "Who owes me money?"),
])
def test_who_to_collect_from_everyday(msg, want):
    assert _norm(msg) == want
