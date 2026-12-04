"""Chat with Cashflow Copilot in the terminal.

    python -m app.chat [statement.csv ...]     # no files = built-in sample data

Uses the provider chosen in .env (LLM_PROVIDER); free rules mode by default.
"""
from __future__ import annotations

import sys
from pathlib import Path

from app import config
from app.chat.agent import CashflowCopilot
from app.store import TransactionStore

SAMPLE = Path(__file__).resolve().parents[1] / "sample_data" / "sample_statement.csv"


def main(paths: list[str]) -> int:
    store = TransactionStore()
    for p in paths or [str(SAMPLE)]:
        r = store.add_csv(p)
        print(f"Loaded {len(r.transactions)} transactions from {Path(p).name}")
        for w in r.warnings:
            print(f"  warning: {w}")
    bot = CashflowCopilot(store)
    print(f"Answering with: {config.provider_settings()['label']}. Ctrl+C to quit.\n")
    try:
        while True:
            q = input("you › ").strip()
            if q:
                print(f"\ncopilot › {bot.ask(q)}\n")
    except (KeyboardInterrupt, EOFError):
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
