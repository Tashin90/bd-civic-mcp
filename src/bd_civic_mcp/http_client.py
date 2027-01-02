"""Tiny stdlib-only JSON HTTP client with a TTL cache.

Kept deliberately small and mockable: tool handlers call :func:`fetch_json`,
and tests monkeypatch ``bd_civic_mcp.tools.fetch_json`` so no test ever
touches the network. Set ``BD_CIVIC_OFFLINE=1`` to force the offline
fallbacks (useful for demos and CI).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "bd-civic-mcp/0.2.0 (+https://github.com/Tashin90/bd-civic-mcp)"
DEFAULT_TIMEOUT = 8.0
DEFAULT_CACHE_TTL = 600.0  # 10 minutes

_cache: dict[str, tuple[float, Any]] = {}


class FetchError(OSError):
    """Raised when a remote JSON fetch fails for any reason."""


def clear_cache() -> None:
    """Drop all cached responses (mainly for tests)."""
    _cache.clear()


def fetch_json(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    cache_ttl: float = DEFAULT_CACHE_TTL,
) -> Any:
    """GET ``url`` and return parsed JSON, caching successful responses.

    Raises :class:`FetchError` on network errors, non-200 responses,
    invalid JSON, or when offline mode is forced via the environment.
    """
    if os.environ.get("BD_CIVIC_OFFLINE") == "1":
        raise FetchError("offline mode forced by BD_CIVIC_OFFLINE=1")

    now = time.monotonic()
    cached = _cache.get(url)
    if cached is not None and now - cached[0] < cache_ttl:
        return cached[1]

    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise FetchError(f"HTTP {response.status} for {url}")
            payload = json.loads(response.read().decode("utf-8"))
    except FetchError:
        raise
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        raise FetchError(f"failed to fetch {url}: {exc}") from exc

    if cache_ttl > 0:
        _cache[url] = (now, payload)
    return payload
