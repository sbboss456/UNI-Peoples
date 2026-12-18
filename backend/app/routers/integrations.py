"""API Integrations & credential diagnostics router (never exposes secret keys)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.ai.llm_client import LLMClient
from app.config import (
    ALLOWED_RUNTIME_KEYS,
    IntegrationKeyInfo,
    get_settings,
    mask_secret,
    update_env_credentials,
)
from app.search.registry import SearchProviderRegistry

router = APIRouter(prefix="/api/integrations", tags=["API Integrations"])


class CredentialUpdateRequest(BaseModel):
    updates: dict[str, str]


class TestIntegrationRequest(BaseModel):
    kind: str  # "search" | "llm"
    name: str


@router.get("")
def get_integrations_overview() -> dict[str, Any]:
    settings = get_settings()
    registry = SearchProviderRegistry(settings)
    llm = LLMClient(settings)

    search_providers = [
        {
            "name": s.name,
            "display_name": s.display_name,
            "category": s.category,
            "configured": s.configured,
            "requires_credentials": s.requires_credentials,
            "missing_credentials": s.missing_credentials,
            "capabilities": s.capabilities,
            "setup_instructions": s.setup_instructions,
        }
        for s in registry.list_statuses()
    ]

    key_infos: list[IntegrationKeyInfo] = []
    for env_key, (attr_name, is_secret) in ALLOWED_RUNTIME_KEYS.items():
        val = str(getattr(settings, attr_name, "") or "")
        configured = bool(val.strip())
        key_infos.append(
            IntegrationKeyInfo(
                env_key=env_key,
                configured=configured,
                is_secret=is_secret,
                masked_value=mask_secret(val) if is_secret else "",
                value_preview=None if is_secret else val,
            )
        )

    web_ready = len(registry.configured_web_search_providers()) > 0
    llm_status = llm.provider_status()

    unavailable_features: list[str] = []
    if not web_ready:
        unavailable_features.append(
            "LinkedIn Public X-Ray, Instagram Public Discovery, and general Web Search require at least one Web Search API key (Google CSE, Brave Search, Serper, or Bing)."
        )
    if not llm_status["configured"]:
        unavailable_features.append(
            "AI LLM Query Expansion, AI Evidence Synthesis, and AI Outreach Personalization are unavailable without GEMINI_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY (deterministic rule-based mode remains available for diagnostics)."
        )

    return {
        "web_search_ready": web_ready,
        "llm_ready": llm_status["configured"],
        "llm_status": llm_status,
        "search_providers": search_providers,
        "keys": [k.model_dump() for k in key_infos],
        "unavailable_features": unavailable_features,
    }


@router.put("")
def save_integration_keys(payload: CredentialUpdateRequest) -> dict[str, Any]:
    # Only update non-empty keys or explicitly cleared keys provided in updates
    try:
        update_env_credentials(payload.updates)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return get_integrations_overview()


@router.post("/test")
async def test_integration(payload: TestIntegrationRequest) -> dict[str, Any]:
    settings = get_settings()
    if payload.kind == "search":
        registry = SearchProviderRegistry(settings)
        provider = registry.get(payload.name)
        if not provider:
            raise HTTPException(status_code=404, detail=f"Unknown search provider: {payload.name}")
        return await provider.test_connection()

    if payload.kind == "llm":
        llm = LLMClient(settings)
        if payload.name not in {"gemini", "openai", "anthropic"}:
            raise HTTPException(status_code=404, detail=f"Unknown LLM provider: {payload.name}")
        return await llm.test_connection(payload.name)

    raise HTTPException(status_code=400, detail="kind must be 'search' or 'llm'")
