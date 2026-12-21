"""Minimal async GMP (Greenbone Management Protocol) client, standard library only.

Talks to gvmd over its Unix socket (default /run/gvmd/gvmd.sock) or over TLS. Commands are built with
ElementTree, so user values are always XML-escaped (never string-concatenated). The password comes from the
secrets store and is only ever sent inside the <authenticate> command: never logged, never in argv.
"""
import asyncio
import re
import ssl
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from typing import AsyncIterator

from app.sdk import get_secret, get_setting

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAX_RESPONSE = 256 * 1024 * 1024   # reports can be big, but not unbounded
READ_TIMEOUT = 120.0


class GmpError(Exception):
    """gvmd answered with a non-2xx status, or the connection failed. The message is safe to show."""


def check_uuid(value: object, what: str) -> str:
    v = str(value or "").strip().lower()
    if not UUID.match(v):
        raise ValueError(f"{what} must be a gvmd id (UUID), got {value!r}")
    return v


def el(tag: str, text: str | None = None, children: list[ET.Element] | None = None, **attrs: str) -> ET.Element:
    """Build an XML element: el("create_target", children=[el("name", "x")], id="...")."""
    e = ET.Element(tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = text
    for c in children or []:
        e.append(c)
    return e


class Gmp:
    """One authenticated GMP connection. Use `async with connect() as gmp:`."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self._r, self._w = reader, writer

    async def send(self, cmd: ET.Element) -> ET.Element:
        """Send one command and return the parsed response element (raises GmpError on a non-2xx status
        and on any connection/parse failure, so callers only ever see GmpError)."""
        try:
            return await self._send(cmd)
        except GmpError:
            raise
        except (OSError, ConnectionError, asyncio.TimeoutError, asyncio.IncompleteReadError, ET.ParseError) as exc:
            raise GmpError(f"{cmd.tag}: connection to gvmd failed ({type(exc).__name__}: {exc})") from None

    async def _send(self, cmd: ET.Element) -> ET.Element:
        self._w.write(ET.tostring(cmd))
        await self._w.drain()
        parser = ET.XMLPullParser(events=("start", "end"))
        depth, size = 0, 0
        while True:
            chunk = await asyncio.wait_for(self._r.read(1 << 16), READ_TIMEOUT)
            if not chunk:
                raise GmpError("gvmd closed the connection")
            size += len(chunk)
            if size > MAX_RESPONSE:
                raise GmpError("gvmd response too large")
            if b"<!DOCTYPE" in chunk or b"<!ENTITY" in chunk:
                raise GmpError("unexpected DTD in gvmd response")
            parser.feed(chunk)
            for event, elem in parser.read_events():
                depth += 1 if event == "start" else -1
                if depth == 0:
                    status = elem.get("status", "")
                    if not status.startswith("2"):
                        raise GmpError(f"{cmd.tag}: {status} {elem.get('status_text', '')}".strip())
                    return elem

    async def close(self) -> None:
        self._w.close()
        try:
            await self._w.wait_closed()
        except (OSError, ConnectionError):
            pass

    # ---- typed helpers -------------------------------------------------------------------------------------
    async def version(self) -> str:
        return (await self.send(el("get_version"))).findtext("version", "")

    async def scan_configs(self) -> list[dict]:
        # The GMP command is <get_configs> in every gvmd version (python-gvm's get_scan_configs sends it too).
        # Never probe with unknown commands: gvmd answers "Bogus command name" and closes the session.
        resp = await self.send(el("get_configs", usage_type="scan"))
        return [{"id": c.get("id"), "name": c.findtext("name", "")} for c in resp.findall("config")]

    async def port_lists(self) -> list[dict]:
        resp = await self.send(el("get_port_lists"))
        return [{"id": p.get("id"), "name": p.findtext("name", "")} for p in resp.findall("port_list")]

    async def scanners(self) -> list[dict]:
        resp = await self.send(el("get_scanners"))
        return [{"id": s.get("id"), "name": s.findtext("name", "")} for s in resp.findall("scanner")]

    async def create_target(self, name: str, hosts: list[str], port_list_id: str, alive_test: str | None) -> str:
        kids = [el("name", name), el("hosts", ",".join(hosts)), el("port_list", id=port_list_id)]
        if alive_test:
            kids.append(el("alive_tests", alive_test))
        return (await self.send(el("create_target", children=kids))).get("id", "")

    async def create_task(self, name: str, comment: str, config_id: str, target_id: str, scanner_id: str) -> str:
        kids = [el("name", name), el("comment", comment), el("config", id=config_id), el("target", id=target_id),
                el("scanner", id=scanner_id)]
        return (await self.send(el("create_task", children=kids))).get("id", "")

    async def start_task(self, task_id: str) -> str:
        return (await self.send(el("start_task", task_id=task_id))).findtext("report_id", "")

    async def stop_task(self, task_id: str) -> None:
        await self.send(el("stop_task", task_id=task_id))

    async def task(self, task_id: str) -> dict:
        resp = await self.send(el("get_tasks", task_id=task_id))
        t = resp.find("task")
        if t is None:
            raise GmpError(f"task {task_id} not found")
        return task_info(t)

    async def tasks(self) -> list[dict]:
        resp = await self.send(el("get_tasks", filter="rows=100 sort-reverse=modified"))
        return [task_info(t) for t in resp.findall("task")]

    async def report(self, report_id: str, min_qod: int) -> ET.Element:
        flt = f"apply_overrides=1 min_qod={int(min_qod)} rows=-1 first=1 sort-reverse=severity"
        resp = await self.send(el("get_reports", report_id=report_id, details="1", ignore_pagination="1", filter=flt))
        rep = resp.find("report")
        if rep is None:
            raise GmpError(f"report {report_id} not found")
        return rep


def task_info(t: ET.Element) -> dict:
    """Plain dict of the task fields the UI and the poller need."""
    last = t.find("last_report/report")
    current = t.find("current_report/report")
    return {"id": t.get("id", ""), "name": t.findtext("name", ""), "status": t.findtext("status", ""),
            "progress": max(0, _num(t.findtext("progress"))), "comment": t.findtext("comment", ""),
            "last_report": last.get("id") if last is not None else None,
            "current_report": current.get("id") if current is not None else None,
            "report_count": _num(t.findtext("report_count")), "severity": t.findtext("last_report/report/severity", "")}


def _num(text: str | None) -> int:
    try:
        return int(float((text or "0").strip()))
    except ValueError:
        return 0


async def _open() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    mode = str(get_setting("connection") or "socket")
    path = str(get_setting("socket_path") or "/run/gvmd/gvmd.sock")
    try:
        if mode == "tls":
            ctx = ssl.create_default_context()
            if not get_setting("tls_verify"):
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE   # gvmd's default certificate is self-signed
            host, port = str(get_setting("tls_host") or "127.0.0.1"), int(get_setting("tls_port") or 9390)
            return await asyncio.wait_for(asyncio.open_connection(host, port, ssl=ctx, limit=1 << 20), 15)
        return await asyncio.wait_for(asyncio.open_unix_connection(path, limit=1 << 20), 15)
    except PermissionError:
        raise GmpError(f"permission denied on the gvmd socket {path}. Add your user to the _gvm group "
                       f"(sudo usermod -aG _gvm $USER), then start the app from a NEW login session: the group only "
                       f"applies to sessions started after it (check with: id -nG). Quick test: sg _gvm -c 'make run'. "
                       f"Or switch the OpenVAS connection setting to TLS (port 9390).") from None
    except FileNotFoundError:
        raise GmpError(f"gvmd socket {path} not found: is OpenVAS running? Start it with: sudo gvm-start") from None
    except (OSError, asyncio.TimeoutError) as exc:
        raise GmpError(f"cannot connect to gvmd ({mode}): {exc}") from None


@asynccontextmanager
async def connect() -> AsyncIterator[Gmp]:
    """Open and authenticate a GMP connection with the plugin's settings."""
    user, password = str(get_setting("username") or "").strip(), get_secret("password")
    if not user or not password:
        raise GmpError("set the OpenVAS username and password: profile menu -> Plugins & API keys -> OpenVAS")
    reader, writer = await _open()
    gmp = Gmp(reader, writer)
    try:
        creds = el("credentials", children=[el("username", user), el("password", password)])
        try:
            await gmp.send(el("authenticate", children=[creds]))
        except GmpError:
            raise GmpError("OpenVAS login failed: check the username and password in the plugin settings") from None
        yield gmp
    finally:
        await gmp.close()
