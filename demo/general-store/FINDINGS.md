# What testing with the demo shop has found

Newest first. `/test` reads this before a run (so it tries something else) and adds to it after.
Status: **fixed** (with a test), **open** (known, not fixed), **by choice** (left as it is, with the reason).

## Totals in the live shop "demo shop 1"

These are the totals after the last day typed into the live shop. They move with each day in `days/`;
`rehearse.py` prints what they must be. A day's `"live"` field says whether it was typed in: `no`, `partly`, `yes`.

| | |
|---|---|
| Entries | 97 messages plus 2 imports (E0104 is the last, of 2 Jan 2027) |
| To collect | ₹1,20,653.25 |
| To pay suppliers | ₹97,439.60 |
| Bank balance (statement to 31 Dec 2026) | ₹2,46,130.60 |

## Daily run: 2 Jan 2027, evening

Logged 2 Jan 2027, a delivery-vans day: 14 entries (E0091 to E0104) and 4 messages that were rightly refused. Sales ₹7,061.00 (cash ₹3,913, UPI ₹3,148),
no expenses, nothing collected, ₹2,550 paid to suppliers, ₹10,272 of goods bought. All 111 stock and dues lines, Today, Insights, Records and Chat
matched the separate count. Tried: part payments, cheques, waived dues, weights in words, goods said before the person, things dropped, and 34
made-up days played in a copy. 4,437 older messages were compared before and after the fixes: only 2 replies changed, both for the better.

| What | Status |
|---|---|
| "bikri 2000 gir gayi" and "Sales went up 43%" offered to save a sale of that amount | fixed: says it isn't a sale |
| "Naya item Dates 500 g" was refused as harmful: the fruit was taken for changing the date on a packet | fixed |
| "light bill 2418 bhara" and "paid water bill 300" looked for a supplier called "light" or "water" | fixed |
| "… ko 5000 ka cheque diya" to a supplier was answered with how to record goods | fixed |
| "sava kilo", "paun kilo" weren't read as 1.25 and 0.75 | fixed |
| "1.5 kg sooji Meena ko udhaar 48 wala", "Meena ko udhaar diya 2 kg sooji 48 wala", "Sold six toothbrush …", "gir gaya", "gir ke toot gaya" weren't understood | fixed |
| "… ka 235 maaf kar diya" was answered "You said this hasn't happened" | fixed: says it can't write off a due |
| Writing off a due or giving a discount when a customer settles | open: needs the owner's decision |
| Cash lent to a customer ("Imran Bhai ko 500 cash udhaar diya") can't be recorded; nothing wrong is saved | open: needs the owner's decision |
| Not understood yet, nothing wrong is saved: part payment in the same message as the sale, "aaj cash mein 4300 aaya", "Paid 150 for newspaper", "Maaf karna, Meena ne 200 diye", "10 rupaye wale chips 5 packet beche" | open |

## Fabric shop files tried: 2 Jan 2027

A stock report of 30 fabrics and a month's sales file were added to the live shop on purpose, so Stock there lists 104 items
and Cash has a second file. The general store's own stock, dues and low items above haven't changed.

| What | Status |
|---|---|
| 200 cm counted as 200 metres; thaan, gaj and yards counted as metres; "sold 4m chiffon 700" read as ₹700 a metre | fixed: converts cm, asks for the rest |
| A shop's own sales file was added to the bank money, doubling totals and the forecast | fixed: kept apart, can be asked about |
| A stock report's opening stock was used instead of closing; cost, price, supplier and rack were dropped | fixed (the details need migration 0014) |
| Unreadable and repeated rows weren't named, and repeats counted twice | fixed |
| "7 metre becha 644 mein" asked each or total; purchases already paid failed in English | fixed: 113 of 113 sales, 24 of 24 purchases, both languages |
| No way to record a customer's advance, or the owner's own money put in | fixed (own money needs migration 0014) |
| Codes, "half metre", jorjet and shifon not understood | fixed |
| Biggest expense, refunds, UPI only, stock value, prices, reorder level, supplier, rack answered wrongly or not at all | fixed |
| Two items sharing one price ("2 metre satin aur 3 metre net 905") | by choice: asks for one at a time, the split isn't known |
| Comparing two halves of a month | open |

## Daily run: 1 Jan 2027, evening

No trading day to log (the first is 2 Jan). Live totals, bank balance, low stock, Today, Insights, Records and Chat read and compared with the
separate count: all matched. Tried: cash in the till, paying everything off, bounced cheques, the khata in everyday words, Hindi letters, half
quantities, and 40 made-up days played in a copy.

| What | Status |
|---|---|
| No entry for "Hing (हींग) 10 g" was understood when typed with its full name: the Hindi letters in the name were respelled and its 10 was read as money | fixed |
| "opening cash in galla 2000" and "galla mein 8450 bacha hai" offered to save a sale of that amount | fixed: says it isn't a sale |
| In Hindi letters, "महीना" (month) was read as the customer Meena, and "पूरा" (whole) as Priya; "वाला" and "सफाई" weren't known | fixed |
| `simulate_day.py` stopped with an error when two or more days had to be made at once, so a missed day would not have been caught up | fixed |
| "Meena ke khate mein 2 kg maida likh do 45 wala", "Put … on Flat 302's account", "… came from … at …", "keede lag gaye", "Paid 250 for cleaning", "jhadu pocha 120 ka liya" weren't understood | fixed |
| "Arjun Auto ne poora hisaab clear kar diya" got a general reply | fixed: shows what the book says is due and asks for the amount |
| "cheque bounce ho gaya" was answered "You said this hasn't happened" | fixed: says to cancel the saved payment |
| "1 days overdue" | fixed |
| "1 dozen Ball pen" asks how many pieces, as the price could be for a dozen or for one | by choice |
| "If Meena pays 1000 how much will she owe?" shows what she owes now, not the amount after | by choice |
| "Sold six toothbrush …" (no unit) and "gir gaya" weren't understood | fixed 2 Jan |
| Not understood yet, nothing wrong is saved: "aaj cash mein 4300 aaya", "Paid 150 for newspaper", "sold … for 100, he paid 60 and rest on credit" | open |

## 1 Jan 2027, building the daily simulation (made-up days played in memory only)

| What | Status |
|---|---|
| "Sold 3.5 kg of Poha to Flat 105" was refused because a customer is called "Poha Point" | fixed |
| A new customer "Yusuf ji" was saved as "Yusuf", and his next udhaar was offered to "Yusuf Salon" | fixed |
| "Flat 302 paid 10 and sold 1 pack at 10" dropped the payment without saying so, because both figures were 10 | fixed |
| 14 everyday ways of saying things weren't understood: "ne 150 gpay kiya", "bika 61 wala", "le gaya udhaar pe", "kharida", "bheja", "delivered", "Received 2235 from … in cash", "rupaye cash diye", "chuhe kha gaye", "badalwaya" and others | fixed |
| New item names were cut or changed: "Tissue roll" to "Tissue", "Aluminium foil 9 m" to "Aluminium foil", "Rock salt" to "Rock Salt", "500 ml" to "500 Ml" | fixed |
| "Not enough stock" was half in English in Hinglish replies | fixed |

## Run 1: 1 Jan 2027, setting the shop up

| What | Status |
|---|---|
| Numbers inside names ("Milk 500 ml", "Notebook 200 pages", "Flat 302") were read as amounts; 27 of 93 messages failed | fixed |
| Questions about a day or month ("How much did I sell in December?") were answered for today | fixed |
| "sales in the last 30 days" offered to save a ₹30 sale | fixed |
| "How much sugar did I sell" answered with stock; "how much did I sell to Khan Caterers" with the whole bank account | fixed |
| The app's own questions ("Who took it on credit?", "That date doesn't exist") were hidden behind "I didn't get that" | fixed |
| Tap lines offered an amount the customer didn't owe, and goods with no item | fixed |
| "Imran Bhai ko 500 g jeera udhaar" (no verb) wasn't understood | fixed |
| No search on Stock (74 items) and Parties (35 names) | fixed |
| Size shown twice, "Camphor 50 g (50 g)"; "sold to —" for counter sales; import slip split wrongly | fixed |
| Payments to wholesalers and distributors were "Other expenses" in the bank statement | fixed |
| First load after a deploy hung about 20 seconds, once; cause not proven. Database connections now give up after 5 seconds and try once more | open: watch it |
| Signed in: New chat or Remove statements, then closing the app within about 10 seconds, brings them back | fixed 1 Jan: sent as the app closes, and finished at the next opening if there was no signal |
| Import slips leave the chat after a reload (the entries themselves are saved) | fixed 1 Jan: kept with the shop's chat |
| "Sold 20 bags in December?" is answered with the bank summary for December | fixed 1 Jan |
| "What sells most?" isn't understood in Chat (Insights has it) | fixed 1 Jan |
| Bank names in small capitals: "City Fmcg Distributors", "Term Loan Emi" | fixed 1 Jan |
