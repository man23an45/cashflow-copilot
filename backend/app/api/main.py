"""HTTP API for the chat UI.

    uvicorn app.api.main:app --reload

Sessions live in memory for now (one store + conversation per session id).
Phase 4 adds login and a database.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.chat.agent import CashflowCopilot
from app.store import TransactionStore

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


@dataclass
class Session:
    store: TransactionStore = field(default_factory=TransactionStore)
    bot: CashflowCopilot | None = None


class ChatIn(BaseModel):
    session_id: str
    message: str


class ChatOut(BaseModel):
    reply: str
    tool_calls: list[dict[str, Any]]


def create_app(client_factory: Callable[[], Any] | None = None) -> FastAPI:
    app = FastAPI(title="Cashflow Copilot API", version="0.1.0")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"],
                       allow_methods=["*"], allow_headers=["*"])
    sessions: dict[str, Session] = {}

    def get(session_id: str) -> Session:
        if session_id not in sessions:
            raise HTTPException(404, "Unknown session; create one with POST /sessions.")
        return sessions[session_id]

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/sessions")
    def new_session() -> dict[str, str]:
        sid = uuid.uuid4().hex
        sessions[sid] = Session()
        return {"session_id": sid}

    @app.post("/sessions/{session_id}/statements")
    async def upload(session_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
        s = get(session_id)
        raw = await file.read()
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File too large (5 MB max).")
        if not (file.filename or "").lower().endswith(".csv"):
            raise HTTPException(415, "Only CSV statements are supported so far.")
        text = next((raw.decode(enc) for enc in ("utf-8-sig", "cp1252", "latin-1")
                     if _decodes(raw, enc)), "")
        try:
            result = s.store.add_csv_text(text, source=file.filename or "upload.csv")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"imported": len(result.transactions), "skipped_rows": result.skipped_rows,
                "warnings": result.warnings, "columns": result.columns,
                "total_loaded": len(s.store.transactions)}

    @app.post("/chat", response_model=ChatOut)
    def chat(body: ChatIn) -> ChatOut:
        s = get(body.session_id)
        if s.bot is None:
            s.bot = CashflowCopilot(s.store, client=client_factory() if client_factory else None)
        before = len(s.bot.tool_calls)
        reply = s.bot.ask(body.message)
        return ChatOut(reply=reply, tool_calls=s.bot.tool_calls[before:])

    return app


def _decodes(raw: bytes, enc: str) -> bool:
    try:
        raw.decode(enc)
        return True
    except UnicodeDecodeError:
        return False


app = create_app()
