"""Light ACTIVE probe of one IP (ported from ReconUI): TCP connect to common ports, then a banner, TLS certificate
or HTTP response for each open port. No exploits, no logins, no fuzzing. Only used by the scope-checked
`probe` transform."""
import asyncio
import re
import ssl
import tempfile
from pathlib import Path

from .common import SERVICES

TOP_PORTS = [21, 22, 23, 25, 53, 80, 110, 111, 135, 139, 143, 161, 389, 443, 445, 465, 587, 631, 993, 995, 1433,
             1521, 1723, 2049, 2375, 3000, 3306, 3389, 5000, 5432, 5601, 5900, 5985, 6379, 7001, 8000, 8008, 8080,
             8081, 8443, 8888, 9000, 9090, 9200, 9443, 10000, 11211, 27017]
TLS_PORTS = {443, 465, 993, 995, 8443, 9443}
HTTP_PORTS = {80, 3000, 5000, 5601, 8000, 8008, 8080, 8081, 8888, 9000, 9090, 9200, 10000}
UA = "Mozilla/5.0 (compatible; osint-platform probe)"


def parse_ports(text: str) -> list[int]:
    """'22,80,8000-8010' -> sorted ports (max 1024 of them). Raises ValueError."""
    out: set[int] = set()
    for part in re.split(r"[\s,]+", (text or "").strip()):
        if not part:
            continue
        a, _, b = part.partition("-")
        if not a.isdigit() or (b and not b.isdigit()):
            raise ValueError(f"bad port {part!r}")
        lo, hi = int(a), int(b or a)
        if not (1 <= lo <= hi <= 65535):
            raise ValueError(f"port out of range: {part!r}")
        out.update(range(lo, hi + 1))
    if len(out) > 1024:
        raise ValueError("at most 1024 ports per probe")
    return sorted(out)


def _decode_cert(der: bytes) -> dict:
    """Certificate fields without third-party libraries (uses CPython's internal decoder; best effort)."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "c.pem"
        p.write_text(ssl.DER_cert_to_PEM_cert(der))
        try:
            c = ssl._ssl._test_decode_cert(str(p))  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - odd certificates must not break the probe
            return {}
    flat = lambda r: {k: v for t in r for k, v in t}  # noqa: E731
    return {"subject": flat(c.get("subject", ())), "issuer": flat(c.get("issuer", ())), "not_after": c.get("notAfter", ""),
            "sans": [v for k, v in c.get("subjectAltName", ()) if k == "DNS"]}


def _ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # we want to SEE the certificate, not trust it
    return ctx


async def _open(ip: str, port: int, timeout: float, tls: bool = False):
    return await asyncio.wait_for(asyncio.open_connection(ip, port, ssl=_ctx() if tls else None,
                                                          server_hostname=ip if tls else None), timeout)


async def _close(w) -> None:
    w.close()
    try:
        await asyncio.wait_for(w.wait_closed(), 2)
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        pass


async def tls_info(ip: str, port: int, timeout: float) -> dict:
    try:
        _, w = await _open(ip, port, timeout, tls=True)
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        return {}
    obj = w.get_extra_info("ssl_object")
    info = _decode_cert(obj.getpeercert(binary_form=True)) if obj else {}
    info["tls_version"] = obj.version() if obj else None
    await _close(w)
    return info


async def http_probe(ip: str, port: int, tls: bool, timeout: float) -> dict:
    try:
        r, w = await _open(ip, port, timeout, tls)
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        return {}
    data = b""
    try:
        w.write(f"GET / HTTP/1.0\r\nHost: {ip}\r\nUser-Agent: {UA}\r\nAccept: */*\r\nConnection: close\r\n\r\n".encode())
        await w.drain()
        while len(data) < 65536:
            chunk = await asyncio.wait_for(r.read(8192), timeout)
            if not chunk:
                break
            data += chunk
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        pass  # keep what we got
    finally:
        await _close(w)
    text = data.decode("utf-8", "replace")
    m = re.match(r"HTTP/\d(?:\.\d)?\s+(\d{3})", text)
    if not m:
        return {}
    head, _, body = text.partition("\r\n\r\n")
    hdr = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in head.split("\r\n")[1:]) if k}
    t = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    return {"status": int(m.group(1)), "server": hdr.get("server"), "powered_by": hdr.get("x-powered-by"),
            "title": re.sub(r"\s+", " ", t.group(1)).strip()[:120] if t else None, "location": hdr.get("location")}


async def banner(ip: str, port: int, timeout: float) -> str | None:
    try:
        r, w = await _open(ip, port, timeout)
    except (OSError, asyncio.TimeoutError):
        return None
    try:
        data = await asyncio.wait_for(r.read(256), timeout)
    except (OSError, asyncio.TimeoutError):
        data = b""
    await _close(w)
    return data.decode("utf-8", "replace").strip()[:200] or None


async def scan_port(ip: str, port: int, timeout: float) -> dict | None:
    try:
        _, w = await _open(ip, port, timeout)
    except (OSError, asyncio.TimeoutError):
        return None
    await _close(w)
    res: dict = {"port": port, "service": SERVICES.get(port, "")}
    if port in TLS_PORTS:
        res["tls"] = await tls_info(ip, port, timeout)
        if port in (443, 8443, 9443):
            res["http"] = await http_probe(ip, port, True, timeout)
    elif port in HTTP_PORTS:
        res["http"] = await http_probe(ip, port, False, timeout)
    elif b := await banner(ip, port, timeout):
        res["banner"] = b
    else:  # silent server: it may be waiting for us to speak (HTTP or TLS on a non-standard port)
        hp = await http_probe(ip, port, False, timeout)
        if hp.get("status"):
            res["http"] = hp
        else:
            t = await tls_info(ip, port, timeout)
            if t.get("tls_version"):
                res["tls"] = t
                res["http"] = await http_probe(ip, port, True, timeout)
    return res


async def active_scan(ip: str, ports: list[int], timeout: float, workers: int = 25) -> list[dict]:
    sem = asyncio.Semaphore(workers)

    async def one(p: int):
        async with sem:
            return await scan_port(ip, p, timeout)
    found = await asyncio.gather(*(one(p) for p in ports))
    return sorted((f for f in found if f), key=lambda x: x["port"])
