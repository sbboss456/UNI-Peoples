"""Google Programmable Search (Custom Search JSON API) adapter."""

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


class GoogleCseProvider(SearchProvider):
    name = "google_cse"
    ENDPOINT = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def availability(self) -> ProviderAvailability:
        missing: list[str] = []
        if not self.settings.google_cse_api_key.strip():
            missing.append("GOOGLE_CSE_API_KEY")
        if not self.settings.google_cse_cx.strip():
            missing.append("GOOGLE_CSE_CX")
        return ProviderAvailability(
            name=self.name,
            display_name="Google Programmable Search (CSE)",
            category="web_search",
            configured=len(missing) == 0,
            requires_credentials=True,
            missing_credentials=missing,
            capabilities=["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"],
            setup_instructions=(
                "Create a Programmable Search Engine in Google CSE (enable 'Search the entire web'), "
                "enable the Custom Search API in Google Cloud Console, and provide GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX."
            ),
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
                f"Google CSE missing credentials: {', '.join(avail.missing_credentials)}",
                missing_credentials=avail.missing_credentials,
            )

        num = max(1, min(limit, 10))
        params = {
            "key": self.settings.google_cse_api_key.strip(),
            "cx": self.settings.google_cse_cx.strip(),
            "q": query,
            "num": num,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(self.ENDPOINT, params=params)

        if resp.status_code >= 400:
            raise SearchProviderError(
                self.name,
                f"Google CSE returned HTTP {resp.status_code}: {redact_secrets_for_log(resp.text[:240])}",
                status_code=resp.status_code,
            )

        data = resp.json()
        items = data.get("items") or []
        results: list[RawSearchResult] = []
        for item in items:
            link = item.get("link") or ""
            if not link:
                continue
            metatags = (item.get("pagemap") or {}).get("metatags") or []
            pub_date = "Unknown"
            author_hint = ""
            if metatags and isinstance(metatags[0], dict):
                m = metatags[0]
                pub_date = (
                    m.get("article:published_time")
                    or m.get("og:updated_time")
                    or m.get("date")
                    or "Unknown"
                )
                author_hint = m.get("author") or m.get("profile:username") or ""
            results.append(
                RawSearchResult(
                    source_url=link,
                    title=item.get("title") or "",
                    snippet=item.get("snippet") or "",
                    platform=infer_platform_from_url(link, official_domain),
                    provider_name=self.name,
                    search_query=query,
                    author_hint=author_hint,
                    published_date=str(pub_date)[:32] if pub_date else "Unknown",
                    extra_metadata={"displayLink": item.get("displayLink", "")},
                )
            )
        return results
