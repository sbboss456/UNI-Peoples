"""YouTube Data API v3 adapter for public student vlogs & university experience creators."""

from __future__ import annotations

import httpx

from app.config import Settings, get_settings
from app.privacy.sanitizer import redact_secrets_for_log
from app.search.base import (
    ProviderAvailability,
    RawSearchResult,
    SearchProvider,
    SearchProviderError,
)


class YouTubeSearchProvider(SearchProvider):
    name = "youtube_api"
    ENDPOINT = "https://www.googleapis.com/youtube/v3/search"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def availability(self) -> ProviderAvailability:
        key = self.settings.youtube_api_key.strip()
        return ProviderAvailability(
            name=self.name,
            display_name="YouTube Data API v3",
            category="video",
            configured=bool(key),
            requires_credentials=True,
            missing_credentials=[] if key else ["YOUTUBE_API_KEY"],
            capabilities=["youtube_instagram"],
            setup_instructions="Enable YouTube Data API v3 in Google Cloud Console and configure YOUTUBE_API_KEY.",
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
                "YouTube Data API missing YOUTUBE_API_KEY.",
                missing_credentials=avail.missing_credentials,
            )

        max_results = max(1, min(limit, 15))
        params = {
            "key": self.settings.youtube_api_key.strip(),
            "part": "snippet",
            "type": "video",
            "q": query,
            "maxResults": str(max_results),
            "relevanceLanguage": "en",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(self.ENDPOINT, params=params)

        if resp.status_code >= 400:
            raise SearchProviderError(
                self.name,
                f"YouTube API error ({resp.status_code}): {redact_secrets_for_log(resp.text[:240])}",
                status_code=resp.status_code,
            )

        data = resp.json()
        results: list[RawSearchResult] = []
        for item in data.get("items") or []:
            vid = (item.get("id") or {}).get("videoId")
            if not vid:
                continue
            snip = item.get("snippet") or {}
            channel_title = snip.get("channelTitle") or ""
            pub = (snip.get("publishedAt") or "")[:10] or "Unknown"
            results.append(
                RawSearchResult(
                    source_url=f"https://www.youtube.com/watch?v={vid}",
                    title=snip.get("title") or "",
                    snippet=f"[YouTube Channel: {channel_title}] {snip.get('description') or ''}".strip(),
                    platform="YouTube",
                    provider_name=self.name,
                    search_query=query,
                    author_hint=channel_title,
                    published_date=pub,
                    extra_metadata={"channel_id": snip.get("channelId", "")},
                )
            )
        return results
