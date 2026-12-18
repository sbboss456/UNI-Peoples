"""Bing Web Search API adapter."""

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


class BingSearchProvider(SearchProvider):
    name = "bing_search"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def availability(self) -> ProviderAvailability:
        key = self.settings.bing_search_api_key.strip()
        missing = [] if key else ["BING_SEARCH_API_KEY"]
        return ProviderAvailability(
            name=self.name,
            display_name="Bing Web Search API",
            category="web_search",
            configured=bool(key),
            requires_credentials=True,
            missing_credentials=missing,
            capabilities=["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"],
            setup_instructions="Create an Azure Bing Search resource and configure BING_SEARCH_API_KEY.",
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
                "Bing Web Search missing BING_SEARCH_API_KEY.",
                missing_credentials=avail.missing_credentials,
            )

        count = max(1, min(limit, 20))
        endpoint = self.settings.bing_search_endpoint.strip() or "https://api.bing.microsoft.com/v7.0/search"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                endpoint,
                headers={"Ocp-Apim-Subscription-Key": self.settings.bing_search_api_key.strip()},
                params={"q": query, "count": count},
            )

        if resp.status_code >= 400:
            raise SearchProviderError(
                self.name,
                f"Bing Search returned HTTP {resp.status_code}: {redact_secrets_for_log(resp.text[:240])}",
                status_code=resp.status_code,
            )

        data = resp.json()
        pages = (data.get("webPages") or {}).get("value") or []
        results: list[RawSearchResult] = []
        for item in pages:
            url = item.get("url") or ""
            if not url:
                continue
            pub = item.get("datePublished") or item.get("dateLastCrawled") or "Unknown"
            results.append(
                RawSearchResult(
                    source_url=url,
                    title=item.get("name") or "",
                    snippet=item.get("snippet") or "",
                    platform=infer_platform_from_url(url, official_domain),
                    provider_name=self.name,
                    search_query=query,
                    published_date=str(pub)[:32] if pub else "Unknown",
                )
            )
        return results
