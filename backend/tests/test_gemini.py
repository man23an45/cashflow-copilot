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
    def __init__(self, models=None, replies=()):
        self.models = models or []
        self.replies = list(replies)
        self.gets, self.posts = [], []

    def get(self, url, headers):
        self.gets.append({"url": url, "headers": headers})
        return SimpleNamespace(status_code=200, json=lambda: {"models": self.models}, text="")

    def post(self, url, headers, json, timeout=None):
        self.posts.append({"url": url, "headers": headers, "json": copy.deepcopy(json)})
        status, body = self.replies.pop(0)
        return SimpleNamespace(status_code=status, json=lambda: body, text=str(body))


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
    http = FakeHTTP(models=[model("gemini-3.1-flash")],
                    replies=[(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})])
    out = GeminiProvider(tools, "AQ.secret-key", http=http).check()
    assert out["ok"] and out["model"] == "gemini-3.1-flash" and "secret" not in str(out)


def test_falls_back_to_next_model_when_overloaded(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    http = FakeHTTP(models=[model("gemini-3.8-flash"), model("gemini-3.6-flash"), model("gemini-3.5-flash")],
                    replies=[(503, {"error": {"message": "high demand"}}),
                             (200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})])
    p = GeminiProvider(tools, "AQ.key-abcdef", http=http)
    assert p.respond([{"role": "user", "content": "hi"}]).text == "ok"
    assert [x["url"].split("/models/")[1].split(":")[0] for x in http.posts] == ["gemini-3.8-flash", "gemini-3.6-flash"]
    # next request starts with the model that worked
    http2 = FakeHTTP(models=[model("gemini-3.8-flash"), model("gemini-3.6-flash")],
                     replies=[(200, {"candidates": [{"content": {"parts": [{"text": "again"}]}}]})])
    GeminiProvider(tools, "AQ.key-abcdef", http=http2).respond([{"role": "user", "content": "hi"}])
    assert "gemini-3.6-flash" in http2.posts[0]["url"]
    gemini._model_cache.clear()


def test_all_models_failing_raises(tools):
    from app.chat import gemini
    gemini._model_cache.clear()
    http = FakeHTTP(models=[model("gemini-3.8-flash"), model("gemini-3.6-flash")],
                    replies=[(503, {}), (429, {})])
    with pytest.raises(RuntimeError, match="unavailable"):
        GeminiProvider(tools, "AQ.k2", http=http).respond([{"role": "user", "content": "hi"}])
