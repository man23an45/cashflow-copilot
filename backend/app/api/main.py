"""HTTP API for the chat UI. Stateless, so it runs on serverless hosts (Vercel).

The browser keeps the statements and chat history and sends them with each
question; the server re-imports them (fast) and answers. Nothing is stored on
the server. Phase 4 adds login and a database.

    uvicorn app.api.main:app --reload      # http://localhost:8000/api/health
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app import config
from app.chat.agent import Provider, answer, make_provider, reply_language, system_prompt
from app.brief import morning_brief
from app.chat.hinglish_out import row_note, to_hinglish
from app.importers.csv_importer import decode as decode_text
from app.chat.miss import shape
from app.chat import aftercare, safety
from app.chat.rules import RulesProvider
from app.chat.tools import ToolRunner
from app.ledger import book as ledger
from app.ledger.sample import SAMPLE_BOOK
from app.overview import build_insights, build_overview, build_records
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
    content: str

    @field_validator("content")
    @classmethod
    def _enough(cls, v: str) -> str:
        """A long list we sent ourselves comes back as history: keep the start, never refuse the next question for it."""
        return v[:8000]


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    statements: list[Statement] = Field(default_factory=list, max_length=12)
    history: list[Turn] = Field(default_factory=list)
    book: ledger.Book | None = None          # stock, invoices, payments, log (kept in the browser)
    business_id: str | None = None           # signed in: the shop to use (its book is loaded on the server)
    free_only: bool = False                  # public website demo: never call the paid AI
    via: Literal["typed", "voice", "suggestion"] = "typed"   # pilot counts only (#44)
    lang: Literal["en", "hinglish"] = "en"   # the owner's reply language (Settings → Reply language)


class OverviewIn(BaseModel):
    book: ledger.Book | None = None
    statements: list[Statement] = Field(default_factory=list, max_length=12)
    as_of: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2100, 1, 1))   # defaults to today
    min_balance: ledger.Num | None = None     # the owner's own alert level, if set
    business_id: str | None = None


class BriefIn(OverviewIn):
    lang: Literal["en", "hinglish"] = "en"


class ConfirmIn(BaseModel):
    book: ledger.Book | None = None          # guest mode only; signed in, the server's book is used
    pending: ledger.Pending
    business_id: str | None = None
    lang: Literal["en", "hinglish"] = "en"
    # the owner's second yes: the number of the matching entry they were shown (409 with "duplicate_of")
    again: str | None = Field(default=None, max_length=12)


class InviteIn(BaseModel):
    business_id: str
    email: str = Field(max_length=200)
    role: Literal["staff", "accountant"]


class DeleteAccountIn(BaseModel):
    confirm: str = Field(max_length=20)


class PeopleIdIn(BaseModel):
    business_id: str
    id: str = Field(pattern=r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")


class ImportIn(BaseModel):
    filename: str = Field(max_length=200)
    content_b64: str = Field(max_length=3_000_000)          # ~2 MB file, base64
    book: ledger.Book | None = None                          # guest: the browser's book
    business_id: str | None = None                           # signed in: the shop to import into
    move: bool = False                                       # the one-time move of old balances
    lang: Literal["en", "hinglish"] = "en"


class SetupIn(BaseModel):
    software: Literal["none", "khatabook", "vyapar", "mybillbook", "tally", "zoho", "other"]
    mode: Literal["copilot", "mirror"]
    upi_id: str | None = None                                # left out = keep the current one
    book: ledger.Book | None = None                          # guest: the browser's book
    business_id: str | None = None


class ExportIn(BaseModel):
    app: Literal["tally", "zoho"]
    start: date | None = None
    end: date | None = None
    book: ledger.Book | None = None
    business_id: str | None = None


class StatementSaveIn(BaseModel):
    business_id: str
    name: str = Field(min_length=1, max_length=200)
    text: str = Field(max_length=MAX_STATEMENT_BYTES)


class BusinessIn(BaseModel):
    business_id: str


class RemoveIn(BusinessIn):
    name: str | None = Field(default=None, max_length=300)     # one statement only
    ago: float = Field(default=0, ge=0, le=31_536_000)     # seconds since it was pressed; what came after is kept


class SlipIn(BusinessIn):
    text: str = Field(max_length=2000)
    pending: ledger.Pending


class SlipCancelIn(BusinessIn):
    slip: str = Field(min_length=1, max_length=64)
    changed: bool = False                    # a correction took its place


class ChatOut(BaseModel):
    because: str | None = None               # why the AI's answer wasn't used, for whoever looks after the app
    reply: str
    tool_calls: list[dict[str, Any]]
    provider: str
    mode: str = "ai"          # "free" (answered by free mode), "ai", or "fallback" (AI failed)
    pending: ledger.Pending | None = None    # an entry waiting for the user's Confirm
    outcome: str = "answered"  # answered, entry_prepared, not_understood, out_of_scope, chat, ai_failed
    replaces: bool = False     # a correction of the slip just shown ("no, make it 3"): the old one is set aside
    guard: str | None = None   # which safety rule answered (app/chat/safety.py)
    said: str | None = None    # the message with private numbers hidden, to show and keep instead of what was typed
    lost: bool = False         # true only when all we could say was the general help; a question back to the owner is not that
    taps: list[dict[str, str]] = []    # likely next words, as buttons {label, say}; a button only says something in the chat
    then: list[dict[str, str]] = []    # the other items of the same message, one entry each, for after this slip
    asked: str | None = None           # the part of the message this slip is for, when the message named several items


class FeedbackIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    business_id: str | None = None


def _looks_like_upi_app(text: str) -> bool:
    lines = [ln for ln in text.splitlines()[1:] if ln.strip()]
    hits = sum(1 for ln in lines if re.search(r"(?i)\b(paid to|received from)\b", ln))
    return bool(lines) and hits / len(lines) > 0.6


def _parse_text(name: str, text: str) -> dict[str, Any]:
    try:
        result = TransactionStore().add_csv_text(text, source=name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    txs = result.transactions
    if not txs:
        raise HTTPException(422, "I couldn't read any transactions in this file"
                            + (" (the dates or amounts aren't in a form I know)" if result.skipped_rows else "")
                            + ". Please download the statement for a longer period, as CSV or Excel.")
    return {
        "name": name, "text": text,
        "imported": len(txs), "skipped_rows": result.skipped_rows,
        "warnings": result.warnings, "columns": result.columns, "register": result.register,
        "from": txs[0].date.isoformat() if txs else None,
        "to": txs[-1].date.isoformat() if txs else None,
    }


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


# ---- signed-in mode (Supabase); guest mode never reaches these helpers ----------
def _signed_user(request: Request):
    """The verified user if the request carries a session token, else None (guest)."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    if not config.storage_enabled():
        raise HTTPException(503, "Accounts aren't switched on on this server yet.")
    from app.storage import auth
    try:
        return auth.verify(header[7:].strip())
    except auth.AuthError as exc:
        raise HTTPException(401, str(exc)) from exc


def _member(cur, business_id: str | None, write: bool = False) -> str:
    """API-side membership check (rule 10). RLS enforces the same in the database."""
    from app.storage import book_store
    if not business_id:
        raise HTTPException(400, "Which shop? business_id is required when signed in.")
    try:
        role = book_store.role(cur, business_id)
    except Exception as exc:          # malformed id
        raise HTTPException(404, "Shop not found, or you're not a member of it.") from exc
    if role is None:
        raise HTTPException(404, "Shop not found, or you're not a member of it.")
    if write and role not in ("owner", "staff"):
        raise HTTPException(403, "Your role can read this shop's book but can't save entries.")
    return role


def _load(user, business_id: str | None) -> tuple[ledger.Book, list[Statement], str]:
    from app.storage import book_store, db
    with db.as_user(user.id, user.email) as cur:
        role = _member(cur, business_id)
        book = book_store.load_book(cur, business_id)
        statements = [Statement(name=s["name"], text=s["text"]) for s in book_store.load_statements(cur, business_id)]
    return book, statements, role


log = logging.getLogger("cashflow")


def _setup_problem(exc: Exception) -> str:
    """A plain description of what is wrong with the server's setup, safe to show."""
    msg = str(exc)
    try:
        import psycopg
        from psycopg import errors as pe
    except ImportError:  # pragma: no cover
        psycopg = pe = None
    if isinstance(exc, RuntimeError) and "SUPABASE_DB_URL" in msg:
        return "Setup: SUPABASE_DB_URL is not set in Vercel."
    if isinstance(exc, RuntimeError) and "LEDGER_SECRET" in msg:
        return "Setup: LEDGER_SECRET is missing or too short in Vercel."
    low = msg.lower()
    if "percent-encoded" in low or "invalid dsn" in low or "conninfo" in low or "invalid connection option" in low \
            or "invalid uri" in low or "missing \"=\"" in low:
        # parse errors quote part of the connection string: never echo them
        return ("Setup: SUPABASE_DB_URL can't be read. The password probably contains a special character "
                "(% @ # / ? :). Reset the database password to letters and numbers only and update the setting.")
    if pe is not None:
        if isinstance(exc, (pe.UndefinedTable, pe.UndefinedFunction, pe.UndefinedColumn)):
            return ("Setup: the database is missing part of its tables or functions. "
                    "Run the migrations in supabase/migrations in order in Supabase's SQL Editor.")
        if isinstance(exc, pe.InvalidPassword) or "password authentication failed" in msg:
            return "Setup: the database password in SUPABASE_DB_URL is wrong."
        if isinstance(exc, pe.InsufficientPrivilege):
            first = msg.strip().splitlines()[0][:160] if msg.strip() else ""
            return ("Setup: the database refused the API's role (cashflow_api): " + first +
                    ". Check migrations 0002 to 0005 ran without errors.")
        if isinstance(exc, psycopg.OperationalError):
            if "tenant" in msg.lower() or "user not found" in msg.lower():
                return ("Setup: the database user in SUPABASE_DB_URL is wrong. Copy the Transaction "
                        "pooler string again (user looks like postgres.<project-ref>).")
            return ("Setup: the server couldn't connect to the database. Check SUPABASE_DB_URL: "
                    "Transaction pooler string, port 6543, your password in place of [YOUR-PASSWORD].")
    if psycopg is not None and isinstance(exc, psycopg.Error) and not isinstance(exc, psycopg.OperationalError):
        # the database's own words (a table, function or rule name), with anything quoted removed
        first = re.sub(r'"[^"]*"', '"…"', msg.strip().splitlines()[0][:200]) if msg.strip() else ""
        return f"Server error ({type(exc).__name__}): {first}"
    return f"Server error ({type(exc).__name__})."


CHANGE_UNREAD = ("I couldn't fit that change in, so the slip above still shows the old details. Please press **Cancel** on it, then tell me the whole entry again, "
                 "for example **Sold 3 bags of sugar to Sharma at ₹2,100 each**.")


NOT_DONE = "If that didn't happen, press **Cancel** on the slip above. Nothing is saved until you press Confirm."
_ASKING = re.compile(r"\?|\b(?:how|what|who|whose|whom|which|when|show|list|kitn\w*|kaun\w*|kiska|kisne|kisko|kab|kya|batao|dikhao|tell)\b|कितन|कौन|किस|कब|क्या|बताओ|दिखाओ", re.IGNORECASE)


def _open_slip_note(body: ChatIn, out: "ChatOut") -> str | None:
    """A slip is on screen and the next message was neither a question nor a new entry. If it wasn't understood, the owner
    must be told that the slip hasn't changed; "he didn't take it" must lead to Cancel, never to a stale Confirm."""
    from app.chat import reading
    from app.chat.hinglish import transliterate
    last = next((t.content for t in reversed(body.history) if t.role == "assistant"), "")
    from app.chat.building import _ENTRY, _LEAD
    if (saved := re.match(r"Saved as (E\d+)\.", last)) and _LEAD.match(transliterate(body.message)) and len(body.message.split()) > 1 and not _ASKING.search(body.message):
        return f"That entry is already saved. To change it, say **Cancel {saved[1]}**, then tell me the right one."
    if not re.search(r"Nothing is saved until you press Confirm|Jab tak aap Confirm nahi dabayenge", last) or _ASKING.search(body.message):
        return None
    if re.search(r"\*\*(?:Cancel|Confirm)\*\*|That's a question|Which one do you mean|already|[Oo]utside what I can|How much did you get for|which customer bought it|Who took it on credit", out.reply) or out.reply.startswith(("You're welcome", "Namaste")):
        return None
    said = transliterate(body.message)
    if _ENTRY.search(said) and re.search(r"\d", said) and not _LEAD.match(said):
        return None                                        # an entry of its own that needs a word or a date: that answer is the useful one
    if reading._NEGATIVE.search(said) and not re.search(r"\d|^\s*not\s", said) or reading._PLAN.search(said):
        return NOT_DONE
    return CHANGE_UNREAD


MOST_LINES = 25
CANCELLED_ELSEWHERE = "This slip was cancelled on another device. Nothing was saved."


def _short_list(reply: str) -> str:
    """A shop with 150 names owing gets the first 25 in chat and is told where the rest are. Totals above the list stay whole."""
    lines = reply.split("\n")
    rows = [i for i, line in enumerate(lines) if line.startswith("- ")]
    if len(rows) <= MOST_LINES + 5:
        return reply
    drop = set(rows[MOST_LINES:])
    at = rows[MOST_LINES]
    return "\n".join(x for i, line in enumerate(lines) for x in ([f"- and {len(drop)} more. Open **Records** for the full list."] if i == at else []) + ([] if i in drop else [line]))


def _unusable_input(exc: Exception) -> bool:
    """The request itself held something no shop would send (odd characters, a number out of range)."""
    if isinstance(exc, (RecursionError, UnicodeError)):
        return True
    try:
        import psycopg
    except ImportError:
        return False
    return isinstance(exc, (psycopg.DataError, psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation))


def _lines_hinglish(pending: "ledger.Pending") -> "ledger.Pending":
    """Only the slip's display lines change; what is signed and saved (data, summary) stays as is."""
    return pending.model_copy(update={"lines": [to_hinglish(x) for x in pending.lines]})


def _names(book) -> tuple[str, ...]:
    return tuple(x.name for x in [*book.parties, *book.items]) if book else ()


def _lost(text: str, outcome: str) -> bool:
    """No idea what was meant (only the general help to show), as opposed to "How many bags?" or "That date doesn't exist"."""
    from app.chat.ledger_rules import SETUP_HELP, SHOP_HELP
    from app.chat.rules import HELP
    return outcome == "not_understood" and text.startswith((SHOP_HELP, SETUP_HELP[:40], HELP[:40]))


def _outcome(text: str, tool_calls: list, pending, confident: bool) -> str:
    from app.chat.ledger_rules import REDIRECT
    if pending is not None:
        return "entry_prepared"
    if text.strip() == REDIRECT.strip():
        return "out_of_scope"
    if not confident:
        return "not_understood"
    return "answered" if tool_calls else "chat"


_MISS_COLS: dict[str, bool] = {}


def _has_miss_columns(cur) -> bool:
    if "ok" not in _MISS_COLS:
        cur.execute("select exists (select 1 from information_schema.columns where table_schema = 'public'"
                    " and table_name = 'usage_events' and column_name = 'topic') as ok")
        _MISS_COLS["ok"] = bool(cur.fetchone()["ok"])
    return _MISS_COLS["ok"]


def _language(message: str) -> str:
    from app.chat.hinglish import HINDI_HINT
    if re.search(r"[\u0900-\u097F]", message):
        return "devanagari"
    return "hinglish" if HINDI_HINT.search(message) else "english"


def create_app(provider_factory: Callable[[TransactionStore], Provider] | None = None,
               hybrid: bool | None = None) -> FastAPI:
    app = FastAPI(title="Cashflow Copilot API", version="0.2.0",
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    origins = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    api = APIRouter(prefix="/api")
    factory = provider_factory or make_provider

    @app.exception_handler(Exception)
    async def storage_errors(request: Request, exc: Exception):
        """Name the kind of setup problem (never a secret or a query) so the owner can fix it;
        the full error goes to the server log."""
        log.exception("unhandled error on %s", request.url.path)
        if _unusable_input(exc):
            return JSONResponse({"detail": "Something in that couldn't be read. Please check it and try again."}, status_code=422)
        return JSONResponse({"detail": _setup_problem(exc)}, status_code=500)

    @app.exception_handler(RequestValidationError)
    async def odd_request(request: Request, exc: RequestValidationError):
        """One plain sentence, never the library's own list (which can't even be written out when it holds NaN)."""
        errors = exc.errors()
        first = errors[0] if errors else {}
        where = str(first.get("loc", ("", ""))[-1])
        said = str((first.get("ctx") or {}).get("error", ""))
        words = {("message", "string_too_long"): "That message is too long. Please send it in smaller parts.",
                 ("message", "string_too_short"): "Please type a message first.",
                 ("statements", "too_long"): "That's more than 12 bank statements. Please remove some and try again."}
        return JSONResponse({"detail": words.get((where, first.get("type")), said or "Something in that couldn't be read. Please check it and try again.")}, status_code=422)

    def use_hybrid() -> bool:
        return config.hybrid_enabled() if hybrid is None else hybrid

    @api.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "provider": config.provider_settings()["label"], "hybrid": use_hybrid(),
                "ai_for_accounts": config.ai_for_accounts()}

    checked: dict[str, Any] = {"at": 0.0, "ok": True}

    @api.get("/health/records")
    def health_records() -> dict[str, Any]:
        """Can shops' records be reached? For the uptime check: yes or no, nothing else. Looked up at most twice a minute."""
        import time
        if not config.storage_enabled():
            return {"ok": True, "accounts": False}
        if time.monotonic() - checked["at"] > 30 or not checked["at"]:
            from app.storage import db
            try:
                db.ping()
                ok = config.ledger_secret_ok()
            except Exception as exc:  # noqa: BLE001
                print(f"records check failed: {type(exc).__name__}")
                ok = False
            checked.update(at=time.monotonic(), ok=ok)
        if not checked["ok"]:
            raise HTTPException(503, "The records can't be reached right now.")
        return {"ok": True, "accounts": True}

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
    def ledger_confirm(body: ConfirmIn, request: Request) -> dict[str, Any]:
        """The ONLY way an entry is saved: the user pressed Confirm on a checked summary."""
        try:
            out = _confirm(body, request)
        except ledger.DuplicateEntry as exc:          # saved minutes ago: the app asks once more
            text = to_hinglish(str(exc)) if body.lang == "hinglish" else str(exc)
            return JSONResponse({"detail": text, "duplicate_of": exc.entry_id}, status_code=409)
        except HTTPException as exc:
            if body.lang == "hinglish" and isinstance(exc.detail, str):
                raise HTTPException(exc.status_code, to_hinglish(exc.detail)) from exc
            raise
        if body.lang == "hinglish":
            out["message"] = f"Entry {out['entry']['id']} save ho gayi."
        return out

    def _confirm(body: ConfirmIn, request: Request) -> dict[str, Any]:
        user = _signed_user(request)
        if user is not None:
            return _confirm_signed(user, body)
        if body.book is None:
            raise HTTPException(422, "book is required in guest mode.")
        try:
            new_book, entry = ledger.commit(body.book, body.pending, again=body.again)
        except ledger.DuplicateEntry:
            raise
        except ledger.LedgerError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"book": new_book.model_dump(mode="json"), "entry": entry.model_dump(),
                "message": f"Saved as entry {entry.id}: {entry.summary.split(';')[0]}."}

    def _confirm_signed(user, body: ConfirmIn) -> dict[str, Any]:
        import psycopg
        from app.storage import book_store, db
        try:
            with db.as_user(user.id, user.email) as cur:
                _member(cur, body.business_id, write=True)
                book_store.lock(cur, body.business_id)          # one confirm at a time per shop
                if book_store.cancelled_slips(cur, body.business_id, [body.pending.id]):
                    raise HTTPException(409, CANCELLED_ELSEWHERE)
                old = book_store.load_book(cur, body.business_id)
                new_book, entry = ledger.commit(old, body.pending, again=body.again)
                book_store.append_commit(cur, body.business_id, old, new_book, entry)
        except ledger.DuplicateEntry:
            raise
        except ledger.LedgerError as exc:
            raise HTTPException(409, str(exc)) from exc
        except psycopg.errors.UniqueViolation as exc:
            if (exc.diag.constraint_name or "") in ("items_name_uq", "parties_pkey"):    # before migration 0012
                raise HTTPException(409, "This name was added and cancelled before, and the shop's database needs a small "
                                         "update (migration 0012) before it can be used again. Not saved. For now, please "
                                         "use a slightly different name.") from exc
            # the same slip confirmed twice at once
            raise HTTPException(409, "Already saved: this entry was confirmed once. Not saved again.") from exc
        _record(user, body.business_id, kind="confirmed", outcome="saved", intent=body.pending.action)
        return {"book": new_book.model_dump(mode="json"), "entry": entry.model_dump(),
                "message": f"Saved as entry {entry.id}: {entry.summary.split(';')[0]}."}

    def _read_inputs(body: OverviewIn, request: Request):
        user = _signed_user(request)
        if user is None:
            return body.book, _store_from(body.statements, body.book)
        book, statements, _ = _load(user, body.business_id)
        return book, _store_from(statements, book)

    @api.post("/overview")
    def overview_route(body: OverviewIn, request: Request) -> dict[str, Any]:
        """Today screen: needs attention, recent entries, cash position. Read only."""
        book, store = _read_inputs(body, request)
        return build_overview(book, store.transactions, body.as_of, body.min_balance)

    @api.post("/brief")
    def brief_route(body: BriefIn, request: Request) -> dict[str, Any]:
        """Morning summary for Today (and to share to oneself). Read only; never sent by the app."""
        book, store = _read_inputs(body, request)
        return morning_brief(book, store.transactions, body.as_of, body.lang, body.min_balance)

    @api.post("/insights")
    def insights_route(body: OverviewIn, request: Request) -> dict[str, Any]:
        """Insights screen: trends and patterns from the owner's records. Read only."""
        book, store = _read_inputs(body, request)
        return build_insights(book, store.transactions, body.as_of, body.min_balance)

    @api.post("/records")
    def records_route(body: OverviewIn, request: Request) -> dict[str, Any]:
        """Records screens: stock, parties and dues, entries log, statements and cash. Read only."""
        book, store = _read_inputs(body, request)
        return build_records(book, store, body.as_of, body.min_balance)

    def _import_hinglish(out: dict[str, Any]) -> dict[str, Any]:
        """The same check, in Hinglish: reply, slip lines and row notes (figures unchanged)."""
        out["reply"] = to_hinglish(out["reply"])
        if out.get("pending") is not None:
            out["pending"] = _lines_hinglish(out["pending"])
        out["rows"] = [{**r, **{k: row_note(r[k]) for k in ("reason", "detail") if isinstance(r.get(k), str)}}
                       for r in out.get("rows", [])]
        return out

    @api.post("/import/preview")
    def import_preview(body: ImportIn, request: Request) -> dict[str, Any]:
        try:
            return _import_preview(body, request)
        except HTTPException as exc:
            if body.lang == "hinglish" and isinstance(exc.detail, str):
                raise HTTPException(exc.status_code, to_hinglish(exc.detail)) from exc
            raise

    def _import_preview(body: ImportIn, request: Request) -> dict[str, Any]:
        """Check a spreadsheet of items or customers/suppliers against the book. Saves nothing:
        returns every row's status and, if there are new rows, one import slip for Confirm."""
        import base64
        import binascii

        from app.importers.sheet import SheetError, check_rows
        user = _signed_user(request)
        if user is not None:
            from app.storage import book_store, db
            with db.as_user(user.id, user.email) as cur:
                _member(cur, body.business_id, write=True)
                book = book_store.load_book(cur, body.business_id)
        elif body.book is not None:
            book = body.book
        else:
            raise HTTPException(400, "No book to import into.")
        try:
            content = base64.b64decode(body.content_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(400, "The file didn't arrive correctly. Please try again.") from exc
        if body.move and (done := ledger.balances_moved(book)):
            raise HTTPException(409, f"Your old balances were already moved here (entry {done.id}). Undo that entry "
                                     "first if you want to move them again, so nothing is counted twice.")
        refresh = book.setup.mode == "mirror"            # the other app is the book: bring balances in line
        try:
            result = check_rows(ledger.effective(book), body.filename, content, refresh=refresh)
        except SheetError as exc:
            raise HTTPException(400, str(exc)) from exc
        if user is not None and result["kind"] == "items" and any(k in n for n in result["new"] for k in ("cost", "price", "supplier", "place")):
            with db.as_user(user.id, user.email) as cur:
                if not book_store.has_item_details(cur):
                    for n in result["new"]:
                        for k in ("cost", "price", "supplier", "place"):
                            n.pop(k, None)
                    result["notes"] = [x for x in result["notes"] if not x.startswith("Also kept")] + [
                        "Prices, supplier and rack are left out for now: they need a small update to the shop's database (migration 0014)"]
        c = result["counts"]
        what = "items" if result["kind"] == "items" else "customers and suppliers"
        if body.move and result["kind"] != "parties":
            raise HTTPException(400, "To move balances, choose a customer or party report (names and what each owes), "
                                     "not a stock report.")
        try:
            pending = ledger.prepare_import(ledger.effective(book), result["kind"], result["new"], body.filename,
                                            updates=result.get("updates"), move=body.move, notes=result.get("notes")) \
                if (result["new"] or result.get("updates")) else None
        except ledger.LedgerError as exc:
            raise HTTPException(409, str(exc)) from exc
        changed = f", {c['update']} {'stock counts' if result['kind'] == 'items' else 'balances'} to update" if refresh else ""
        reply = (f"I checked **{body.filename}**: {c['new']} new {what} to add{changed}, {c['skip']} skipped "
                 f"(already in your book or repeated), {c['error']} with a problem."
                 + (" Please check the slip. **Nothing is saved until you press Confirm.**" if pending else
                    " There's nothing new to add."))
        out = {**result, "pending": pending, "reply": reply}
        return _import_hinglish(out) if body.lang == "hinglish" else out

    # ---- signed-in only ----------------------------------------------------------
    def _need_user(request: Request):
        user = _signed_user(request)
        if user is None:
            raise HTTPException(401, "Please sign in.")
        return user

    @api.get("/me")
    def me(request: Request) -> dict[str, Any]:
        """Who is signed in and which shops they belong to (with their role)."""
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            joined = book_store.sync_membership(cur)        # accepts open invites for this email
            shops = book_store.businesses(cur)
            cur.execute("select full_name from public.owners where id = auth.uid()")
            row = cur.fetchone()
            cur.execute("select step from public.onboarding_progress where owner_id = auth.uid()")
            step = cur.fetchone()
        return {"user": {"id": user.id, "email": user.email, "name": row["full_name"] if row else None},
                "businesses": [{**b, "created_at": b["created_at"].isoformat()} for b in shops],
                "onboarding_step": step["step"] if step else None, "joined": joined}

    @api.get("/people")
    def people_route(business_id: str, request: Request) -> dict[str, Any]:
        """Who is in this shop (all members see this); the owner also sees open invites."""
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            role = _member(cur, business_id)
            out = book_store.people(cur, business_id, role == "owner")
        for m in out["members"]:
            m["you"] = m["user_id"] == user.id
        return {**out, "your_role": role}

    def _owner(cur, business_id: str) -> None:
        if _member(cur, business_id) != "owner":
            raise HTTPException(403, "Only the shop's owner can change who has access.")

    @api.post("/people/invite")
    def invite_route(body: InviteIn, request: Request) -> dict[str, Any]:
        from app.storage import book_store, db
        user = _need_user(request)
        email = body.email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(400, "Please enter an email address like name@example.com.")
        if email == (user.email or "").lower():
            raise HTTPException(400, "That's your own email. You're already the owner.")
        import psycopg
        with db.as_user(user.id, user.email) as cur:
            _owner(cur, body.business_id)
            if any(m["email"] == email for m in book_store.people(cur, body.business_id, True)["members"]):
                raise HTTPException(409, f"{email} is already in this shop.")
            try:
                inv = book_store.invite(cur, body.business_id, email, body.role)
            except psycopg.errors.UniqueViolation as exc:
                raise HTTPException(409, f"{email} already has an open invite. Revoke it to change the role.") from exc
        return {"invite": inv}

    @api.post("/people/revoke")
    def revoke_route(body: PeopleIdIn, request: Request) -> dict[str, Any]:
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            _owner(cur, body.business_id)
            if not book_store.revoke_invite(cur, body.business_id, body.id):
                raise HTTPException(404, "That invite isn't open any more.")
        return {"ok": True}

    @api.post("/people/remove")
    def remove_route(body: PeopleIdIn, request: Request) -> dict[str, Any]:
        from app.storage import book_store, db
        user = _need_user(request)
        if body.id == user.id:
            raise HTTPException(400, "You can't remove yourself as the owner.")
        with db.as_user(user.id, user.email) as cur:
            _owner(cur, body.business_id)
            if not book_store.remove_member(cur, body.business_id, body.id):
                raise HTTPException(404, "That person isn't a staff member or accountant of this shop.")
        return {"ok": True}

    @api.post("/account/delete")
    def delete_account(body: DeleteAccountIn, request: Request) -> dict[str, Any]:
        """Delete the signed-in person's account: their shops and everything in them, their
        staff memberships, chat and profile. Cannot be undone, so the client must send
        confirm='DELETE' after the person typed it."""
        from app.storage import book_store, db
        user = _need_user(request)
        if body.confirm != "DELETE":
            raise HTTPException(400, "Type DELETE to confirm.")
        with db.as_user(user.id, user.email) as cur:
            out = book_store.delete_my_account(cur)
        log.info("account deleted: shops=%s login_removed=%s", out.get("shops_deleted"), out.get("login_removed"))
        return {"ok": True, "shops_deleted": out.get("shops_deleted", 0),
                "login_removed": bool(out.get("login_removed"))}

    @api.post("/books/setup")
    def books_setup(body: SetupIn, request: Request) -> dict[str, Any]:
        """Where the shop keeps its books. A setting, not an entry: no figure changes."""
        def make(current: ledger.BookSetup | None) -> ledger.BookSetup:
            keep = (current.upi_id if current else None) if "upi_id" not in body.model_fields_set else body.upi_id
            try:
                return ledger.BookSetup(software=body.software, mode=body.mode, upi_id=keep)
            except ValueError as exc:
                msg = str(exc).split("Value error, ")[-1].split("\n")[0].split(" [type=")[0]
                raise HTTPException(422, msg) from exc
        user = _signed_user(request)
        if user is None:
            if body.book is None:
                raise HTTPException(422, "book is required in guest mode.")
            setup = make(body.book.setup)
            return {"book": body.book.model_copy(update={"setup": setup}).model_dump(mode="json")}
        from app.storage import book_store, db
        with db.as_user(user.id, user.email) as cur:
            if _member(cur, body.business_id) != "owner":
                raise HTTPException(403, "Only the shop's owner can change where the shop keeps its books.")
            setup = make(book_store.load_book(cur, body.business_id).setup)
            try:
                book_store.save_setup(cur, body.business_id, setup)
            except ledger.LedgerError as exc:
                raise HTTPException(409, str(exc)) from exc
            book = book_store.load_book(cur, body.business_id)
        return {"book": book.model_dump(mode="json")}

    @api.post("/export")
    def export(body: ExportIn, request: Request) -> dict[str, Any]:
        """A file for TallyPrime or Zoho Books from the confirmed entries. Read only."""
        import base64

        from app import exporters
        user = _signed_user(request)
        if user is None:
            if body.book is None:
                raise HTTPException(422, "book is required in guest mode.")
            book = body.book
        else:
            book, _, _ = _load(user, body.business_id)
        if book.setup.mode == "mirror":
            raise HTTPException(409, "Your main book is in your other app, so there's nothing here to export to it.")
        if body.start and body.end and body.start > body.end:
            raise HTTPException(400, "The start date is after the end date.")
        name, data = (exporters.tally if body.app == "tally" else exporters.zoho)(book, body.start, body.end)
        return {"filename": name, "content_b64": base64.b64encode(data).decode()}

    @api.get("/book")
    def get_book(business_id: str, request: Request) -> dict[str, Any]:
        """The shop's book and statements for display (signed in). Read only."""
        user = _need_user(request)
        book, statements, role = _load(user, business_id)
        return {"book": book.model_dump(mode="json"), "role": role,
                "statements": [_parse_text(s.name, s.text) for s in statements]}

    @api.post("/statements/save")
    def statements_save(body: StatementSaveIn, request: Request) -> dict[str, Any]:
        """Keep a parsed bank statement with the shop (signed in, owner or staff)."""
        from app.storage import book_store, db
        user = _need_user(request)
        _store_from([Statement(name=body.name, text=body.text)])        # must parse before it is kept
        with db.as_user(user.id, user.email) as cur:
            _member(cur, body.business_id, write=True)
            sid = book_store.save_statement(cur, body.business_id, body.name, body.text)
        return {"id": sid}

    @api.post("/statements/remove")
    def statements_remove(body: RemoveIn, request: Request) -> dict[str, Any]:
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            _member(cur, body.business_id, write=True)
            n = book_store.remove_statements(cur, body.business_id, body.ago, body.name)
        return {"removed": n}

    @api.get("/chat/history")
    def chat_history(business_id: str, request: Request) -> dict[str, Any]:
        """The one conversation, synced across this person's devices."""
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            _member(cur, business_id)
            return {"messages": book_store.chat_history(cur, business_id)}

    @api.post("/chat/clear")
    def chat_clear(body: RemoveIn, request: Request) -> dict[str, Any]:
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            _member(cur, body.business_id)
            return {"cleared": book_store.clear_chat(cur, body.business_id, body.ago)}

    @api.post("/chat/slip")
    def chat_slip(body: SlipIn, request: Request) -> dict[str, Any]:
        """Keep an import's slip in the synced chat. It saves nothing in the book: that is still Confirm's job."""
        from app.storage import book_store, db
        user = _need_user(request)
        if body.pending.action != "import_rows" or not ledger.is_ours(body.pending):
            raise HTTPException(422, "That slip can't be kept.")
        with db.as_user(user.id, user.email) as cur:
            _member(cur, body.business_id, write=True)
            book_store.add_chat(cur, body.business_id, [{"role": "assistant", "text": body.text, "toolCalls": [],
                                                         "mode": "free", "pending": body.pending.model_dump(mode="json")}])
        return {"kept": True}

    @api.post("/chat/slip/cancel")
    def chat_slip_cancel(body: SlipCancelIn, request: Request) -> dict[str, Any]:
        """A slip cancelled on one device is cancelled on the others too. The book isn't touched."""
        from app.storage import book_store, db
        user = _need_user(request)
        with db.as_user(user.id, user.email) as cur:
            _member(cur, body.business_id)
            book_store.lock(cur, body.business_id)           # never at the same moment as its Confirm
            saved = book_store.cancel_slip(cur, body.business_id, body.slip, body.changed)
        return {"cancelled": saved is None, "saved": saved}

    @api.post("/statements/parse")
    async def parse(file: UploadFile = File(...)) -> dict[str, Any]:
        from app.importers.statement_files import MAX_BYTES, StatementFileError, to_statement_csv
        raw = await file.read()
        name = file.filename or "statement.csv"
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "That file is bigger than 5 MB. If it is a scan or a photo of a statement, download the statement from net banking or the bank app instead; otherwise download a shorter period.")
        if not name.lower().endswith((".csv", ".txt", ".xlsx", ".xlsm", ".xls", ".pdf")):
            raise HTTPException(415, "Please upload a statement as CSV, Excel (.xlsx) or PDF.")
        try:
            text, notes = to_statement_csv(name, raw)
        except StatementFileError as exc:
            raise HTTPException(422, str(exc)) from exc
        out = _parse_text(name, text)
        out["warnings"] = [*notes, *out["warnings"]]
        if _looks_like_upi_app(text):
            out["warnings"].insert(0, "This looks like a UPI app statement. The same payments also appear in your bank "
                                      "statement, so add only one of the two for the same period, or money will be "
                                      "counted twice.")
        return out

    def _mirror_guard(out: ChatOut, book: ledger.Book | None) -> ChatOut:
        """The shop's other app is its main book: never offer a slip that would start a second book."""
        why = ledger.mirror_refusal(book, out.pending.action) if (book is not None and out.pending) else None
        if not why:
            return out
        return out.model_copy(update={"pending": None, "reply": why, "outcome": "answered"})

    def _in_lang(out: ChatOut, lang: str) -> ChatOut:
        """Hinglish replies: the same answer and the same figures, in respectful Hinglish (aap)."""
        if lang != "hinglish":
            return out
        calls = [({**tc, "output": {**tc["output"], "draft": to_hinglish(tc["output"]["draft"])}}
                  if tc.get("name") == "draft_reminder" and isinstance(tc.get("output"), dict)
                  and isinstance(tc["output"].get("draft"), str) else tc) for tc in out.tool_calls]
        return out.model_copy(update={"reply": to_hinglish(out.reply), "tool_calls": calls,
                                      "pending": _lines_hinglish(out.pending) if out.pending else None})

    @api.post("/chat", response_model=ChatOut)
    def chat(body: ChatIn, request: Request) -> ChatOut:
        user = _signed_user(request)
        if user is None:
            return _in_lang(_mirror_guard(_answer(body, _store_from(body.statements, body.book)), body.book),
                            body.lang)
        # signed in: the shop's own book and statements; then keep both turns for the user's other devices
        book, statements, _ = _load(user, body.business_id)
        if not config.ai_for_accounts():          # real shop data: no AI until a paid, no-training plan
            body = body.model_copy(update={"free_only": True})
        out = _in_lang(_mirror_guard(_answer(body, _store_from(statements, book)), book), body.lang)
        from app.storage import book_store, db
        try:
            with db.as_user(user.id, user.email) as cur:
                book_store.add_chat(cur, body.business_id, [
                    {"role": "user", "text": out.said or safety.mask(body.message)},
                    {"role": "assistant", "text": out.reply, "toolCalls": out.tool_calls, "mode": out.mode,
                     "question": out.asked or out.said or safety.mask(body.message),
                     "pending": out.pending.model_dump(mode="json") if out.pending else None,
                     **({"taps": out.taps} if out.taps else {}), **({"then": out.then} if out.then else {})},
                ])
        except Exception as exc:      # syncing the chat must never lose the answer
            print(f"chat sync failed: {type(exc).__name__}")
        miss = shape(body.message) if out.outcome in ("not_understood", "out_of_scope") else {}
        _record(user, body.business_id, kind="message", outcome=out.outcome, **miss,
                intent=(out.pending.action if out.pending else
                        (out.tool_calls[0].get("name") if out.tool_calls else None)),
                input=body.via, language=_language(body.message), engine=out.mode)
        return out

    def _record(user, business_id, **event) -> None:
        """Pilot counts (#44): outcome only, never the message. Must never break a request."""
        from app.storage import db
        try:
            with db.as_user(user.id, user.email) as cur:
                cols = ["business_id", "kind", "outcome", "intent", "input", "language", "engine"]
                vals = [business_id, event.get("kind"), event.get("outcome"), (event.get("intent") or None),
                        event.get("input"), event.get("language"), event.get("engine")]
                if "topic" in event and _has_miss_columns(cur):      # migration 0011
                    cols += ["topic", "words", "has_amount"]
                    vals += [event["topic"], event["words"], event["has_amount"]]
                cur.execute(f"insert into public.usage_events ({', '.join(cols)}) values ({', '.join(['%s'] * len(vals))})",
                            vals)
        except Exception as exc:
            log.warning("usage event not recorded: %s", type(exc).__name__)

    @api.post("/feedback")
    def feedback(body: FeedbackIn, request: Request) -> dict[str, Any]:
        """Settings > Send feedback (signed in). Stored as written, for the pilot review."""
        from app.storage import db
        user = _need_user(request)
        words = safety.mask(body.body.replace("\x00", "").strip())
        if not words:
            raise HTTPException(422, "Please write something first.")
        with db.as_user(user.id, user.email) as cur:
            if body.business_id:
                _member(cur, body.business_id)
            cur.execute("insert into public.feedback (business_id, body) values (%s, %s)",
                        (body.business_id, words))
        return {"ok": True}

    def _answer(body: ChatIn, store: TransactionStore) -> ChatOut:
        """Safety first, in free mode and AI mode alike; then the usual answer."""
        stop = safety.check(body.message, body.lang, _names(store.book))
        if stop:
            hidden = safety.mask(body.message)
            return ChatOut(reply=stop.reply, tool_calls=[], provider="rules", mode="free", outcome="out_of_scope", guard=stop.kind,
                           said=hidden if hidden != body.message else None)
        # "sold 2 curd and 1 bread to Farida": one entry for each item, the first now and the rest after it
        from app.chat import basket
        from app.chat.taps import SOLD_OR_GOT, bare_goods, taps
        typed = body.message
        earlier = basket.one_at_a_time([t.model_dump() for t in body.history], store.book)
        parts = basket.split(typed, store.book)
        before = next((h["content"] for h in reversed(earlier) if h["role"] == "user"), "")
        bot = next((h["content"] for h in reversed(earlier) if h["role"] == "assistant"), "")
        added = None if parts else basket.more(typed, before, bot, store.book)
        body = body.model_copy(update={"message": parts[0]["say"] if parts else added or typed,
                                       "history": [type(body.history[0])(**h) for h in earlier] if body.history else []})
        out = _one_answer(body, store, fresh=bool(parts or added))
        if out.outcome == "not_understood" and bare_goods(typed, store.book) and "Confirm" not in bot:
            out = ChatOut(reply=SOLD_OR_GOT, tool_calls=[], provider="rules", mode="free", outcome="chat")
        if (parts or added) and out.guard is None:
            out.asked, out.then = body.message, (parts or [])[1:]
        if out.pending is None and out.guard is None and store.registers:      # the shop's own sales file, beside the book's answer
            from app.chat import register
            from app.chat.hinglish import normalise
            from app.chat.phrases import latin
            said = latin(typed, store.book)
            if (got := register.answer(store, said) or register.answer(store, normalise(said))):
                out.reply = register.add_to(out.reply, out.outcome not in ("not_understood", "out_of_scope"), got[0])
                out.tool_calls = [*out.tool_calls, {"name": "read_sales_file", "input": {}, "output": got[1]}]
                out.outcome = "answered"
        out.taps = taps(out, store.book, typed, body.lang)
        return out

    def _one_answer(body: ChatIn, store: TransactionStore, fresh: bool) -> ChatOut:
        out = _usual_answer(body, store)
        if fresh and out.pending is not None:
            return out                                       # a new entry of its own: it never takes an open slip's place
        if out.pending is not None:
            from app.chat.phrases import corrects_open_slip
            out.replaces = corrects_open_slip([*(t.model_dump() for t in body.history[-MAX_HISTORY:]), {"role": "user", "content": body.message}], store.book)
        elif (note := _open_slip_note(body, out)):
            return ChatOut(reply=note, tool_calls=[], provider="rules", mode="free", outcome="not_understood")
        if out.outcome == "not_understood" and (calm := safety.soothe(body.message, body.lang)):
            return ChatOut(reply=calm.reply, tool_calls=[], provider="rules", mode="free", outcome="not_understood", guard=calm.kind)
        if out.pending is None:
            out.reply = _short_list(out.reply)
        out.reply = safety.caveat(body.message, body.lang) + out.reply
        return out

    def _usual_answer(body: ChatIn, store: TransactionStore) -> ChatOut:
        history = [{"role": t.role, "content": safety.mask(t.content)} for t in body.history[-MAX_HISTORY:]]
        history.append({"role": "user", "content": body.message})
        if body.free_only:
            runner = ToolRunner(store)
            reply = RulesProvider(runner).respond(history)
            outcome = _outcome(reply.text, reply.tool_calls, runner.pending, reply.confident)
            return ChatOut(reply=reply.text, tool_calls=reply.tool_calls, provider="rules",
                           mode="free", pending=runner.pending, outcome=outcome, lost=_lost(reply.text, outcome))
        if use_hybrid():
            quick_runner = ToolRunner(store)
            quick = RulesProvider(quick_runner).respond_if_confident(history)
            if quick is not None:
                return ChatOut(reply=quick.text, tool_calls=quick.tool_calls, provider="rules",
                               mode="free", pending=quick_runner.pending,
                               outcome=_outcome(quick.text, quick.tool_calls, quick_runner.pending, True))
        mode, because = "ai", None
        provider = None
        try:
            provider = factory(store)
            name = provider.name
            if name == "rules":
                mode = "free"
                reply = answer(provider, history)
            else:
                provider.deadline = time.monotonic() + aftercare.SECONDS - 2
                if (tools := getattr(provider, "tools", None)) is not None:
                    tools.one_slip = True
                with reply_language(body.lang):
                    reply = aftercare.in_time(lambda: answer(provider, history))
                    reply, slip = aftercare.fit(reply, getattr(tools, "pending", None), history, system_prompt(),
                                                left_out=getattr(tools, "left_out", False), names=_names(store.book))
                if tools is not None:
                    tools.pending = slip
        except Exception as exc:  # AI misconfigured or its API failed: answer in free mode
            print(f"AI provider failed, using free mode: {type(exc).__name__}: {exc}"[:200])
            provider = RulesProvider(ToolRunner(store))
            reply = provider.respond(history)
            why = ("The AI's usage limit has been reached for now" if "quota" in str(exc).lower() else
                   "The AI's answer didn't pass our checks" if isinstance(exc, aftercare.Unfit) and "no answer" not in str(exc) else "The AI service didn't respond")
            reply.text = f"({why}, so this answer comes from free mode.)\n\n" + reply.text
            name = "rules"
            mode = "fallback"
            because = str(exc)[:80] if isinstance(exc, aftercare.Unfit) else type(exc).__name__      # never the AI's words or a key
        pending = getattr(getattr(provider, "tools", None), "pending", None)
        outcome = "ai_failed" if mode == "fallback" else _outcome(
            reply.text, reply.tool_calls, pending, getattr(reply, "confident", True))
        return ChatOut(reply=reply.text, tool_calls=reply.tool_calls, provider=name, mode=mode,
                       pending=pending, outcome=outcome, lost=_lost(reply.text, outcome), because=because)

    app.include_router(api)
    return app


app = create_app()
