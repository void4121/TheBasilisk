"""Reference plugin. Copy this folder to start a new plugin. Import ONLY from app.sdk."""
import asyncio
import ipaddress
import re
import socket

from app.sdk import EdgeOut, EntityOut, LogLine, action, transform


@transform(id="email_to_domain", name="Email -> Domain", input_types=["email"], output_types=["domain"],
           passive=True, description="Extracts the domain part of an email address (offline).")
async def email_to_domain(inputs, options):
    for e in inputs:
        if "@" in e.value:
            domain = e.value.rsplit("@", 1)[1].lower()
            yield EntityOut("domain", domain)
            yield EdgeOut(e.type, e.value, "domain", domain, "belongs_to")


@transform(id="domain_to_ip", name="Domain -> IP (DNS A/AAAA)", input_types=["domain", "host"],
           output_types=["ip"], passive=False,
           description="Resolves the name through your configured DNS resolver. Marked active, so it is scope-checked.")
async def domain_to_ip(inputs, options):
    loop = asyncio.get_running_loop()
    for e in inputs:
        try:
            infos = await loop.getaddrinfo(e.value, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            yield LogLine(f"{e.value}: no address ({exc.strerror})", "stderr")  # shown live in the Jobs panel
            continue
        for ip in sorted({i[4][0] for i in infos}):
            yield EntityOut("ip", ip)
            yield EdgeOut(e.type, e.value, "ip", ip, "resolves_to")


# --- UI action used by the "Bulk import" tab (frontend/index.tsx). Pure text parsing: touches no target. ---
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL = re.compile(r"\bhttps?://[^\s\"'<>]+", re.I)
_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")
_DOMAIN = re.compile(r"\b(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,}\b")
MAX_TEXT = 200_000


@action(id="extract", description="Find emails, URLs, IPs/netblocks and domains in pasted text.")
async def extract(params):
    text = str(params.get("text", ""))
    if len(text) > MAX_TEXT:
        raise ValueError(f"text too long (max {MAX_TEXT} characters)")
    found: dict[tuple[str, str], None] = {}
    emails = _EMAIL.findall(text)
    urls = _URL.findall(text)
    for m in emails:
        found[("email", m.lower())] = None
    for m in urls:
        found[("url", m.rstrip(".,;)"))] = None
    for m in _IP.findall(text):
        try:
            ipaddress.ip_network(m, strict=False)
        except ValueError:
            continue
        found[("netblock" if "/" in m else "ip", m)] = None
    rest = _URL.sub(" ", _EMAIL.sub(" ", text))
    for m in _DOMAIN.findall(rest):
        if not _IP.fullmatch(m):
            found[("domain", m.lower())] = None
    return {"entities": [{"type": t, "value": v} for t, v in found]}
