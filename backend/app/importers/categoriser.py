"""Rule-based transaction categoriser for Indian small-business statements.

Rules are checked in order; the first match wins. Each rule names a category,
the direction it applies to (inflow, outflow or any), and keywords matched
against the upper-cased narration. Keep specific rules above general ones
(e.g. "GST on charges" counts as bank charges, not taxes).

Users will later be able to add their own rules (e.g. "ACME TRADERS" ->
"Supplier payments"); those are checked before these defaults.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import Transaction


@dataclass(frozen=True)
class Rule:
    category: str
    direction: str  # "inflow" | "outflow" | "any"
    keywords: tuple[str, ...]

    def matches(self, tx: Transaction) -> bool:
        if self.direction != "any" and tx.direction != self.direction:
            return False
        text = re.sub(r"\b(GOOGLE|AMAZON)[ -]?PAY\b|\bGPAY\b", " ", tx.description.upper())   # how it was paid, not to whom
        return any(re.search(rf"(?<![A-Z]){re.escape(k)}(?![A-Z])", text) for k in self.keywords)


DEFAULT_RULES: list[Rule] = [
    # --- outflows, specific first ---
    Rule("Bank charges", "outflow", ("CHARGES", "CHGS", "CHRG", "SMS ALERT", "AMC",
                                     "MIN BAL", "CONSOLIDATED CHARGES", "DEBIT CARD FEE")),
    Rule("Cash withdrawal", "outflow", ("ATM", "ATW", "NWD", "CASH WDL", "CASH WITHDRAWAL", "SELF")),
    Rule("Taxes & GST", "outflow", ("GST", "GSTN", "TDS", "CBDT", "ADVANCE TAX", "INCOME TAX",
                                    "PROFESSIONAL TAX", "TIN/NSDL", "CHALLAN")),
    Rule("Salaries & wages", "outflow", ("SALARY", "SAL", "PAYROLL", "WAGES", "STIPEND")),
    Rule("Rent", "outflow", ("RENT", "LEASE")),
    Rule("Loan EMI & repayments", "outflow", ("EMI", "LOAN", "BAJAJ FIN", "NACH", "ACH D",
                                              "CREDIT CARD", "CC PAYMENT")),
    Rule("Marketing & ads", "outflow", ("GOOGLE ADS", "GOOGLEADS", "FACEBK", "FACEBOOK", "META ADS",
                                        "META PLATFORMS", "LINKEDIN", "JUSTDIAL", "INSTAGRAM")),
    Rule("Software & subscriptions", "outflow", ("GOOGLE", "AWS", "AMAZON WEB", "MICROSOFT",
                                                 "ZOHO", "NOTION", "ADOBE", "SLACK", "GITHUB",
                                                 "ANTHROPIC", "OPENAI", "CANVA", "SHOPIFY",
                                                 "GODADDY", "HOSTINGER", "TALLY")),
    Rule("Utilities & telecom", "outflow", ("ELECTRICITY", "BESCOM", "MSEDCL", "TATA POWER",
                                            "ADANI ELEC", "TORRENT POWER", "BSES", "AIRTEL",
                                            "JIO", "VODAFONE", "VI ", "BSNL", "BROADBAND",
                                            "ACT FIBERNET", "WATER BILL", "GAS BILL")),
    Rule("Insurance", "outflow", ("INSURANCE", "LIC", "POLICY", "PREMIUM", "HDFC ERGO",
                                  "ICICI LOMBARD", "STAR HEALTH")),
    Rule("Travel & transport", "outflow", ("UBER", "OLA", "RAPIDO", "IRCTC", "MAKEMYTRIP",
                                           "INDIGO", "GOIBIGO", "AIR INDIA", "FASTAG", "PETROL",
                                           "FUEL", "HPCL", "BPCL", "IOCL", "TRAVELS", "TRAVEL AGENCY", "TOURS")),
    Rule("Food & meals", "outflow", ("SWIGGY", "ZOMATO", "RESTAURANT", "CAFE", "BLINKIT", "ZEPTO")),
    Rule("Office & supplies", "outflow", ("AMAZON", "FLIPKART", "STATIONERY", "OFFICE", "DMART")),
    # who a shop buys its goods from: by far its largest cost, so it gets its own line, not "Other"
    Rule("Stock & suppliers", "outflow", ("WHOLESALE", "WHOLESALER", "WHOLESALERS", "DISTRIBUTOR", "DISTRIBUTORS", "TRADERS",
                                          "TRADING CO", "AGENCY", "AGENCIES", "STOCK PURCHASE", "PURCHASE OF STOCK", "MANDI")),
    # --- inflows ---
    Rule("Interest income", "inflow", ("INT.PD", "INT PD", "INTEREST", "INT CR", "INT.CR",
                                       "SB INT", "FD INT")),
    Rule("Refunds & reversals", "inflow", ("REFUND", "REVERSAL", "REV", "CASHBACK", "RETURN")),
    Rule("Loan received", "inflow", ("LOAN DISB", "DISBURSAL", "DISBURSEMENT")),
    Rule("Cash deposit", "inflow", ("CASH DEP", "CASH DEPOSIT", "BY CASH", "CDM")),
]

FALLBACK = {"inflow": "Customer receipts", "outflow": "Other expenses"}


def categorise(tx: Transaction, rules: list[Rule] | None = None) -> str:
    for rule in (rules or []) + DEFAULT_RULES:
        if rule.matches(tx):
            return rule.category
    return FALLBACK[tx.direction]


def categorise_all(txs: list[Transaction], rules: list[Rule] | None = None) -> list[Transaction]:
    for tx in txs:
        tx.category = categorise(tx, rules)
    return txs
