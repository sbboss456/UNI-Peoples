"""Reddit authorized API & public read-only JSON search adapter."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import re
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.privacy.sanitizer import redact_secrets_for_log
from app.search.base import (
    ProviderAvailability,
    RawSearchResult,
    SearchProvider,
    SearchProviderError,
)

DEFAULT_GERMAN_STUDY_SUBREDDITS = [
    "masters_germany",
    "studying_in_germany",
    "germany",
    "Indians_StudyAbroad",
]


class RedditSearchProvider(SearchProvider):
    name = "reddit_public"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._oauth_token: str | None = None
        self._token_expires_at: float = 0.0

    def availability(self) -> ProviderAvailability:
        has_oauth = bool(
            self.settings.reddit_client_id.strip() and self.settings.reddit_client_secret.strip()
        )
        return ProviderAvailability(
            name=self.name,
            display_name="Reddit Official OAuth API",
            category="community",
            configured=has_oauth,
            requires_credentials=True,
            missing_credentials=[] if has_oauth else ["REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET"],
            capabilities=["reddit"],
            setup_instructions=(
                "Create a Reddit 'script' app at reddit.com/prefs/apps and configure REDDIT_CLIENT_ID and "
                "REDDIT_CLIENT_SECRET (recommended; Reddit often blocks unauthenticated JSON requests with HTTP 403). "
                "If unconfigured, Web Search providers automatically handle site:reddit.com queries when available."
            ),
        )

    async def _get_oauth_token(self, client: httpx.AsyncClient) -> str | None:
        cid = self.settings.reddit_client_id.strip()
        csec = self.settings.reddit_client_secret.strip()
        if not cid or not csec:
            return None
        now = datetime.now(timezone.utc).timestamp()
        if self._oauth_token and now < self._token_expires_at - 30:
            return self._oauth_token
        resp = await client.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(cid, csec),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": self.settings.reddit_user_agent},
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise SearchProviderError(
                self.name,
                f"Reddit OAuth error ({resp.status_code}): {redact_secrets_for_log(resp.text[:200])}",
                status_code=resp.status_code,
            )
        token_data = resp.json()
        self._oauth_token = token_data.get("access_token")
        expires_in = float(token_data.get("expires_in", 3600))
        self._token_expires_at = now + expires_in
        return self._oauth_token

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        official_domain: str = "",
        subreddits: list[str] | None = None,
    ) -> list[RawSearchResult]:
        target_subs = subreddits or DEFAULT_GERMAN_STUDY_SUBREDDITS
        per_sub_limit = max(2, min(limit, 10))
        ua = self.settings.reddit_user_agent.strip() or "UniNetworkingResearchAgent/1.0"
        clean_query = re.sub(r"\bsite:reddit\.com\s*", "", query, flags=re.IGNORECASE).strip()
        clean_query = re.sub(r"\(?\br/[A-Za-z0-9_]+(?:\s+OR\s+r/[A-Za-z0-9_]+)*\)?", "", clean_query, flags=re.IGNORECASE).strip() or query

        results: list[RawSearchResult] = []
        seen_urls: set[str] = set()

        async with httpx.AsyncClient(timeout=18.0, follow_redirects=True) as client:
            token = await self._get_oauth_token(client)
            # Search combined relevant subreddits cleanly using multi-sub syntax or top subreddits
            sub_list = [s.strip().removeprefix("r/") for s in target_subs if s.strip()][:4]
            if not sub_list:
                sub_list = DEFAULT_GERMAN_STUDY_SUBREDDITS

            for sub in sub_list:
                if token:
                    url = f"https://oauth.reddit.com/r/{sub}/search"
                    headers = {"Authorization": f"Bearer {token}", "User-Agent": ua}
                else:
                    url = f"https://www.reddit.com/r/{sub}/search.json"
                    headers = {"User-Agent": ua, "Accept": "application/json"}

                params = {
                    "q": clean_query,
                    "restrict_sr": "1",
                    "sort": "relevance",
                    "t": "year",
                    "limit": str(per_sub_limit),
                }
                resp = await client.get(url, headers=headers, params=params)
                if resp.status_code in (401, 403, 429):
                    raise SearchProviderError(
                        self.name,
                        f"Reddit returned HTTP {resp.status_code} for r/{sub}. "
                        "Configure REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET for reliable authorized access.",
                        status_code=resp.status_code,
                    )
                if resp.status_code >= 400:
                    continue

                payload: dict[str, Any] = resp.json()
                children = (payload.get("data") or {}).get("children") or []
                for child in children:
                    post = child.get("data") or {}
                    author = (post.get("author") or "").strip()
                    if not author or author in {"[deleted]", "[removed]", "AutoModerator"}:
                        continue
                    permalink = post.get("permalink") or ""
                    if not permalink:
                        continue
                    full_url = f"https://www.reddit.com{permalink}"
                    if full_url in seen_urls:
                        continue
                    seen_urls.add(full_url)

                    created_utc = post.get("created_utc")
                    pub_date = "Unknown"
                    if isinstance(created_utc, (int, float)) and created_utc > 0:
                        pub_date = datetime.fromtimestamp(created_utc, tz=timezone.utc).strftime("%Y-%m-%d")

                    title = post.get("title") or ""
                    selftext = (post.get("selftext") or "").replace("\n", " ").strip()
                    snippet_body = selftext[:320] if selftext else title
                    snippet = f"[r/{sub} by u/{author}] {title} — {snippet_body}".strip(" —")

                    results.append(
                        RawSearchResult(
                            source_url=full_url,
                            title=title,
                            snippet=snippet,
                            platform="Reddit",
                            provider_name=self.name,
                            search_query=query,
                            author_hint=f"u/{author}",
                            published_date=pub_date,
                            extra_metadata={
                                "subreddit": sub,
                                "author": author,
                                "score": post.get("score", 0),
                                "num_comments": post.get("num_comments", 0),
                            },
                        )
                    )
                # Respectful pacing between public requests
                await asyncio.sleep(0.5)

        return results[:limit]
