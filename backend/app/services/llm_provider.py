import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.user import User


PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "openai/gpt-oss-120b",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.5-flash",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
    },
    "custom": {
        "base_url": "",
        "model": "gpt-4o-mini",
    },
}


class LLMError(RuntimeError):
    """Raised when an LLM request fails or no API key is configured."""


@dataclass
class LLMConfig:
    provider: str
    model: str
    base_url: str
    api_key: str


def resolve_user_llm_config(user: User | None = None, override: dict[str, str] | None = None) -> LLMConfig:
    """Resolve effective LLM configuration from request override, user settings, or server env."""
    provider = (
        (override or {}).get("llm_provider")
        or (user.llm_provider if user else "")
        or settings.DEFAULT_LLM_PROVIDER
        or "groq"
    ).lower().strip()
    defaults = PROVIDER_DEFAULTS.get(provider, PROVIDER_DEFAULTS["groq"])

    model = (
        (override or {}).get("llm_model")
        or (user.llm_model if user else "")
        or settings.DEFAULT_LLM_MODEL
        or defaults["model"]
    ).strip()

    raw_base = (
        (override or {}).get("llm_base_url")
        or (user.llm_base_url if user else "")
        or settings.DEFAULT_LLM_BASE_URL
        or defaults["base_url"]
    ).strip()
    base_url = raw_base.rstrip("/")

    user_key = decrypt_secret(user.llm_api_key_encrypted) if user and user.llm_api_key_encrypted else ""
    api_key = ((override or {}).get("llm_api_key") or user_key or settings.DEFAULT_LLM_API_KEY or "").strip()

    return LLMConfig(provider=provider, model=model, base_url=base_url, api_key=api_key)


def extract_json(text: str) -> Any:
    """Parse JSON from an LLM response, stripping optional markdown code fences."""
    cleaned = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        obj_match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if obj_match:
            try:
                return json.loads(obj_match.group(1))
            except json.JSONDecodeError:
                pass
        preview = cleaned[:140].replace("\n", " ") if cleaned else "<empty content>"
        raise LLMError(f"LLM did not return valid JSON (preview: {preview})")


async def call_llm(
    system_prompt: str,
    user_prompt: str,
    config: LLMConfig,
    *,
    json_mode: bool = False,
    temperature: float = 0.2,
    max_tokens: int = 3500,
) -> str:
    """Call Groq, OpenAI, Gemini, OpenRouter, or any OpenAI-compatible chat completions API."""
    if not config.api_key and config.provider != "custom":
        raise LLMError(
            f"No API key configured for provider '{config.provider}'. Add your API key in Settings."
        )
    if not config.base_url:
        raise LLMError("Base URL is required for custom LLM provider.")

    endpoint = f"{config.base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    payload: dict[str, Any] = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode and config.provider in {"groq", "openai", "openrouter"}:
        payload["response_format"] = {"type": "json_object"}
    if config.provider == "groq" and "gpt-oss" in config.model.lower():
        payload["reasoning_effort"] = "low"

    max_attempts = 4
    tried_models: set[str] = {config.model}
    groq_fallbacks = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
    resp = None
    async with httpx.AsyncClient(timeout=90.0) as client:
        for attempt in range(max_attempts):
            resp = await client.post(endpoint, headers=headers, json=payload)
            if resp.status_code == 400 and ("response_format" in payload or "reasoning_effort" in payload):
                payload.pop("response_format", None)
                payload.pop("reasoning_effort", None)
                resp = await client.post(endpoint, headers=headers, json=payload)
            if resp.status_code == 429 and attempt < max_attempts - 1:
                low_body = resp.text.lower()
                is_daily = "tokens per day" in low_body or "(tpd)" in low_body or bool(
                    re.search(r"try again in\s*\d+\s*(?:m|h)", low_body)
                )
                retry_hdr = resp.headers.get("retry-after")
                m_wait = re.search(r"try aga inin\s*([0-9.]+)s", resp.text, re.I)
                wait_sec = float(retry_hdr) if retry_hdr and retry_hdr.replace(".", "", 1).isdigit() else (
                    float(m_wait.group(1)) if m_wait else 15.0
                )
                if is_daily or wait_sec > 70.0:
                    if config.provider == "groq":
                        next_model = next((m for m in groq_fallbacks if m not in tried_models), None)
                        if next_model:
                            tried_models.add(next_model)
                            payload["model"] = next_model
                            if "gpt-oss" in next_model.lower():
                                payload["reasoning_effort"] = "low"
                            else:
                                payload.pop("reasoning_effort", None)
                            continue
                    break
                await asyncio.sleep(min(max(wait_sec + 1.5, 2.0), 62.0))
                continue
            break

    if resp is None or resp.status_code >= 400:
        detail = resp.text[:400] if resp is not None else "No response"
        code = resp.status_code if resp is not None else 500
        if code == 429 and ("tokens per day" in detail.lower() or "(tpd)" in detail.lower()):
            detail += " | Tip: Daily quota reached for this model — switch Model in Setup & LLM Key to 'openai/gpt-oss-20b' or 'qwen/qwen3.8-27b' (or use Gemini/OpenRouter)."
        raise LLMError(f"LLM API error ({code}): {detail}")

    data = resp.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"Unexpected LLM response shape: {str(data)[:300]}") from exc


async def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    config: LLMConfig,
    *,
    temperature: float = 0.1,
    max_tokens: int = 3500,
) -> Any:
    """Call the configured LLM and parse the response into JSON (with 1 compact retry on parse failure)."""
    raw = await call_llm(
        system_prompt,
        user_prompt,
        config,
        json_mode=True,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    try:
        return extract_json(raw)
    except LLMError:
        retry_sys = system_prompt + "\nIMPORTANT: Output ONLY compact, complete valid JSON with concise strings. No extra commentary."
        raw2 = await call_llm(
            retry_sys,
            user_prompt,
            config,
            json_mode=True,
            temperature=0.0,
            max_tokens=max_tokens,
        )
        return extract_json(raw2)


async def fetch_available_models(config: LLMConfig) -> list[str]:
    """Fetch live model IDs from the provider's /models endpoint for any valid key."""
    if not config.api_key and config.provider != "custom":
        raise LLMError(f"No API key configured for provider '{config.provider}'.")
    if not config.base_url:
        raise LLMError("Base URL is required for custom provider.")
    headers = {}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{config.base_url}/models", headers=headers)
    if resp.status_code >= 400:
        raise LLMError(f"Could not list models ({resp.status_code}): {resp.text[:300]}")
    data = resp.json().get("data") or []
    ids = [m.get("id", "") for m in data if isinstance(m, dict) and m.get("id")]
    # Filter out pure audio/TTS/prompt-guard helper models when chat models exist
    skip_words = ("whisper", "orpheus", "prompt-guard", "safeguard", "embedding", "tts")
    chat_ids = [mid for mid in ids if not any(w in mid.lower() for w in skip_words)]
    return sorted(chat_ids or ids)
