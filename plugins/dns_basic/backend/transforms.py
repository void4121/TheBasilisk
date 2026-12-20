"""Reference plugin. Copy this folder to start a new plugin. Import ONLY from app.sdk."""
import asyncio
import socket

from app.sdk import EdgeOut, EntityOut, LogLine, transform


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
