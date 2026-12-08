"""HTTP API for the chat UI. Stateless, so it runs on serverless hosts (Vercel).

The browser keeps the statements and chat history and sends them with each
question; the server re-imports them (fast) and answers. Nothing is stored on
the server. Phase 4 adds login and a database.

    uvicorn app.api.main:app --reload      # http://localhost:8000/api/health
"""
from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import config
from app.chat.agent import Provider, answer, make_provider
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as ledger
from app.ledger.sample import SAMPLE_BOOK
from app.overview import build_overview, build_records
from app.store import TransactionStore

MAX_STATEMENT_BYTES = 2 * 1024 * 1024        # per file
MAX_TOTAL_BYTES = 4 * 1024 * 1024            # per request (Vercel caps bodies at 4.5 MB)
MAX_HISTORY = 20
SAMPLE = Path(__file__).resolve().parents[1] / "sample_data" / "sample_statement.csv"


class Statement(BaseModel):
    name: str = Field(max_length=200)
    text: str


class Turn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=8000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    statements: list[Statement] = Field(default_factory=list, max_length=12)
    history: list[Turn] = Field(default_factory=list)
    book: ledger.Book | None = None          # stock, invoices, payments, log (kept in the browser)


class OverviewIn(BaseModel):
    book: ledger.Book | None = None
    statements: list[Statement] = Field(default_factory=list, max_length=12)
    as_of: date | None = None                 # defaults to today (tests pin it)
    min_balance: Decimal | None = None        # the owner's own alert level, if set


class ConfirmIn(BaseModel):
    book: ledger.Book
    pending: ledger.Pending


class ChatOut(BaseModel):
    reply: str
    tool_calls: list[dict[str, Any]]
    provider: str
    mode: str = "ai"          # "free" (answered by free mode), "ai", or "fallback" (AI failed)
    pending: ledger.Pending | None = None    # an entry waiting for the user's Confirm


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _store_from(statements: list[Statement], book: ledger.Book | None = None) -> TransactionStore:
    total = sum(len(s.text) for s in statements)
    if total > MAX_TOTAL_BYTES:
        raise HTTPException(413, "Statements are too large together (4 MB max).")
    store = TransactionStore(book=book)
    for s in statements:
        try:
            store.add_csv_text(s.text, source=s.name)
        except ValueError as exc:
            raise HTTPException(422, f"{s.name}: {exc}") from exc
    return store


def create_app(provider_factory: Callable[[TransactionStore], Provider] | None = None,
               hybrid: bool | None = None) -> FastAPI:
    app = FastAPI(title="Cashflow Copilot API", version="0.2.0",
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    api = APIRouter(prefix="/api")
    factory = provider_factory or make_provider

    def use_hybrid() -> bool:
        return config.hybrid_enabled() if hybrid is None else hybrid

    @api.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "provider": config.provider_settings()["label"], "hybrid": use_hybrid()}

    @api.get("/ai-check")
    def ai_check(model: str = "", models: bool = False, thinking: bool = True,
                 timeout: float = 25) -> dict[str, Any]:
        """Is the configured AI reachable? Reports model and timing, never the key."""
        try:
            provider = factory(TransactionStore())
        except Exception as exc:
            return {"ok": False, "error": repr(exc)[:300]}
        if hasattr(provider, "check"):
            provider.thinking = thinking
            if model:
                provider.strict = True
            return provider.check(model=model[:80], list_models=models, timeout=min(timeout, 55))
        return {"ok": True, "provider": provider.name}

    @api.get("/sample")
    def sample() -> dict[str, str]:
        return {"name": "sample-statement-sep-nov-2026.csv", "text": SAMPLE.read_text()}

    @api.get("/ledger/sample")
    def ledger_sample() -> dict[str, Any]:
        """A synthetic shop's records (stock, customers, suppliers, invoices, payments)."""
        return SAMPLE_BOOK

    @api.post("/ledger/confirm")
    def ledger_confirm(body: ConfirmIn) -> dict[str, Any]:
        """The ONLY way an entry is saved: the user pressed Confirm on a checked summary."""
        try:
            new_book, entry = ledger.commit(body.book, body.pending)
        except ledger.LedgerError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"book": new_book.model_dump(mode="json"), "entry": entry.model_dump(),
                "message": f"Saved as entry {entry.id}: {entry.summary.split(';')[0]}."}

    @api.post("/overview")
    def overview_route(body: OverviewIn) -> dict[str, Any]:
        """Today screen: needs attention, recent entries, cash position. Read only."""
        store = _store_from(body.statements, body.book)
        return build_overview(body.book, store.transactions, body.as_of, body.min_balance)

    @api.post("/records")
    def records_route(body: OverviewIn) -> dict[str, Any]:
        """Records screens: stock, parties and dues, entries log, statements and cash. Read only."""
        store = _store_from(body.statements, body.book)
        return build_records(body.book, store, body.as_of, body.min_balance)

    @api.post("/statements/parse")
    async def parse(file: UploadFile = File(...)) -> dict[str, Any]:
        raw = await file.read()
        if len(raw) > MAX_STATEMENT_BYTES:
            raise HTTPException(413, "File too large (2 MB max).")
        if not (file.filename or "").lower().endswith(".csv"):
            raise HTTPException(415, "Only CSV statements are supported so far.")
        text = _decode(raw)
        store = TransactionStore()
        try:
            result = store.add_csv_text(text, source=file.filename or "statement.csv")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        txs = result.transactions
        return {
            "name": file.filename, "text": text,
            "imported": len(txs), "skipped_rows": result.skipped_rows,
            "warnings": result.warnings, "columns": result.columns,
            "from": txs[0].date.isoformat() if txs else None,
            "to": txs[-1].date.isoformat() if txs else None,
        }

    @api.post("/chat", response_model=ChatOut)
    def chat(body: ChatIn) -> ChatOut:
        store = _store_from(body.statements, body.book)
        history = [t.model_dump() for t in body.history[-MAX_HISTORY:]]
        history.append({"role": "user", "content": body.message})
        if use_hybrid():
            quick_runner = ToolRunner(store)
            quick = RulesProvider(quick_runner).respond_if_confident(history)
            if quick is not None:
                return ChatOut(reply=quick.text, tool_calls=quick.tool_calls, provider="rules",
                               mode="free", pending=quick_runner.pending)
        mode = "ai"
        provider = None
        try:
            provider = factory(store)
            reply = answer(provider, history)
            name = provider.name
            if name == "rules":
                mode = "free"
        except Exception as exc:  # AI misconfigured or its API failed: answer in free mode
            print(f"AI provider failed, using free mode: {exc!r}"[:500])
            provider = RulesProvider(ToolRunner(store))
            reply = provider.respond(history)
            why = ("The AI's usage limit has been reached for now"
                   if "quota" in str(exc).lower() else "The AI service didn't respond")
            reply.text = f"({why}, so this answer comes from free mode.)\n\n" + reply.text
            name = "rules"
            mode = "fallback"
        pending = getattr(getattr(provider, "tools", None), "pending", None)
        return ChatOut(reply=reply.text, tool_calls=reply.tool_calls, provider=name, mode=mode,
                       pending=pending)

    app.include_router(api)
    return app


app = create_app()
