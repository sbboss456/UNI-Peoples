"""Base contracts, shared platform classification, and error types for search providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from app.privacy.sanitizer import canonicalize_url, sanitize_text


class SearchProviderError(RuntimeError):
    """Structured error when a search provider fails, lacks credentials, or is rate-limited."""

    def __init__(
        self,
        provider_name: str,
        message: str,
        *,
        missing_credentials: list[str] | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider_name = provider_name
        self.missing_credentials = missing_credentials or []
        self.status_code = status_code


@dataclass
class ProviderAvailability:
    name: str
    display_name: str
    category: str  # web_search | community | code_portfolio | video | official
    configured: bool
    requires_credentials: bool
    missing_credentials: list[str]
    capabilities: list[str]
    setup_instructions: str


@dataclass
class RawSearchResult:
    source_url: str
    title: str
    snippet: str
    platform: str
    provider_name: str
    search_query: str
    author_hint: str = ""
    published_date: str = "Unknown"
    extra_metadata: dict[str, Any] = field(default_factory=dict)
    canonical_url: str = ""

    def __post_init__(self) -> None:
        self.source_url = (self.source_url or "").strip()
        self.canonical_url = canonicalize_url(self.source_url)
        self.title = sanitize_text(self.title)
        self.snippet = sanitize_text(self.snippet)
        self.author_hint = sanitize_text(self.author_hint)
        if not self.published_date:
            self.published_date = "Unknown"


def infer_platform_from_url(url: str, official_domain: str = "") -> str:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if "linkedin.com" in host:
        return "LinkedIn"
    if "reddit.com" in host:
        return "Reddit"
    if "youtube.com" in host or "youtu.be" in host:
        return "YouTube"
    if "instagram.com" in host:
        return "Instagram"
    if "github.com" in host or "github.io" in host:
        return "GitHub"
    if official_domain and (host == official_domain.lower() or host.endswith(f".{official_domain.lower()}")):
        return "University Website"
    return "Personal Website"


class SearchProvider(ABC):
    """Modular adapter contract for public search and discovery providers."""

    name: str

    @abstractmethod
    def availability(self) -> ProviderAvailability:
        """Return whether required API keys/credentials are present."""

    @abstractmethod
    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        official_domain: str = "",
        subreddits: list[str] | None = None,
    ) -> list[RawSearchResult]:
        """Execute a public search query and return normalized RawSearchResult items."""

    async def test_connection(self) -> dict[str, Any]:
        avail = self.availability()
        if not avail.configured:
            return {
                "ok": False,
                "provider": avail.name,
                "detail": f"Missing credentials: {', '.join(avail.missing_credentials)}",
            }
        try:
            results = await self.search("Technical University of Munich", limit=1)
            return {
                "ok": True,
                "provider": avail.name,
                "detail": f"Connected successfully ({len(results)} sample result(s) returned).",
            }
        except Exception as exc:
            return {
                "ok": False,
                "provider": avail.name,
                "detail": str(exc),
            }
