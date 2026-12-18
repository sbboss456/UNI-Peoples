"""Brave Search API adapter."""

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


class BraveSearchProvider(SearchProvider):
    name = "brave_search"
    ENDPOINT = "https://api.search.brave.com/res/v1/web/search"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def availability(self) -> ProviderAvailability:
        key = self.settings.brave_search_api_key.strip()
        missing = [] if key else ["BRAVE_SEARCH_API_KEY"]
        return ProviderAvailability(
            name=self.name,
            display_name="Brave Search API",
            category="web_search",
            configured=bool(key),
            requires_credentials=True,
            missing_credentials=missing,
            capabilities=["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"],
            setup_instructions="Sign up at api.search.brave.com and configure BRAVE_SEARCH_API_KEY.",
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
                "Brave Search API missing BRAVE_SEARCH_API_KEY.",
                missing_credentials=avail.missing_credentials,
            )

        count = max(1, min(limit, 20))
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": self.settings.brave_search_api_key.strip(),
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                self.ENDPOINT,
                headers=headers,
                params={"q": query, "count": count},
            )

        if resp.status_code >= 400:
            raise SearchProviderError(
                self.name,
                f"Brave Search returned HTTP {resp.status_code}: {redact_secrets_for_log(resp.text[:240])}",
                status_code=resp.status_code,
            )

        data = resp.json()
        web_items = (data.get("web") or {}).get("results") or []
        results: list[RawSearchResult] = []
        for item in web_items:
            url = item.get("url") or ""
            if not url:
                continue
            pub = item.get("page_age") or item.get("age") or "Unknown"
            results.append(
                RawSearchResult(
                    source_url=url,
                    title=item.get("title") or "",
                    snippet=item.get("description") or "",
                    platform=infer_platform_from_url(url, official_domain),
                    provider_name=self.name,
                    search_query=query,
                    published_date=str(pub)[:32] if pub else "Unknown",
                )
            )
        return results
