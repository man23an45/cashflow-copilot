"""Cashflow Copilot: Claude for the conversation, tools for every number."""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from app import config
from app.chat.tools import TOOL_SCHEMAS, ToolRunner
from app.store import TransactionStore

SYSTEM_PROMPT = """You are Cashflow Copilot, a friendly assistant that helps Indian small-business \
owners understand their cash flow from their own bank statements.

Today's date is {today}.

Rules you always follow:
1. Every figure you state must come from a tool result in this conversation. Never estimate, \
recall or calculate amounts yourself. If you need a total, a comparison or a period you don't \
have, call a tool. If no tool can give it, say so.
2. Use the "display" strings from tool results for money (Indian format, e.g. ₹1,25,000.00).
3. Say which period your answer covers. If the question is about dates outside the loaded \
data, say what period you do have.
4. If no statements are loaded, ask the user to upload a bank statement CSV.
5. Be brief: lead with the answer in one or two sentences, then at most a few supporting \
bullets. Plain language, no jargon.
6. You explain cash flow; you do not give tax-filing, legal, investment or loan advice. For \
those, give the relevant figures and suggest they check with their CA or advisor.
7. Categories come from automatic rules and can be wrong. If something looks miscategorised, \
say so plainly.
"""


class CashflowCopilot:
    """One conversation. Keeps message history; pass a fake client in tests."""

    def __init__(self, store: TransactionStore, client: Any | None = None,
                 model: str | None = None) -> None:
        self.tools = ToolRunner(store)
        self.model = model or config.MODEL
        self.messages: list[dict[str, Any]] = []
        self.tool_calls: list[dict[str, Any]] = []   # audit trail for the UI and tests
        if client is None:
            import anthropic  # imported lazily so tests need no key
            client = anthropic.Anthropic()
        self.client = client

    def system_prompt(self) -> str:
        return SYSTEM_PROMPT.format(today=date.today().isoformat())

    def ask(self, user_message: str) -> str:
        self.messages.append({"role": "user", "content": user_message})
        for _ in range(config.MAX_TOOL_ROUNDS):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=config.MAX_TOKENS,
                system=self.system_prompt(),
                tools=TOOL_SCHEMAS,
                messages=self.messages,
            )
            content = [_block_to_dict(b) for b in response.content]
            self.messages.append({"role": "assistant", "content": content})
            if response.stop_reason != "tool_use":
                return "".join(b["text"] for b in content if b["type"] == "text").strip()
            results = []
            for block in content:
                if block["type"] != "tool_use":
                    continue
                output = self.tools.run(block["name"], block["input"])
                self.tool_calls.append({"name": block["name"], "input": block["input"],
                                        "output": output})
                results.append({"type": "tool_result", "tool_use_id": block["id"],
                                "content": json.dumps(output, ensure_ascii=False),
                                "is_error": "error" in output})
            self.messages.append({"role": "user", "content": results})
        return "Sorry, I couldn't finish working that out. Could you ask in a simpler way?"


def _block_to_dict(block: Any) -> dict[str, Any]:
    if isinstance(block, dict):
        return block
    if block.type == "text":
        return {"type": "text", "text": block.text}
    if block.type == "tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
    return block.model_dump()
