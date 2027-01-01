# What testing with the demo shop has found

Newest first. `/test` reads this before a run (so it tries something else) and adds to it after.
Status: **fixed** (with a test), **open** (known, not fixed), **by choice** (left as it is, with the reason).

## Totals in the live shop "demo shop 1"

These are the totals after the last day typed into the live shop. They move with each day in `days/`;
`rehearse.py` prints what they must be. A day's `"live"` field says whether it was typed in: `no`, `partly`, `yes`.

| | |
|---|---|
| Entries | 83 messages plus 2 imports |
| To collect | ₹1,20,653.25 |
| To pay suppliers | ₹89,717.60 |
| Bank balance (statement to 31 Dec 2026) | ₹2,46,130.60 |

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
