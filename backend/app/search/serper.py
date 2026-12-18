"""Serper.dev Google SERP Search API adapter."""

from __future__ import annotations

import httpx

from app.config import Settings, get_settings
from app.privacy.sanitizer import redact_secrets_for_log
from app.search.base import (
    ProviderAvailability,
    RawSearchResult,
    SearchProvider,
    SearchProviderError,
    infer_platform_from_url,
)


class SerperSearchProvider(SearchProvider):
    name = "serper"
    ENDPOINT = "https://google.serper.dev/search"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def availability(self) -> ProviderAvailability:
        key = self.settings.serper_api_key.strip()
        missing = [] if key else ["SERPER_API_KEY"]
        return ProviderAvailability(
            name=self.name,
            display_name="Serper Google Search API",
            category="web_search",
            configured=bool(key),
            requires_credentials=True,
            missing_credentials=missing,
            capabilities=["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"],
            setup_instructions="Create an API key at serper.dev and set SERPER_API_KEY.",
        )

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        official_domain: str = "",
        subreddits: list[str] | None = None,
    ) -> list[RawSearchResult]:
        avail = self.availability()
        if not avail.configured:
            raise SearchProviderError(
                self.name,
                "Serper Search missing SERPER_API_KEY.",
                missing_credentials=avail.missing_credentials,
            )

        num = max(1, min(limit, 20))
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                self.ENDPOINT,
                headers={
                    "X-API-KEY": self.settings.serper_api_key.strip(),
                    "Content-Type": "application/json",
                },
                json={"q": query, "num": num},
            )

        if resp.status_code >= 400:
            raise SearchProviderError(
                self.name,
                f"Serper returned HTTP {resp.status_code}: {redact_secrets_for_log(resp.text[:240])}",
                status_code=resp.status_code,
            )

        data = resp.json()
        organic = data.get("organic") or []
        results: list[RawSearchResult] = []
        for item in organic:
            url = item.get("link") or ""
            if not url:
                continue
            pub = item.get("date") or "Unknown"
            results.append(
                RawSearchResult(
                    source_url=url,
                    title=item.get("title") or "",
                    snippet=item.get("snippet") or "",
                    platform=infer_platform_from_url(url, official_domain),
                    provider_name=self.name,
                    search_query=query,
                    published_date=str(pub)[:32] if pub else "Unknown",
                )
            )
        return results
