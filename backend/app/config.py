"""Settings from environment variables, with a tiny .env loader (no extra deps).

Choosing the AI "brain" (LLM_PROVIDER):

  rules       No AI, free. Default when no key is set.
  anthropic   Claude. Needs ANTHROPIC_API_KEY. Model: CLAUDE_MODEL.
  gemini      Google Gemini (has a free tier). Needs GEMINI_API_KEY; LLM_MODEL optional
              (the newest Flash model the key can use is picked automatically).
  groq        Groq-hosted open models (free tier). Needs GROQ_API_KEY.
  openrouter  OpenRouter (has free models). Needs OPENROUTER_API_KEY.
  ollama      Models on your own computer, free. Needs LLM_MODEL; Ollama running.
  openai      OpenAI. Needs OPENAI_API_KEY and LLM_MODEL.
  custom      Any OpenAI-compatible API: LLM_BASE_URL, LLM_API_KEY, LLM_MODEL.

LLM_MODEL overrides the default model for any provider.

LLM_HYBRID (default "true"): with an AI provider set, questions free mode handles
well are answered instantly by free mode; only the rest go to the AI. Saves cost
and time. Set "false" to send every question to the AI.
"""
from __future__ import annotations

import os
from pathlib import Path


def load_env(path: Path | None = None) -> None:
    path = path or Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
MAX_TOKENS = int(os.environ.get("CLAUDE_MAX_TOKENS", os.environ.get("LLM_MAX_TOKENS", "1500")))
MAX_TOOL_ROUNDS = 8

# name: (base_url, key env var, default model or "")
PRESETS: dict[str, tuple[str, str, str]] = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", ""),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "openrouter/free"),
    "ollama": ("http://localhost:11434/v1", "", ""),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY", ""),
    "custom": ("", "LLM_API_KEY", ""),
}


def provider_settings() -> dict[str, str]:
    env = os.environ
    choice = env.get("LLM_PROVIDER", "").strip().lower()
    if not choice:
        choice = ("anthropic" if env.get("ANTHROPIC_API_KEY") else
                  "gemini" if env.get("GEMINI_API_KEY") else "rules")
    if choice == "gemini":
        return {"provider": "gemini", "label": "gemini",
                "api_key": env.get("GEMINI_API_KEY") or env.get("LLM_API_KEY", ""),
                "model": env.get("LLM_MODEL", "")}
    if choice == "gemini_openai":   # Gemini's OpenAI-compatible route (older AIza keys only)
        choice = "gemini"
        base, key_var, model = PRESETS["gemini"]
        return {"provider": "openai_compat", "label": "gemini",
                "base_url": env.get("LLM_BASE_URL") or base,
                "api_key": env.get(key_var) or env.get("LLM_API_KEY", ""),
                "model": env.get("LLM_MODEL") or model}
    if choice == "anthropic":
        return {"provider": "anthropic", "label": "anthropic",
                "model": env.get("LLM_MODEL") or MODEL}
    if choice in PRESETS:
        base, key_var, model = PRESETS[choice]
        return {"provider": "openai_compat", "label": choice,
                "base_url": env.get("LLM_BASE_URL") or base,
                "api_key": (env.get(key_var) if key_var else "") or env.get("LLM_API_KEY", "") or "none",
                "model": env.get("LLM_MODEL") or model}
    return {"provider": "rules", "label": "rules"}


def ai_for_accounts() -> bool:
    """Signed-in shops hold real customer data, so their chat uses the AI provider only when
    the owner has set AI_FOR_ACCOUNTS=on after moving to a paid plan that doesn't train on
    data (Notion #26). Until then accounts answer in free mode."""
    return os.environ.get("AI_FOR_ACCOUNTS", "").strip().lower() in ("1", "on", "true", "yes")


def hybrid_enabled() -> bool:
    return (os.environ.get("LLM_HYBRID", "true").strip().lower() not in ("0", "false", "no", "off")
            and provider_settings()["provider"] != "rules")


# ---- accounts and storage (Supabase) ---------------------------------------
# Signed-in mode is on only when a database URL is set. Without it the API
# stays exactly as before: stateless guest mode, the browser holds the book.
DEV_LEDGER_SECRET = "cashflow-copilot-dev-secret"


def storage_enabled() -> bool:
    return bool(os.environ.get("SUPABASE_DB_URL"))


def ledger_secret_ok() -> bool:
    """With server storage on, entries must be signed with a real secret (rule 13)."""
    secret = os.environ.get("LEDGER_SECRET", "")
    return not storage_enabled() or (len(secret) >= 32 and secret != DEV_LEDGER_SECRET)


def pay_base() -> str:
    """Where the pay page lives (the app's public address). Set APP_PUBLIC_URL once you have your own domain."""
    url = os.environ.get("APP_PUBLIC_URL") or os.environ.get("NEXT_PUBLIC_APP_URL") or "https://cashflow-copilot-tawny.vercel.app"
    return url.rstrip("/")
