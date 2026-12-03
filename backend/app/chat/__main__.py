"""Chat with Cashflow Copilot in the terminal.

    python -m app.chat path/to/statement.csv [more.csv ...]

Needs ANTHROPIC_API_KEY in the project's .env file.
"""
from __future__ import annotations

import os
import sys

from app.chat.agent import CashflowCopilot
from app.store import TransactionStore


def main(paths: list[str]) -> int:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        from app import config  # noqa: F401  (loads .env)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Add ANTHROPIC_API_KEY to the .env file in the project folder first.")
        return 1
    store = TransactionStore()
    for p in paths:
        r = store.add_csv(p)
        print(f"Loaded {len(r.transactions)} transactions from {p}")
        for w in r.warnings:
            print(f"  warning: {w}")
    bot = CashflowCopilot(store)
    print("Ask about your cash flow (Ctrl+C to quit).\n")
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
