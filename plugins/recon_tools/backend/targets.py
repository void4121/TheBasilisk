"""Validate entities before they become program arguments (golden rule 2)."""
import ipaddress
import re
from urllib.parse import urlsplit

HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def domain(v: str) -> str:
    v = v.strip().lower().rstrip(".")
    if not HOST.match(v):
        raise ValueError(f"not a domain/host name: {v!r}")
    return v


def web_target(type_: str, value: str) -> str:
    """A URL for web tools from a url/host/domain/ip entity. Only http(s), hostname or IP validated."""
    v = value.strip()
    if type_ == "url":
        p = urlsplit(v)
        if p.scheme not in {"http", "https"} or not p.hostname or any(c.isspace() for c in v):
            raise ValueError(f"not an http(s) URL: {v!r}")
        try:
            ipaddress.ip_address(p.hostname)
        except ValueError:
            domain(p.hostname)
        return v
    if type_ == "ip":
        ip = ipaddress.ip_address(v)
        return f"http://[{ip}]" if ip.version == 6 else f"http://{ip}"
    return f"http://{domain(v)}"


def scope_host(type_: str, value: str) -> str:
    """The host part, for logging."""
    return urlsplit(value).hostname or value if type_ == "url" else value
