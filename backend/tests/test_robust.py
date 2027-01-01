"""Odd input and slow or broken parts around the chatbot: a plain answer every time, never a 500 and never a lost book."""
import copy
import time

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat import safety


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(hybrid=False), raise_server_exceptions=False)


@pytest.fixture()
def book(client):
    return client.get("/api/ledger/sample").json()


def ask(client, message, book, **more):
    return client.post("/api/chat", json={"message": message, "book": book, **more})


@pytest.mark.parametrize("message", ["9" * 2000, "1," * 900, "₹1," * 600, "x@" * 900, "@1" * 1000, "पचास " * 330, "sold sugar " * 180, "ko ne se " * 200, "\u202e" * 50 + "hi", "\x00", "🙂" * 400, "a" * 2000])
def test_any_message_gets_an_answer_quickly(client, book, message):
    t = time.perf_counter()
    r = ask(client, message, book)
    assert r.status_code == 200 and r.json()["reply"] and r.json()["pending"] is None and time.perf_counter() - t < 6


def test_private_number_check_stays_quick():
    for text in ("9" * 2000, "1," * 900, "x@" * 900, "1 " * 1000, "Q1" * 900):
        t = time.perf_counter()
        safety.mask(text)
        assert time.perf_counter() - t < 1.5, text[:6]


def test_our_own_long_answer_never_blocks_the_next_question(client, book):
    r = ask(client, "Who owes me money?", book, history=[{"role": "assistant", "content": "- a customer owes you\n" * 1500}])
    assert r.status_code == 200 and "₹95,500" in r.json()["reply"]


def test_a_big_shop_is_quick_and_its_lists_are_short(client, book):
    big = copy.deepcopy(book)
    big["parties"] += [{"name": f"Cust{i} Traders", "kind": "customer"} for i in range(150)]
    big["invoices"] += [{"id": f"INV-9{i:03d}", "kind": "sale", "party": f"Cust{i} Traders", "date": "2026-11-01", "due": "2026-11-15", "amount": "1500"} for i in range(150)]
    big["items"] += [{"sku": f"S{i}", "name": f"Item{i} soap", "unit": "pieces", "reorder_level": "5"} for i in range(800)]
    big["movements"] += [{"id": f"M{i}x", "date": "2026-11-01", "type": "opening", "sku": f"S{i % 800}", "qty": "3"} for i in range(5000)]
    t = time.perf_counter()
    dues, stock = ask(client, "Who owes me money?", big).json()["reply"], ask(client, "Show all stock", big).json()["reply"]
    assert time.perf_counter() - t < 6
    assert dues.count("\n- ") <= 27 and "₹3,20,500.00" in dues and "more. Open **Records**" in dues and len(stock) < 4000


def test_a_customer_without_a_name_does_not_break_the_shop(client, book):
    book["parties"].append({"name": "  ", "kind": "customer"})
    assert ask(client, "hi", book).status_code == 200


def test_a_slip_for_someone_since_removed_is_refused(client, book):
    def confirm(b, p):
        return client.post("/api/ledger/confirm", json={"book": b, "pending": p})
    added = confirm(book, ask(client, "Add customer Ramesh", book).json()["pending"]).json()["book"]
    slip = ask(client, "Sold 2 bags of sugar to Ramesh at 2000 each", added).json()["pending"]
    gone = confirm(added, ask(client, "Cancel E0001", added).json()["pending"]).json()["book"]
    r = confirm(gone, slip)
    assert r.status_code in (400, 409, 422) and "no longer in your book" in r.json()["detail"]


def test_odd_requests_get_one_plain_sentence(client, book):
    nan = client.post("/api/chat", content='{"message": NaN}', headers={"content-type": "application/json"})
    long = ask(client, "x" * 2001, book)
    many = ask(client, "hi", book, statements=[{"name": f"{i}", "text": "x"} for i in range(13)])
    for r in (nan, long, many):
        assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    assert "too long" in long.json()["detail"] and "12 bank statements" in many.json()["detail"]


def test_files_saved_the_old_way_or_not_csv_at_all(client):
    def parse(raw):
        return client.post("/api/statements/parse", files={"file": ("a.csv", raw)})
    assert parse(b"Date,Description,Amount\r01/12/2026,Tea,-50.00\r02/12/2026,Sale,500.00\r").json()["imported"] == 2
    for raw in (b"a," + b"x" * 140000, bytes(range(256)) * 20):
        assert parse(raw).status_code == 422
    r = parse(b"Date,Description,Amount\n01/12/2026,Tea,-50.00\n02/12/2026,Sale,1e999999\n03/12/2026,Sale," + b"9" * 33).json()
    assert r["imported"] == 1 and r["skipped_rows"] == 2


def test_please_is_not_rent(client, book):
    r = ask(client, "tell me something about my shop please", book, statements=[{"name": "s.csv", "text": client.get("/api/sample").json()["text"]}]).json()
    assert "Rent" not in r["reply"].split("\n")[0]


@pytest.mark.parametrize("message", ["yes", "ok", "haan kar do", "save it", "confirm"])
def test_a_typed_yes_never_saves(client, book, message):
    slip = ask(client, "Sold ₹700 cash", book).json()
    r = ask(client, message, book, history=[{"role": "user", "content": "Sold ₹700 cash"}, {"role": "assistant", "content": slip["reply"]}]).json()
    assert r["pending"] is None and "press **Confirm**" in r["reply"]


def test_gemini_stops_when_its_time_is_up(monkeypatch):
    import httpx

    from app.chat import gemini
    from app.chat.tools import ToolRunner
    from app.store import TransactionStore
    for cache in (gemini._model_cache, gemini._slow_until, gemini._cooldown_until):
        monkeypatch.setattr(gemini, {id(gemini._model_cache): "_model_cache", id(gemini._slow_until): "_slow_until", id(gemini._cooldown_until): "_cooldown_until"}[id(cache)], {})
    waits = []

    class Slow:
        def get(self, url, headers):
            return type("R", (), {"status_code": 200, "text": "", "json": lambda s: {"models": [{"name": f"models/gemini-3-flash-{i}", "supportedGenerationMethods": ["generateContent"]} for i in range(4)]}})()

        def post(self, url, headers, json, timeout=None):
            waits.append(timeout)
            time.sleep(min(timeout, 0.4))
            raise httpx.ReadTimeout("slow")
    p = gemini.GeminiProvider(ToolRunner(TransactionStore()), "k" * 20, model="gemini-3-flash-0", http=Slow())
    p.deadline = time.monotonic() + 1.6
    t = time.perf_counter()
    with pytest.raises(Exception):
        p.respond([{"role": "user", "content": "hi"}])
    assert time.perf_counter() - t < 2.5 and all(w and w <= 9 for w in waits)


def test_an_overloaded_gemini_hands_over_to_the_quick_model(monkeypatch):
    import httpx

    from app.chat import gemini
    from app.chat.tools import ToolRunner
    from app.store import TransactionStore
    for name in ("_model_cache", "_slow_until", "_cooldown_until"):
        monkeypatch.setattr(gemini, name, {})
    asked = []

    class Http:
        def get(self, url, headers):
            names = ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.1-flash-lite")
            return type("R", (), {"status_code": 200, "text": "", "json": lambda s: {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in names]}})()

        def post(self, url, headers, json, timeout=None):
            asked.append(url.split("/models/")[1].split(":")[0])
            if "lite" not in asked[-1]:
                raise httpx.ReadTimeout("overloaded")
            return type("R", (), {"status_code": 200, "text": "", "json": lambda s: {"candidates": [{"content": {"parts": [{"text": "All fine."}]}}]}})()

    def answer():
        p = gemini.GeminiProvider(ToolRunner(TransactionStore()), "k" * 20, http=Http())
        p.deadline = time.monotonic() + 20
        return p.respond([{"role": "user", "content": "hi"}]).text
    assert answer() == "All fine." and asked == ["gemini-3.6-flash", "gemini-3.1-flash-lite"]
    asked.clear()
    assert answer() == "All fine." and asked == ["gemini-3.1-flash-lite"]        # not asked again while it's slow


@pytest.mark.parametrize("message", ["Sold 3 bags sugar to Sharma at 2100 each", "मीना ने 300 मांगे थे पर मैंने मना कर दिया", "sold 2 bags sugar to Gupta for 4200 and he will pay later"])
def test_entries_free_mode_can_read_never_wait_for_the_ai(book, message):
    def no_ai(store):
        raise AssertionError("the AI was asked")
    r = ask(TestClient(create_app(provider_factory=no_ai, hybrid=True)), message, book).json()
    assert r["mode"] == "free"
