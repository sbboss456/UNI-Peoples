"""Official University Ambassador Page reader with strict robots.txt & rate-limit compliance."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.privacy.robots import RobotsPolicyChecker
from app.privacy.sanitizer import sanitize_text
from app.search.base import (
    ProviderAvailability,
    RawSearchResult,
    SearchProvider,
    SearchProviderError,
)


class OfficialUniversityPageProvider(SearchProvider):
    """Reads publicly accessible official university ambassador/buddy pages (robots.txt compliant)."""

    name = "official_university"

    def __init__(self, robots: RobotsPolicyChecker | None = None) -> None:
        self.robots = robots or RobotsPolicyChecker()

    def availability(self) -> ProviderAvailability:
        return ProviderAvailability(
            name=self.name,
            display_name="Official University Ambassador Pages",
            category="official",
            configured=True,
            requires_credentials=False,
            missing_credentials=[],
            capabilities=["ambassador"],
            setup_instructions=(
                "Respects robots.txt and rate limits. Add verified official ambassador/buddy page URLs to a "
                "university in the Universities catalog, or combine with Google/Brave Search for site:domain discovery."
            ),
        )

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        official_domain: str = "",
        subreddits: list[str] | None = None,
        ambassador_urls: list[str] | None = None,
    ) -> list[RawSearchResult]:
        urls = [u.strip() for u in (ambassador_urls or []) if u.strip()]
        if not urls:
            # No explicit official ambassador URLs configured for this university;
            # web search adapters handle site:<official_domain> discovery cleanly.
            return []

        results: list[RawSearchResult] = []
        headers = {"User-Agent": self.robots.user_agent}
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            for page_url in urls:
                allowed, reason = await self.robots.can_fetch(page_url, client)
                if not allowed:
                    raise SearchProviderError(self.name, f"Skipped {page_url}: {reason}")

                resp = await client.get(page_url, headers=headers)
                if resp.status_code in (401, 403, 429):
                    raise SearchProviderError(
                        self.name,
                        f"Access restricted on {page_url} (HTTP {resp.status_code}). Will not bypass.",
                        status_code=resp.status_code,
                    )
                if resp.status_code >= 400:
                    continue

                extracted = self._extract_public_ambassador_entries(page_url, resp.text, query, official_domain)
                results.extend(extracted)
                if len(results) >= limit:
                    break

        return results[:limit]

    def _extract_public_ambassador_entries(
        self,
        page_url: str,
        html: str,
        query: str,
        official_domain: str,
    ) -> list[RawSearchResult]:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "noscript"]):
            tag.decompose()

        page_title = sanitize_text(soup.title.string if soup.title and soup.title.string else "Official University Page")
        entries: list[RawSearchResult] = []
        seen_snippets: set[str] = set()

        # Look for structured card/article/list items mentioning student/ambassador/buddy/mentor
        keywords = ("ambassador", "buddy", "mentor", "student", "botschafter", "studierende", "master", "m.sc")
        candidates = soup.find_all(["article", "section", "div", "li"], limit=200)
        for node in candidates:
            # Skip huge wrapper containers
            text = sanitize_text(node.get_text(" ", strip=True))
            if len(text) < 40 or len(text) > 700:
                continue
            low = text.lower()
            if not any(kw in low for kw in keywords):
                continue
            if text in seen_snippets:
                continue
            seen_snippets.add(text)

            # Check for a specific sub-link on the same official domain
            link_url = page_url
            for a in node.find_all("a", href=True):
                href = urljoin(page_url, a["href"])
                parsed = urlparse(href)
                if parsed.scheme in {"http", "https"} and (
                    not official_domain or official_domain.lower() in parsed.netloc.lower()
                ):
                    link_url = href
                    break

            heading = node.find(["h2", "h3", "h4", "strong"])
            heading_text = sanitize_text(heading.get_text(" ", strip=True)) if heading else ""
            entries.append(
                RawSearchResult(
                    source_url=link_url,
                    title=heading_text or page_title,
                    snippet=text[:450],
                    platform="University Website",
                    provider_name=self.name,
                    search_query=query,
                    author_hint=heading_text,
                    published_date="Unknown",
                    extra_metadata={"source_page": page_url, "official_ambassador_page": True},
                )
            )
            if len(entries) >= 8:
                break

        # Fallback: extract page-level summary if page mentions ambassadors but had no card blocks
        if not entries:
            body_text = sanitize_text(soup.get_text(" ", strip=True))[:450]
            if body_text and any(kw in body_text.lower() for kw in keywords):
                entries.append(
                    RawSearchResult(
                        source_url=page_url,
                        title=page_title,
                        snippet=body_text,
                        platform="University Website",
                        provider_name=self.name,
                        search_query=query,
                        author_hint="",
                        published_date="Unknown",
                        extra_metadata={"source_page": page_url, "official_ambassador_page": True},
                    )
                )

        return entries
