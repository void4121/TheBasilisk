"""Web capture as evidence (ADR 0018): save what a page showed, when, with hashes, for a report.

One capture = up to three evidence files sharing a capture id:
  *.html           the page as served (plain HTTP GET), or as rendered by Chromium when it is installed
  *.png            full-window screenshot by headless Chromium (skipped, with a note, when Chromium is missing)
  *.manifest.json  url, final url, HTTP status, time (UTC), method, tool versions and the SHA-256 of each file
The page is visited the way a browser would visit it, once, when the analyst asks for it. It is NOT scope-checked:
captures are for public pages (profiles, posts, news), see the ADR. Only http(s) URLs are accepted.
"""
import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from . import http
from .sdk import ProcessError, run_process  # via sdk: process.py and sdk.py import each other
from .tools import which

CHROMIUMS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")
TIMEOUT = 45.0
MAX_HTML = 15 * 1024 * 1024
WINDOW = "1366,2400"
KEEP_HEADERS = ("content-type", "server", "last-modified", "date", "x-robots-tag")


class CaptureError(Exception):
    """User-facing reason a capture failed."""


def check_url(url: str) -> str:
    url = url.strip()
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or url.startswith("-") or any(c.isspace() for c in url):
        raise CaptureError("only http:// and https:// URLs can be captured")
    return url


def chromium() -> str | None:
    """Name of an installed Chromium/Chrome, or None."""
    return next((c for c in CHROMIUMS if which(c)), None)


def _chrome_argv(prog: str, profile: str, *extra: str) -> list[str]:
    argv = [prog, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
            "--mute-audio", f"--user-data-dir={profile}", f"--window-size={WINDOW}", "--virtual-time-budget=8000"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        argv.append("--no-sandbox")  # Chromium refuses to run as root otherwise
    return argv + list(extra)


async def _run(argv: list[str], keep_stdout: bool) -> tuple[int | None, str]:
    proc = run_process(argv, allow={argv[0]})
    out: list[str] = []

    async def go() -> None:
        size = 0
        async for ln in proc:
            if keep_stdout and ln.stream == "stdout" and size < MAX_HTML:
                out.append(ln.text)
                size += len(ln.text)

    await asyncio.wait_for(go(), TIMEOUT)
    return proc.returncode, "\n".join(out)


async def _http_get(url: str) -> dict:
    """Plain GET: status, final URL, a few headers, body (capped)."""
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, max_redirects=8, transport=http._transport) as client:
        async with client.stream("GET", url, headers={"User-Agent": http.USER_AGENT, "Accept": "text/html,*/*"}) as r:
            body = bytearray()
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > MAX_HTML:
                    break
            return {"status": r.status_code, "final_url": str(r.url), "body": bytes(body[:MAX_HTML]),
                    "headers": {k: v for k, v in r.headers.items() if k.lower() in KEEP_HEADERS}}


def _stem(url: str, when: datetime) -> str:
    host = re.sub(r"[^a-z0-9.-]+", "-", (urlsplit(url).hostname or "page").lower())[:60]
    return f"capture-{host}-{when.strftime('%Y%m%d-%H%M%S')}"


async def capture(url: str) -> dict:
    """Visit `url` and return {"capture_id", "files": [(filename, bytes, part)], "meta": {...}, "warnings": [...]}.
    Raises CaptureError when nothing at all could be saved."""
    url = check_url(url)
    when = datetime.now(timezone.utc)
    cid, stem, warnings = uuid.uuid4().hex[:12], _stem(url, when), []
    files: list[tuple[str, bytes, str]] = []
    meta: dict = {"url": url, "captured_at": when.isoformat(timespec="seconds"), "capture_id": cid, "user_agent": http.USER_AGENT}
    try:
        got = await _http_get(url)
        meta |= {"status": got["status"], "final_url": got["final_url"], "headers": got["headers"]}
        html_bytes = got["body"]
    except httpx.HTTPError as exc:
        warnings.append(f"HTTP request failed: {type(exc).__name__}")
        html_bytes = b""
    prog = chromium()
    if prog:
        profile = tempfile.mkdtemp(prefix="osint-capture-")
        try:
            shot = Path(profile) / "shot.png"
            code, _ = await _run(_chrome_argv(prog, profile, f"--screenshot={shot}", url), keep_stdout=False)
            if shot.exists() and shot.stat().st_size:
                files.append((f"{stem}.png", shot.read_bytes(), "screenshot"))
            else:
                warnings.append(f"{prog} made no screenshot (exit code {code})")
            code, dom = await _run(_chrome_argv(prog, profile, "--dump-dom", url), keep_stdout=True)
            if dom.strip():
                html_bytes, meta["html_source"] = dom.encode(), f"{prog} --dump-dom (rendered page)"
        except (ProcessError, asyncio.TimeoutError) as exc:
            warnings.append(f"{prog}: {'timed out' if isinstance(exc, asyncio.TimeoutError) else exc}")
        finally:
            shutil.rmtree(profile, ignore_errors=True)
    else:
        warnings.append("no screenshot: Chromium is not installed (sudo apt install chromium)")
    if html_bytes:
        meta.setdefault("html_source", "HTTP GET (as served)")
        files.insert(0, (f"{stem}.html", html_bytes, "html"))
    if not files:
        raise CaptureError("; ".join(warnings) or "nothing could be captured")
    meta["files"] = [{"name": n, "part": part, "size": len(b), "sha256": hashlib.sha256(b).hexdigest()} for n, b, part in files]
    meta["warnings"] = warnings
    meta["tool"] = prog or ""
    files.append((f"{stem}.manifest.json", json.dumps(meta, indent=2).encode(), "manifest"))
    return {"capture_id": cid, "files": files, "meta": meta, "warnings": warnings}
