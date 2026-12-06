import copy
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.chat.gemini import GeminiProvider, pick_model
from app.chat.tools import ToolRunner
from app.store import TransactionStore

SAMPLE = "app/sample_data/sample_statement.csv"


@pytest.fixture
def tools():
    s = TransactionStore()
    s.add_csv(SAMPLE)
    return ToolRunner(s)


class FakeHTTP:
    """replies: list of (status, body) served in order, or a dict model -> (status, body)."""
    def __init__(self, models=None, replies=(), by_model=None):
        import threading
        self.models = models or []
        self.replies = list(replies)
        self.by_model = by_model or {}
        self.gets, self.posts = [], []
        self.lock = threading.Lock()

    def get(self, url, headers):
        self.gets.append({"url": url, "headers": headers})
        return SimpleNamespace(status_code=200, json=lambda: {"models": self.models}, text="")

    def post(self, url, headers, json, timeout=None):
        with self.lock:
            self.posts.append({"url": url, "headers": headers, "json": copy.deepcopy(json)})
            name = url.split("/models/")[1].split(":")[0]
            if name in self.by_model:
                status, body = self.by_model[name]
            else:
                status, body = self.replies.pop(0)
        import json as _json
        return SimpleNamespace(status_code=status, json=lambda: body, text=_json.dumps(body))


def model(name, methods=("generateContent",)):
    return {"name": f"models/{name}", "supportedGenerationMethods": list(methods)}


def test_pick_model_prefers_newest_stable_flash():
    models = [model("gemini-2.5-flash"), model("gemini-3.1-flash"), model("gemini-3.1-flash-lite"),
              model("gemini-3.2-flash-preview"), model("gemini-3.1-pro"),
              model("gemini-3.1-flash-image"), model("text-embedding-004", ("embedContent",))]
    assert pick_model(models) == "gemini-3.1-flash"
    assert pick_model([model("gemini-3.1-pro")]) == "gemini-3.1-pro"
    assert pick_model([]) is None


def test_tool_loop_native_format(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    sig = "opaque-thought-signature"
    http = FakeHTTP(models=[model("gemini-3.1-flash")], replies=[
        (200, {"candidates": [{"content": {"role": "model", "parts": [
            {"functionCall": {"name": "get_cash_position", "args": {}}, "thoughtSignature": sig}]}}]}),
        (200, {"candidates": [{"content": {"role": "model", "parts": [
            {"text": "thinking...", "thought": True},
            {"text": "You have ₹5,18,359.25."}]}}]}),
    ])
    p = GeminiProvider(tools, api_key="AQ.fake-key-123456", http=http)
    r = p.respond([{"role": "user", "content": "cash?"}])
    assert r.text == "You have ₹5,18,359.25."                   # thought parts hidden
    assert r.tool_calls[0]["name"] == "get_cash_position"
    first, second = http.posts
    assert first["url"].endswith("/models/gemini-3.1-flash:generateContent")
    assert first["headers"]["x-goog-api-key"] == "AQ.fake-key-123456"
    assert "Authorization" not in first["headers"]
    decl = first["json"]["tools"][0]["functionDeclarations"][0]
    assert "parametersJsonSchema" in decl
    model_turn, tool_turn = second["json"]["contents"][-2:]
    assert model_turn["parts"][0]["thoughtSignature"] == sig      # sent back unchanged
    fr = tool_turn["parts"][0]["functionResponse"]
    assert fr["name"] == "get_cash_position" and fr["response"]["balance"]["value"] == "518359.25"


def test_history_roles_mapped(tools):
    http = FakeHTTP(replies=[(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})])
    GeminiProvider(tools, "AQ.k", model="m", http=http).respond(
        [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}])
    assert [c["role"] for c in http.posts[0]["json"]["contents"]] == ["user", "model", "user"]
    assert http.gets == []                                        # model given, no lookup


def test_api_falls_back_to_free_mode_on_ai_error(tools):
    def factory(store):
        http = FakeHTTP(replies=[(401, {"error": "ACCESS_TOKEN_TYPE_UNSUPPORTED"})])
        return GeminiProvider(ToolRunner(store), "AQ.bad", model="m", http=http)

    c = TestClient(create_app(provider_factory=factory))
    text = open(SAMPLE).read()
    r = c.post("/api/chat", json={"message": "How much cash do I have?",
                                  "statements": [{"name": "s.csv", "text": text}]}).json()
    assert r["provider"] == "rules"
    assert "free mode" in r["reply"] and "₹5,18,359.25" in r["reply"]


def test_pick_model_skips_specialised_models():
    models = [model("deep-research-pro-preview"), model("gemini-flash-latest"),
              model("gemini-3.1-flash"), model("gemini-3.1-flash-thinking")]
    assert pick_model(models) == "gemini-3.1-flash"


def test_thinking_setting_retried_without_when_rejected(tools):
    http = FakeHTTP(replies=[
        (400, {"error": {"message": "thinkingLevel is not supported for this model"}}),
        (200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}),
    ])
    p = GeminiProvider(tools, "AQ.k", model="gemini-3.1-flash", http=http)
    assert p.respond([{"role": "user", "content": "hi"}]).text == "ok"
    assert "thinkingConfig" in http.posts[0]["json"]["generationConfig"]
    assert "thinkingConfig" not in http.posts[1]["json"]["generationConfig"]


def test_check_reports_without_key(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    http = FakeHTTP(models=[model("gemini-3.1-flash")],
                    replies=[(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})])
    out = GeminiProvider(tools, "AQ.secret-key", http=http).check()
    assert out["ok"] and out["model"] == "gemini-3.1-flash" and "secret" not in str(out)


OK = (200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})


def test_first_request_races_models_and_remembers_winner(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    http = FakeHTTP(models=[model("gemini-3.8-flash"), model("gemini-3.7-flash"), model("gemini-3.6-flash")],
                    by_model={"gemini-3.8-flash": (503, {"error": "high demand"}),
                              "gemini-3.7-flash": (503, {}), "gemini-3.6-flash": OK})
    p = GeminiProvider(tools, "AQ.key-abcdef", http=http)
    assert p.respond([{"role": "user", "content": "hi"}]).text == "ok"
    assert gemini._model_cache["abcdef"] == "gemini-3.6-flash"
    # the next request goes straight to the winner, no race and no model listing
    http2 = FakeHTTP(by_model={"gemini-3.6-flash": OK})
    GeminiProvider(tools, "AQ.key-abcdef", http=http2).respond([{"role": "user", "content": "hi"}])
    assert len(http2.posts) == 1 and "gemini-3.6-flash" in http2.posts[0]["url"] and http2.gets == []
    gemini._model_cache.clear()


def test_known_model_failing_falls_back(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    gemini._model_cache["k3k3k3"] = "gemini-3.6-flash"
    http = FakeHTTP(models=[model("gemini-3.8-flash"), model("gemini-3.6-flash")],
                    by_model={"gemini-3.6-flash": (503, {}), "gemini-3.8-flash": OK})
    assert GeminiProvider(tools, "AQ.k3k3k3", http=http).respond([{"role": "user", "content": "x"}]).text == "ok"
    assert gemini._model_cache["k3k3k3"] == "gemini-3.8-flash"
    gemini._model_cache.clear()


def test_all_models_failing_raises(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    http = FakeHTTP(models=[model("gemini-3.8-flash"), model("gemini-3.6-flash")],
                    by_model={"gemini-3.8-flash": (503, {}), "gemini-3.6-flash": (429, {})})
    with pytest.raises(RuntimeError, match="unavailable"):
        GeminiProvider(tools, "AQ.k2", http=http).respond([{"role": "user", "content": "hi"}])
    gemini._model_cache.clear()


def test_quota_error_stops_fallback_and_cools_down(tools):
    from app.chat import gemini
    gemini._model_cache.clear(); gemini._cooldown_until.clear()
    quota = (429, {"error": {"message": "You exceeded your current quota", "details": [
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "42s"}]}})
    http = FakeHTTP(models=[model("gemini-3.6-flash"), model("gemini-3.5-flash")],
                    by_model={"gemini-3.6-flash": quota, "gemini-3.5-flash": OK})
    p = GeminiProvider(tools, "AQ.quota1", model="gemini-3.6-flash", http=http)
    with pytest.raises(gemini.QuotaExceeded):
        p.respond([{"role": "user", "content": "hi"}])
    assert len(http.posts) == 1                     # did not burn quota on other models
    # within the cooldown no request is made at all
    http2 = FakeHTTP(by_model={"gemini-3.6-flash": OK})
    with pytest.raises(gemini.QuotaExceeded):
        GeminiProvider(tools, "AQ.quota1", model="gemini-3.6-flash", http=http2).respond(
            [{"role": "user", "content": "hi"}])
    assert http2.posts == []
    gemini._cooldown_until.clear()


def test_api_explains_quota_fallback(tools):
    from app.chat import gemini
    gemini._cooldown_until.clear()

    def factory(store):
        http = FakeHTTP(by_model={"m": (429, {"error": {"message": "exceeded your current quota"}})})
        return GeminiProvider(ToolRunner(store), "AQ.quota2", model="m", http=http)

    c = TestClient(create_app(provider_factory=factory))
    r = c.post("/api/chat", json={"message": "How much cash do I have?",
                                  "statements": [{"name": "s.csv", "text": open(SAMPLE).read()}]}).json()
    assert "usage limit" in r["reply"] and r["provider"] == "rules"
    gemini._cooldown_until.clear()
