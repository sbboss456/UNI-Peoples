"""Unified async LLM client supporting Gemini, OpenAI-compatible endpoints, and Anthropic.

Never logs or surfaces raw API keys. Uses externalized prompt templates via prompt_loader.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.privacy.sanitizer import redact_secrets_for_log


class LLMNotConfiguredError(RuntimeError):
    """Raised when an LLM call is requested but no LLM API key is configured."""


class LLMClientError(RuntimeError):
    """Raised when an external LLM API returns an error or invalid output."""


def _extract_json_block(raw_text: str) -> Any:
    """Parse JSON from raw text or fenced ```json blocks."""
    text = (raw_text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fenced:
        try:
            return json.loads(fenced.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Try locating first JSON object or array
    obj_start = text.find("{")
    arr_start = text.find("[")
    candidates = [idx for idx in (obj_start, arr_start) if idx != -1]
    if candidates:
        start = min(candidates)
        end = max(text.rfind("}"), text.rfind("]"))
        if end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass

    raise LLMClientError("Model response did not contain valid JSON.")


class LLMClient:
    """Provider-agnostic async LLM client."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def active_provider(self) -> str | None:
        if self.settings.gemini_api_key.strip():
            return "gemini"
        if self.settings.openai_api_key.strip():
            return "openai"
        if self.settings.anthropic_api_key.strip():
            return "anthropic"
        return None

    def is_configured(self) -> bool:
        return self.active_provider() is not None

    def provider_status(self) -> dict[str, Any]:
        active = self.active_provider()
        return {
            "configured": active is not None,
            "active_provider": active,
            "providers": {
                "gemini": {
                    "configured": bool(self.settings.gemini_api_key.strip()),
                    "model": self.settings.gemini_model,
                },
                "openai": {
                    "configured": bool(self.settings.openai_api_key.strip()),
                    "model": self.settings.openai_model,
                    "base_url": self.settings.openai_base_url,
                },
                "anthropic": {
                    "configured": bool(self.settings.anthropic_api_key.strip()),
                    "model": self.settings.anthropic_model,
                },
            },
        }

    async def generate_json(
        self,
        prompt: str,
        *,
        provider: str | None = None,
        temperature: float = 0.2,
        timeout: float = 45.0,
    ) -> Any:
        raw = await self.generate_text(
            prompt,
            provider=provider,
            temperature=temperature,
            json_mode=True,
            timeout=timeout,
        )
        return _extract_json_block(raw)

    async def generate_text(
        self,
        prompt: str,
        *,
        provider: str | None = None,
        temperature: float = 0.2,
        json_mode: bool = False,
        timeout: float = 45.0,
    ) -> str:
        chosen = provider or self.active_provider()
        if not chosen:
            raise LLMNotConfiguredError(
                "No LLM provider API key is configured (GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY)."
            )

        if chosen == "gemini":
            return await self._call_gemini(prompt, temperature=temperature, json_mode=json_mode, timeout=timeout)
        if chosen == "openai":
            return await self._call_openai(prompt, temperature=temperature, json_mode=json_mode, timeout=timeout)
        if chosen == "anthropic":
            return await self._call_anthropic(prompt, temperature=temperature, timeout=timeout)
        raise LLMClientError(f"Unsupported LLM provider: {chosen}")

    async def _call_gemini(
        self, prompt: str, *, temperature: float, json_mode: bool, timeout: float
    ) -> str:
        key = self.settings.gemini_api_key.strip()
        if not key:
            raise LLMNotConfiguredError("GEMINI_API_KEY is not configured.")
        model = self.settings.gemini_model.strip() or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, params={"key": key}, json=payload)
        if resp.status_code >= 400:
            raise LLMClientError(
                f"Gemini API error ({resp.status_code}): {redact_secrets_for_log(resp.text[:300])}"
            )
        data = resp.json()
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(f"Unexpected Gemini response structure: {exc}") from exc

    async def _call_openai(
        self, prompt: str, *, temperature: float, json_mode: bool, timeout: float
    ) -> str:
        key = self.settings.openai_api_key.strip()
        if not key:
            raise LLMNotConfiguredError("OPENAI_API_KEY is not configured.")
        base = self.settings.openai_base_url.rstrip("/") or "https://api.openai.com/v1"
        model = self.settings.openai_model.strip() or "gpt-4o-mini"
        payload: dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if json_mode and "openai.com" in base:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
        if resp.status_code >= 400:
            raise LLMClientError(
                f"OpenAI API error ({resp.status_code}): {redact_secrets_for_log(resp.text[:300])}"
            )
        data = resp.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(f"Unexpected OpenAI response structure: {exc}") from exc

    async def _call_anthropic(self, prompt: str, *, temperature: float, timeout: float) -> str:
        key = self.settings.anthropic_api_key.strip()
        if not key:
            raise LLMNotConfiguredError("ANTHROPIC_API_KEY is not configured.")
        model = self.settings.anthropic_model.strip() or "claude-3-5-haiku-latest"
        payload = {
            "model": model,
            "max_tokens": 2048,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            raise LLMClientError(
                f"Anthropic API error ({resp.status_code}): {redact_secrets_for_log(resp.text[:300])}"
            )
        data = resp.json()
        try:
            return data["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(f"Unexpected Anthropic response structure: {exc}") from exc

    async def test_connection(self, provider: str) -> dict[str, Any]:
        """Verify live connectivity for a specific LLM provider without fabricating output."""
        try:
            reply = await self.generate_text(
                'Reply with valid JSON: {"status": "ok"}',
                provider=provider,
                temperature=0.0,
                json_mode=True,
                timeout=20.0,
            )
            return {"ok": True, "provider": provider, "detail": "Connection verified", "sample": reply[:80]}
        except Exception as exc:
            return {"ok": False, "provider": provider, "detail": redact_secrets_for_log(str(exc))}
