"""Google Gemini via its native REST API (generateContent with function calling).

Native rather than Gemini's OpenAI-compatible route because the newer AI Studio
keys (prefix "AQ.") are accepted on the native endpoint via the x-goog-api-key
header but rejected on the OpenAI-compatible one.

If LLM_MODEL is not set, the newest stable "flash" model that this key can use
is picked from the models list.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app import config
from app.chat.agent import Provider, Reply, for_model, system_prompt
from app.chat.tools import TOOL_SCHEMAS, ToolRunner

BASE = "https://generativelanguage.googleapis.com/v1beta"
_model_cache: dict[str, str] = {}          # key suffix -> model that last worked
RETRYABLE = {404, 429, 500, 503, 504}      # overloaded, rate-limited or retired model
MAX_FALLBACKS = 4
ONE_CALL = 9.0                             # seconds for one model to answer
FIRST_CALL = 6.0                           # seconds for the best model before the quick one is asked instead
_slow_until: dict[str, float] = {}         # model -> don't try it first again before this time
RACE_WIDTH = 3                             # models tried in parallel before one is known to work
_cooldown_until: dict[str, float] = {}     # key suffix -> time when quota errors may have cleared


class QuotaExceeded(RuntimeError):
    """Gemini says the key's quota is used up; don't retry other models for a while."""


def _retry_seconds(body: str) -> float:
    m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', body)
    return min(float(m.group(1)), 3600.0) if m else 300.0


def rank_models(models: list[dict[str, Any]]) -> list[str]:
    """Usable text models, best first: newest stable plain Flash, then others."""
    usable = []
    for m in models:
        name = m.get("name", "").removeprefix("models/")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if re.search(r"image|tts|audio|live|embed|vision|thinking|learnlm|gemma|robotics|computer|"
                     r"research|aqa|nano|banana|veo|imagen|lyria|agent|customtools", name):
            continue
        usable.append(name)

    def rank(name: str) -> tuple:
        plain = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash", name)          # e.g. gemini-3.1-flash
        nums = re.findall(r"\d+(?:\.\d+)?", name)
        version = tuple(int(x) for x in nums[0].split(".")) if nums else ()
        return (bool(plain), "flash" in name, "preview" not in name and "exp" not in name,
                "latest" not in name, "lite" not in name, version, name)

    return sorted(usable, key=rank, reverse=True)


def pick_model(models: list[dict[str, Any]]) -> str | None:
    ranked = rank_models(models)
    return ranked[0] if ranked else None


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, tools: ToolRunner, api_key: str, model: str = "", http: Any | None = None):
        super().__init__(tools)
        if not api_key:
            raise ValueError("Set GEMINI_API_KEY.")
        self.api_key = api_key
        if http is None:
            import httpx
            # Fail fast on a slow model and move to the next one (see _generate).
            http = httpx.Client(timeout=httpx.Timeout(12.0, connect=5.0))
        self.http = http
        self.pinned = model                      # LLM_MODEL: tried first, others as fallback
        self.strict = False                      # True = never fall back (tests, diagnostics)
        self.model = model
        self._ranked: list[str] | None = None
        self.tool_decl = [{"functionDeclarations": [
            {"name": t["name"], "description": t["description"],
             "parametersJsonSchema": t["input_schema"]} for t in tools.schemas]}]

    thinking = True
    deadline: float | None = None             # time.monotonic() by which the whole answer must be ready

    def _gen_config(self) -> dict[str, Any]:
        cfg: dict[str, Any] = {"maxOutputTokens": config.MAX_TOKENS}
        if self.thinking:
            # Short answers from tool results need little reasoning; keep it fast.
            if re.match(r"gemini-2\.", self.model):
                cfg["thinkingConfig"] = {"thinkingBudget": 0 if "pro" not in self.model else 128}
            else:
                cfg["thinkingConfig"] = {"thinkingLevel": "low"}
        return cfg

    def available_models(self) -> list[str]:
        r = self.http.get(f"{BASE}/models?pageSize=200", headers=self.headers)
        if r.status_code >= 400:
            return []
        return sorted(m["name"].removeprefix("models/") for m in r.json().get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []))

    def check(self, model: str = "", list_models: bool = False, timeout: float = 25) -> dict[str, Any]:
        """Diagnostics for /api/ai-check: which model, how fast, any error (never the key)."""
        import time
        out: dict[str, Any] = {"provider": "gemini"}
        if model:
            self.model = model
        if list_models:
            out["models"] = self.available_models()
        t0 = time.time()
        try:
            out["model"] = self._ensure_model()
            out["pick_seconds"] = round(time.time() - t0, 2)
            t1 = time.time()
            r = self.http.post(f"{BASE}/models/{self.model}:generateContent", headers=self.headers, json={
                "contents": [{"role": "user", "parts": [{"text": "Reply with the single word: ok"}]}],
                "generationConfig": self._gen_config()}, timeout=timeout)
            out["generate_seconds"] = round(time.time() - t1, 2)
            out["status"] = r.status_code
            out["ok"] = r.status_code < 400
            if not out["ok"]:
                out["error"] = r.text[:400]
        except Exception as exc:  # report, don't raise
            out["ok"] = False
            out["error"] = repr(exc)[:400]
        return out

    @property
    def headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

    def _candidates(self) -> list[str]:
        if self.pinned and self.strict:
            return [self.pinned]
        if self._ranked is None:
            r = self.http.get(f"{BASE}/models?pageSize=200", headers=self.headers)
            if r.status_code >= 400:
                raise RuntimeError(f"Gemini API error {r.status_code} listing models: {r.text[:300]}")
            self._ranked = rank_models(r.json().get("models", []))
            if not self._ranked:
                raise RuntimeError("No Gemini model available to this key supports text generation.")
        cached = _model_cache.get(self.api_key[-6:]) or self.pinned
        order = ([cached] if cached else []) + [m for m in self._ranked if m != cached]
        return order[:MAX_FALLBACKS]

    def _ordered_models(self):
        """Known-good or configured model first (no listing needed), then ranked fallbacks.
        With a time limit, the second try is the quickest kind (Flash-Lite): when the newest model is overloaded, its
        older brothers usually are too (1 Jan 2027: 27 s for one word, Flash-Lite under 3 s)."""
        import time
        if self.deadline is not None and not self.strict:
            best = _model_cache.get(self.api_key[-6:]) or self.pinned or self._candidates()[0]
            if _slow_until.get(best, 0) <= time.time():
                yield best                                  # before any listing: the known one needs none
            quick = next((m for m in self._everything() if "lite" in m and m != best), None)
            others = [*([quick] if quick else []), *(m for m in self._everything() if m not in (best, quick))]
            rested = [m for m in others if _slow_until.get(m, 0) <= time.time()]
            yield from (rested or others or [best])[:MAX_FALLBACKS - 1]
            return
        first = _model_cache.get(self.api_key[-6:]) or self.pinned
        count = 0
        if first:
            yield first
            count += 1
        if self.pinned and self.strict:
            return
        for m in self._candidates():
            if m != first and count < MAX_FALLBACKS:
                count += 1
                yield m

    def _everything(self) -> list[str]:
        """Every usable model, best first (listed once per answer)."""
        if self._ranked is None:
            self._candidates()
        return self._ranked or []

    def _ensure_model(self) -> str:
        if not self.model:
            self.model = self._candidates()[0]
        return self.model

    def _race(self, models: list[str], body: dict[str, Any]) -> dict[str, Any] | None:
        """Send the same request to several models at once; keep the first good answer.

        Used only until a working model is known on this server instance, so an
        overloaded "newest" model costs one parallel request instead of a timeout
        per question.
        """
        import httpx
        from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

        def call(model: str):
            try:
                r = self._post(model, body)
                return model, r
            except (httpx.HTTPError, Exception):   # timeout or network error: treat as no answer
                return model, None

        pool = ThreadPoolExecutor(max_workers=len(models))
        pending = {pool.submit(call, m) for m in models}
        try:
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for fut in done:
                    model, r = fut.result()
                    if r is not None and r.status_code == 429 and "quota" in r.text.lower():
                        _cooldown_until[self.api_key[-6:]] = __import__("time").time() + _retry_seconds(r.text)
                    if r is not None and r.status_code < 400:
                        self.model = model
                        _model_cache[self.api_key[-6:]] = model
                        print(f"Gemini model in use: {model}")
                        return r.json()
            return None
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    def _post(self, model: str, body: dict[str, Any]):
        """One call, never longer than the time this answer has left (`deadline`, set by the API)."""
        import time
        wait = {}
        if self.deadline is not None:
            left = self.deadline - time.monotonic()
            if left < 1:
                raise RuntimeError("Gemini: out of time for this answer")
            wait = {"timeout": min(FIRST_CALL if "lite" not in model else ONE_CALL, left)}
        return self.http.post(f"{BASE}/models/{model}:generateContent", headers=self.headers, json=body, **wait)

    def _generate(self, body_for: Any) -> dict[str, Any]:
        """POST generateContent, moving to the next model if one is overloaded or gone."""
        import time

        import httpx
        k = self.api_key[-6:]
        if _cooldown_until.get(k, 0) > time.time():
            raise QuotaExceeded("Gemini quota exhausted; waiting before trying again.")
        errors = []
        if not self.pinned and self.api_key[-6:] not in _model_cache and self.deadline is None:
            body = body_for()
            if self.thinking:
                data = self._race(self._candidates()[:RACE_WIDTH], body)
                if data is not None:
                    return data
                self.thinking = False      # maybe the thinking setting was rejected everywhere
                data = self._race(self._candidates()[:RACE_WIDTH], body_for())
            else:
                data = self._race(self._candidates()[:RACE_WIDTH], body)
            if data is not None:
                return data
            if _cooldown_until.get(k, 0) > time.time():
                raise QuotaExceeded("Gemini quota exceeded on every model tried.")
            errors.append("no model answered the first request")
        for model in self._ordered_models():
            self.model = model
            for _ in range(2):                       # second try only if thinking was rejected
                try:
                    r = self._post(model, body_for())
                except httpx.TimeoutException:
                    errors.append(f"{model}: timeout")
                    _slow_until[model] = time.time() + 180
                    if _model_cache.get(k) == model:
                        del _model_cache[k]
                    break
                if r.status_code == 400 and self.thinking and "think" in r.text.lower():
                    self.thinking = False
                    continue
                if r.status_code == 429 and "quota" in r.text.lower():
                    # Quota is per project: other models will refuse too. Stop and cool down.
                    _cooldown_until[k] = time.time() + _retry_seconds(r.text)
                    raise QuotaExceeded(f"Gemini quota exceeded on {model}: {r.text[:200]}")
                if r.status_code in RETRYABLE:
                    errors.append(f"{model}: {r.status_code}")
                    break
                if r.status_code >= 400:
                    raise RuntimeError(f"Gemini API error {r.status_code}: {r.text[:300]}")
                if _model_cache.get(self.api_key[-6:]) != model:
                    print(f"Gemini model in use: {model}")
                if "lite" not in model or self.deadline is None:      # the quick one only stands in while the best one is slow
                    _model_cache[self.api_key[-6:]] = model
                return r.json()
        raise RuntimeError("Gemini models unavailable: " + "; ".join(errors))

    def respond(self, history: list[dict[str, str]]) -> Reply:
        contents: list[dict[str, Any]] = [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
            for m in history]
        calls: list[dict[str, Any]] = []
        for _ in range(config.MAX_TOOL_ROUNDS):
            data = self._generate(lambda: {
                "systemInstruction": {"parts": [{"text": system_prompt()}]},
                "contents": contents,
                "tools": self.tool_decl,
                "generationConfig": self._gen_config(),
            })
            cands = data.get("candidates") or []
            if not cands:
                return Reply("Sorry, I couldn't answer that one. Could you rephrase it?", calls)
            content = cands[0].get("content") or {"role": "model", "parts": []}
            parts = content.get("parts") or []
            fcalls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fcalls:
                text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                return Reply(text or "Sorry, I couldn't answer that one.", calls)
            # send the model turn back unchanged (keeps thought signatures Gemini requires)
            contents.append({"role": "model", "parts": parts})
            responses = []
            for fc in fcalls:
                out = self._run(fc["name"], fc.get("args") or {}, calls)
                text = for_model(out)
                payload = json.loads(text) if not text.endswith("(truncated)") else {"result": text}
                responses.append({"functionResponse": {"name": fc["name"], "response": payload}})
            contents.append({"role": "user", "parts": responses})
        return Reply("Sorry, I couldn't finish working that out. Could you ask in a simpler way?", calls)
