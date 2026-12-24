// How to get a file out of the apps shops already use, for each report the importer reads.
// Steps follow each app's own help pages (Tally, Zoho Books, Vyapar) or its usual menus; menus
// can move between app versions, so every guide ends with what to look for if a step differs.
// App names are shown as text only. These apps are not partners of Cashflow Copilot.

export type GuideTarget = "statement" | "parties" | "items";

export type ExportGuide = {
  app: string;
  report: string;
  target: GuideTarget;
  steps: string[];
  file: string;
};

export const EXPORT_GUIDES: ExportGuide[] = [
  {
    app: "Bank (net banking)",
    report: "Account statement",
    target: "statement",
    steps: [
      "Log in to net banking or the bank's app and open your current or savings account.",
      "Choose Statement (sometimes Account statement or Download statement) and pick the dates.",
      "Download as Excel or CSV if offered; otherwise PDF. If the PDF has a password, open it once and save a copy without one.",
    ],
    file: "Excel, CSV or PDF from the bank. Not a scan or photo, and under 5 MB.",
  },
  {
    app: "PhonePe, Google Pay or Paytm",
    report: "UPI statement",
    target: "statement",
    steps: [
      "Open the app and go to History (Passbook in Paytm).",
      "Look for Download statement or Statement, and pick the dates.",
      "Save the PDF or Excel file it gives you.",
    ],
    file: "The PDF or Excel the app downloads.",
  },
  {
    app: "Khatabook",
    report: "Customer list (who owes what)",
    target: "parties",
    steps: [
      "Open Khatabook and go to the customers list.",
      "Open the report (View report or Reports) for all customers.",
      "Tap Download and choose PDF.",
    ],
    file: "The customer report PDF, with names and balances.",
  },
  {
    app: "Vyapar",
    report: "All Parties, or Stock Summary",
    target: "parties",
    steps: [
      "Open Reports in Vyapar.",
      "Choose All Parties for customers and suppliers, or Stock Summary for items.",
      "Tap the xls (Excel) icon at the top to export.",
    ],
    file: "The .xlsx file. Upload All Parties under Parties, Stock Summary under Stock.",
  },
  {
    app: "myBillBook",
    report: "Party report",
    target: "parties",
    steps: [
      "Open Reports in myBillBook.",
      "Choose the party report that lists every customer and supplier with their balance.",
      "Download it as Excel.",
    ],
    file: "The Excel file with party names and balances.",
  },
  {
    app: "TallyPrime",
    report: "Outstandings, or Stock Summary",
    target: "parties",
    steps: [
      "Open the report: Outstandings (Receivables or Payables) for dues, or Stock Summary for items.",
      "Press Alt+E (Export), then choose Current.",
      "Press C (Configure) and set File Format to Excel (Spreadsheet); note the Folder Path.",
      "Press E (Send). The file is saved in that folder. Your CA can also send it to you.",
    ],
    file: "The .xlsx Tally saves. Outstandings go under Parties, Stock Summary under Stock.",
  },
  {
    app: "Zoho Books",
    report: "Contacts, or Items",
    target: "parties",
    steps: [
      "Open Customers (or Vendors, or Items) in Zoho Books.",
      "Click the More icon (⋯) at the top right and choose Export.",
      "Pick CSV or XLSX and click Export.",
    ],
    file: "The CSV or XLSX. Contacts go under Parties, Items under Stock.",
  },
];

export const GUIDE_FALLBACK =
  "Menus can move between app versions. If a step looks different, look for Reports, then Export or Download, and choose Excel, CSV or PDF.";

export const guidesFor = (target: GuideTarget) =>
  target === "statement"
    ? EXPORT_GUIDES.filter((g) => g.target === "statement")
    : EXPORT_GUIDES.filter((g) => g.target !== "statement");
