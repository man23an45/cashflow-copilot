# Demo general store

A made-up kirana/general store used to test Cashflow Copilot. No real person, shop or bank is in it.

| File | What it is |
|---|---|
| `items.csv` | 72 items with opening stock on 1 Dec 2026, reorder levels and pack sizes. Names on purpose like a real shop's: numbers ("Notebook 200 pages"), brackets, two kinds of sugar and dal, Hindi letters, decimals, zero stock, no reorder level |
| `people.csv` | 24 customers and 9 suppliers with old dues. Two Rameshes, two Sharmas, "Gupta & Sons" and "Gupta Tea Stall", "Flat 302", "D'Souza Bakery", dues with paise, people who owe nothing. No phone numbers, so no reminder can reach a stranger |
| `messy-items.csv` | A stock report with the mistakes real exports have: no unit, negative stock, words for numbers, a repeat, a total row |
| `bank-statement.csv` | Three months of a made-up bank account |
| `entries.json` | 103 messages in English and Hinglish with the exact result each must give, including the ones that must be refused |
| `prices.csv` | Rough cost and selling prices (the app doesn't keep prices) |
| `rehearse.py` | Plays everything through the app in memory and compares stock and dues with its own count |
| `simulate_day.py` | Makes up the next trading day at random, from the stock and dues the shop really has: one of 12 kinds of day (quiet, rain, festival rush, everything goes wrong…), what happens, in what order, to whom, how much, and which of about 150 ways of saying it. It stays away from the kind of day, wording, people and goods of the last few days, so days don't repeat |
| `days/` | One file for each made-up day, kept for ever. `rehearse.py` replays them all, so every day becomes a test |
| `live_driver.js` | Types a day into the live Chat through the app's own screen, confirming only the slips that are right |
| `ui_check.py` | Opens the app with the full shop on a phone and a desktop size and checks the busy screens (run `rehearse.py --save` first) |
| `FINDINGS.md` | What each test run found, and the totals the live demo shop must keep |

`python demo/general-store/rehearse.py` must end with "Everything matches." It also runs with the backend tests.

Sources (Dec 2026): item list and stock mix from Petpooja's kirana guide; staple prices from the Department of Consumer Affairs' daily averages; other prices are rough guesses.
