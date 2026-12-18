"""Modular search provider registry and routing by platform capability."""

from __future__ import annotations

from app.config import Settings, get_settings
from app.search.base import ProviderAvailability, SearchProvider
from app.search.bing import BingSearchProvider
from app.search.brave import BraveSearchProvider
from app.search.github import GitHubSearchProvider
from app.search.google_cse import GoogleCseProvider
from app.search.reddit import RedditSearchProvider
from app.search.serper import SerperSearchProvider
from app.search.university_pages import OfficialUniversityPageProvider
from app.search.youtube import YouTubeSearchProvider


class SearchProviderRegistry:
    """Discovers and routes to configured modular search providers."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._providers: dict[str, SearchProvider] = {
            "google_cse": GoogleCseProvider(self.settings),
            "brave_search": BraveSearchProvider(self.settings),
            "bing_search": BingSearchProvider(self.settings),
            "serper": SerperSearchProvider(self.settings),
            "reddit_public": RedditSearchProvider(self.settings),
            "github_public": GitHubSearchProvider(self.settings),
            "youtube_api": YouTubeSearchProvider(self.settings),
            "official_university": OfficialUniversityPageProvider(),
        }

    def all_providers(self) -> list[SearchProvider]:
        return list(self._providers.values())

    def get(self, name: str) -> SearchProvider | None:
        return self._providers.get(name)

    def list_statuses(self) -> list[ProviderAvailability]:
        return [p.availability() for p in self._providers.values()]

    def configured_web_search_providers(self) -> list[SearchProvider]:
        """Return general web search providers that currently have valid credentials."""
        order = ["google_cse", "brave_search", "serper", "bing_search"]
        out: list[SearchProvider] = []
        for name in order:
            prov = self._providers[name]
            if prov.availability().configured:
                out.append(prov)
        return out

    def select_provider_for_platform(self, platform_category: str) -> tuple[SearchProvider | None, str]:
        """Select the best available search provider for a query's platform category.

        Returns (provider, reason_if_unavailable).
        """
        web_providers = self.configured_web_search_providers()

        if platform_category == "linkedin":
            if web_providers:
                return web_providers[0], ""
            return None, (
                "LinkedIn public X-Ray discovery requires a configured Web Search API "
                "(Google CSE, Brave Search, Serper, or Bing Search)."
            )

        if platform_category == "ambassador":
            if web_providers:
                return web_providers[0], ""
            return self._providers["official_university"], ""

        if platform_category == "reddit":
            if self._providers["reddit_public"].availability().configured:
                return self._providers["reddit_public"], ""
            if web_providers:
                return web_providers[0], ""
            return self._providers["reddit_public"], ""

        if platform_category == "github_portfolio":
            if web_providers:
                return web_providers[0], ""
            return self._providers["github_public"], ""

        if platform_category == "youtube_instagram":
            if self._providers["youtube_api"].availability().configured:
                return self._providers["youtube_api"], ""
            if web_providers:
                return web_providers[0], ""
            return None, (
                "YouTube/Instagram discovery requires YOUTUBE_API_KEY or a Web Search API "
                "(Google CSE, Brave Search, Serper, or Bing Search)."
            )

        if web_providers:
            return web_providers[0], ""
        return None, "No Web Search provider configured."
