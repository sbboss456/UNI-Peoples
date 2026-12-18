"""GitHub Public REST API adapter for discovering student/alumni developer bios and portfolios."""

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


class GitHubSearchProvider(SearchProvider):
    name = "github_public"
    SEARCH_USERS_URL = "https://api.github.com/search/users"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def availability(self) -> ProviderAvailability:
        has_token = bool(self.settings.github_token.strip())
        return ProviderAvailability(
            name=self.name,
            display_name="GitHub Public Profile API",
            category="code_portfolio",
            configured=True,
            requires_credentials=False,
            missing_credentials=[] if has_token else ["GITHUB_TOKEN (optional, increases rate limit)"],
            capabilities=["github_portfolio"],
            setup_instructions=(
                "Uses GitHub's official public Search API. Optionally add GITHUB_TOKEN for higher rate limits (30 req/min)."
            ),
        )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "UniNetworkingResearchAgent/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        token = self.settings.github_token.strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        official_domain: str = "",
        subreddits: list[str] | None = None,
    ) -> list[RawSearchResult]:
        per_page = max(1, min(limit, 8))
        headers = self._headers()

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                self.SEARCH_USERS_URL,
                headers=headers,
                params={"q": f"{query} in:bio", "per_page": str(per_page)},
            )
            if resp.status_code == 403 or resp.status_code == 429:
                raise SearchProviderError(
                    self.name,
                    f"GitHub API rate limit reached ({resp.status_code}). Configure GITHUB_TOKEN to increase limits.",
                    status_code=resp.status_code,
                )
            if resp.status_code >= 400:
                raise SearchProviderError(
                    self.name,
                    f"GitHub API error ({resp.status_code}): {redact_secrets_for_log(resp.text[:240])}",
                    status_code=resp.status_code,
                )

            data = resp.json()
            items = data.get("items") or []
            results: list[RawSearchResult] = []
            for item in items[:per_page]:
                login = item.get("login") or ""
                if not login:
                    continue
                user_resp = await client.get(f"https://api.github.com/users/{login}", headers=headers)
                if user_resp.status_code >= 400:
                    continue
                u = user_resp.json()
                # Privacy: intentionally ignore u.get("email")
                display_name = (u.get("name") or login).strip()
                bio = (u.get("bio") or "").strip()
                company = (u.get("company") or "").strip()
                location = (u.get("location") or "").strip()
                blog = (u.get("blog") or "").strip()
                updated = (u.get("updated_at") or "")[:10] or "Unknown"

                parts = [p for p in [bio, f"Affiliation: {company}" if company else "", f"Location: {location}" if location else "", f"Portfolio: {blog}" if blog else ""] if p]
                snippet = " | ".join(parts) if parts else f"GitHub profile @{login}"

                results.append(
                    RawSearchResult(
                        source_url=u.get("html_url") or f"https://github.com/{login}",
                        title=f"{display_name} (@{login}) - GitHub",
                        snippet=snippet,
                        platform="GitHub",
                        provider_name=self.name,
                        search_query=query,
                        author_hint=display_name,
                        published_date=updated,
                        extra_metadata={
                            "login": login,
                            "blog": blog,
                            "company": company,
                            "location": location,
                        },
                    )
                )
        return results
