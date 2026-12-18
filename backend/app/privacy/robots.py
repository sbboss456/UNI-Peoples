"""Respectful robots.txt compliance and per-domain rate limiting for official public pages."""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


class RobotsPolicyChecker:
    """Fetches and caches robots.txt per domain, enforcing crawl-delay and allow rules."""

    def __init__(self, user_agent: str = "UniNetworkingResearchAgent/1.0") -> None:
        self.user_agent = user_agent
        self._parsers: dict[str, tuple[float, RobotFileParser | None]] = {}
        self._last_request_at: dict[str, float] = {}
        self._lock = asyncio.Lock()
        self._ttl_seconds = 3600.0
        self._default_min_delay = 1.2

    async def can_fetch(self, url: str, client: httpx.AsyncClient) -> tuple[bool, str]:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False, "Invalid HTTP/HTTPS URL"

        origin = f"{parsed.scheme}://{parsed.netloc}"
        now = time.monotonic()

        async with self._lock:
            cached = self._parsers.get(origin)
            parser: RobotFileParser | None
            if cached and (now - cached[0]) < self._ttl_seconds:
                parser = cached[1]
            else:
                parser = await self._load_robots(origin, client)
                self._parsers[origin] = (now, parser)

        if parser is None:
            # Conservative fail-open only when robots.txt does not exist (404),
            # whereas 403/network block is stored as disallow-parser by _load_robots.
            return True, "No robots.txt found (404)"

        allowed = parser.can_fetch(self.user_agent, url)
        if not allowed:
            return False, f"Disallowed by {origin}/robots.txt"

        delay = parser.crawl_delay(self.user_agent) or self._default_min_delay
        delay = max(float(delay), self._default_min_delay)

        async with self._lock:
            last = self._last_request_at.get(origin, 0.0)
            wait_for = delay - (time.monotonic() - last)
            if wait_for > 0:
                await asyncio.sleep(min(wait_for, 5.0))
            self._last_request_at[origin] = time.monotonic()

        return True, "Allowed by robots.txt"

    async def _load_robots(self, origin: str, client: httpx.AsyncClient) -> RobotFileParser | None:
        robots_url = f"{origin}/robots.txt"
        try:
            resp = await client.get(
                robots_url,
                headers={"User-Agent": self.user_agent},
                timeout=8.0,
                follow_redirects=True,
            )
            if resp.status_code == 404:
                return None
            rp = RobotFileParser()
            if resp.status_code >= 400:
                # Respect refusal / rate-limiting on robots.txt by disallowing crawl
                rp.parse(["User-agent: *", "Disallow: /"])
                return rp
            rp.parse(resp.text.splitlines())
            return rp
        except Exception:
            rp = RobotFileParser()
            rp.parse(["User-agent: *", "Disallow: /"])
            return rp
