"""Outbound HTTP for plugins, exposed as `app.sdk.fetch` (ADR 0013).

Plugins that query public data sources (certificate logs, RDAP, passive DNS...) use this instead of their own
HTTP code, so every request gets the same guard rails: http/https only, a timeout, a response-size cap, polite
retries on 429/5xx, a per-host concurrency limit, and a generic User-Agent that identifies nothing about the user.
Failures raise FetchError with a short, loggable message (never the response body).
"""
import asyncio
import json
from typing import Any
from urllib.parse import urlsplit

import httpx

USER_AGENT = "osint-platform/0.3 (+self-hosted research tool)"
MAX_BYTES = 16 * 1024 * 1024
PER_HOST = 4                      # concurrent requests to one host
_sems: dict[tuple[int, str], asyncio.Semaphore] = {}
_transport: httpx.AsyncBaseTransport | None = None   # tests install an httpx.MockTransport here


class FetchError(Exception):
    """A request failed (network, status, size, bad JSON). `status` is the HTTP status or None."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _sem(host: str) -> asyncio.Semaphore:
    key = (id(asyncio.get_running_loop()), host)  # semaphores belong to one event loop
    sem = _sems.get(key)
    if sem is None:
        sem = _sems[key] = asyncio.Semaphore(PER_HOST)
    return sem


async def fetch(url: str, *, params: Any = None, headers: dict[str, str] | None = None,
                as_json: bool = True, timeout: float = 25.0, retries: int = 2, max_bytes: int = MAX_BYTES,
                ok_status: tuple[int, ...] = (200,), as_bytes: bool = False) -> Any:
    """GET `url` and return parsed JSON (default), text (as_json=False) or raw bytes (as_bytes=True, e.g. a PDF
    to hand to a tool; ADR 0017).

    Retries `retries` times on network errors, 429 and 5xx (with backoff). A status outside `ok_status`
    raises FetchError (e.g. pass ok_status=(200, 404) to treat "not found" as an answer; then {} / "" is returned).
    """
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise FetchError(f"refused URL {url!r}: only http(s)")
    timeout = min(max(float(timeout), 1.0), 120.0)
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json" if as_json and not as_bytes else "*/*", **(headers or {})}
    last = "no attempt"
    for attempt in range(retries + 1):
        if attempt:
            await asyncio.sleep(min(2 ** attempt, 10))
        try:
            async with _sem(parts.hostname):
                async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, max_redirects=5,
                                             transport=_transport) as client:
                    async with client.stream("GET", url, params=params, headers=hdrs) as resp:
                        if resp.status_code == 429 or resp.status_code >= 500:
                            last = f"HTTP {resp.status_code} from {parts.hostname}"
                            continue
                        if resp.status_code not in ok_status:
                            raise FetchError(f"HTTP {resp.status_code} from {parts.hostname}", resp.status_code)
                        body = bytearray()
                        async for chunk in resp.aiter_bytes():
                            body += chunk
                            if len(body) > max_bytes:
                                raise FetchError(f"response from {parts.hostname} larger than {max_bytes} bytes")
                        status = resp.status_code
        except httpx.HTTPError as exc:
            last = f"{type(exc).__name__} contacting {parts.hostname}"
            continue
        if as_bytes:
            return bytes(body) if status == 200 else b""
        text = body.decode("utf-8", "replace")
        if status != 200:
            return {} if as_json else ""
        if not as_json:
            return text
        try:
            return json.loads(text) if text.strip() else {}
        except ValueError:
            raise FetchError(f"{parts.hostname} returned invalid JSON") from None
    raise FetchError(last)
