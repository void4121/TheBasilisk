"""External programs the plugins need (manifest `tools:`), their install status, and installing them (ADR 0015).

Installs only ever use package names declared in a plugin manifest (validated by regex), argument lists (no
shell), and one of two fixed commands:
  apt  -> pkexec env DEBIAN_FRONTEND=noninteractive apt-get install -y <pkg>   (Kali asks for the password itself;
          the app never sees it)
  pipx -> pipx install <pkg>                                                   (user-level, no root)
Only one install runs at a time (apt holds a lock anyway).
"""
import asyncio
import itertools
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from typing import Any

BIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
PKG = re.compile(r"^[a-z0-9][a-z0-9.+-]{0,99}$")
PIPX_PKG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
METHODS = ("apt", "pipx")
VERSION_TIMEOUT = 6.0
INSTALL_TIMEOUT = 1800.0
MAX_LOG = 400


def extra_path() -> list[str]:
    """User-level bin folders (pipx, go install) that a terminal has on PATH but a service may not."""
    home = os.path.expanduser("~")
    return [os.path.join(home, ".local", "bin"), os.path.join(home, "go", "bin")]


def which(prog: str) -> str | None:
    """shutil.which over PATH plus the user-level bin folders."""
    path = os.pathsep.join([os.environ.get("PATH", ""), *extra_path()])
    return shutil.which(prog, path=path)


def parse_tools(raw: Any) -> list[dict[str, Any]]:
    """Validate the manifest `tools:` section. Raises ValueError with a readable message.

        tools:
          - {bin: sherlock, apt: sherlock, pipx: sherlock-project, version_args: ["--version"],
             purpose: "Find a username on 400+ sites"}
          - {bin: phoneinfoga, manual: "Download ... then put it in ~/.local/bin"}   # no package: shown as instructions

    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("tools must be a list")
    tools = []
    for t in raw:
        if not isinstance(t, dict) or not BIN.match(str(t.get("bin", ""))):
            raise ValueError(f"each tool needs bin (a program name): {t!r}")
        tool = {"bin": str(t["bin"]), "apt": t.get("apt"), "pipx": t.get("pipx"), "purpose": str(t.get("purpose", ""))[:200],
                "version_args": t.get("version_args"), "manual": str(t.get("manual") or "")[:600]}
        if tool["apt"] is not None and not PKG.match(str(tool["apt"])):
            raise ValueError(f"bad apt package name {tool['apt']!r}")
        if tool["pipx"] is not None and not PIPX_PKG.match(str(tool["pipx"])):
            raise ValueError(f"bad pipx package name {tool['pipx']!r}")
        va = tool["version_args"]
        if va is not None and (not isinstance(va, list) or len(va) > 4 or not all(isinstance(a, str) and re.match(r"^[-A-Za-z0-9=._]{1,30}$", a) for a in va)):
            raise ValueError(f"version_args must be a short list of plain options: {va!r}")
        tools.append(tool)
    return tools


def install_argv(method: str, package: str) -> list[str]:
    """The exact command for an install (also shown to the user to copy). Package names were validated already."""
    if method == "apt":
        return ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", package]
    if method == "pipx":
        return ["pipx", "install", package]
    raise ValueError(f"unknown install method {method!r}")


def copy_command(method: str, package: str) -> str:
    return f"sudo apt install -y {package}" if method == "apt" else f"pipx install {package}"


# ---- versions (cached per binary path + mtime: tools rarely change) ---------------------------------------------
_versions: dict[tuple[str, float], str] = {}


async def version_of(path: str, args: list[str] | None) -> str:
    if not args:
        return ""
    try:
        key = (path, os.stat(path).st_mtime)
    except OSError:
        return ""
    if key in _versions:
        return _versions[key]
    out = ""
    try:
        proc = await asyncio.create_subprocess_exec(path, *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        try:
            data, _ = await asyncio.wait_for(proc.communicate(), VERSION_TIMEOUT)
            out = next((ln.strip() for ln in data.decode(errors="replace").splitlines() if ln.strip()), "")[:120]
        except asyncio.TimeoutError:
            proc.kill()
    except OSError:
        out = ""
    _versions[key] = out
    return out


# ---- installs ------------------------------------------------------------------------------------------------------
@dataclass
class Install:
    id: int
    bin: str
    method: str
    package: str
    argv: list[str]
    status: str = "running"            # running | done | failed
    returncode: int | None = None
    log: list[str] = field(default_factory=list)
    started: float = field(default_factory=time.time)

    def add(self, line: str) -> None:
        self.log.append(line.rstrip()[:500])
        del self.log[:-MAX_LOG]

    def info(self) -> dict[str, Any]:
        return {"id": self.id, "bin": self.bin, "method": self.method, "package": self.package, "status": self.status,
                "returncode": self.returncode, "log": self.log, "command": copy_command(self.method, self.package)}


INSTALLS: dict[int, Install] = {}
_ids = itertools.count(1)


def running() -> Install | None:
    return next((i for i in INSTALLS.values() if i.status == "running"), None)


def start_install(bin_name: str, method: str, package: str) -> Install:
    """Start an install in the background. Raises ValueError if it cannot start (message is user-facing)."""
    if running():
        raise ValueError("another install is still running")
    argv = install_argv(method, package)
    if not which(argv[0]):
        hint = "polkit (pkexec) is missing" if method == "apt" else "pipx is missing (sudo apt install pipx)"
        raise ValueError(f"{hint}: run it yourself instead: {copy_command(method, package)}")
    inst = Install(next(_ids), bin_name, method, package, argv)
    INSTALLS[inst.id] = inst
    asyncio.get_running_loop().create_task(_run(inst))
    return inst


async def _run(inst: Install) -> None:
    inst.add("$ " + " ".join(inst.argv))
    if inst.method == "apt":
        inst.add("Kali asks for your password in a desktop window (polkit). The app never sees it.")
    try:
        proc = await asyncio.create_subprocess_exec(which(inst.argv[0]) or inst.argv[0], *inst.argv[1:], stdin=asyncio.subprocess.DEVNULL,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        assert proc.stdout is not None

        async def pump() -> None:
            async for raw in proc.stdout:
                inst.add(raw.decode(errors="replace"))
        await asyncio.wait_for(asyncio.gather(pump(), proc.wait()), INSTALL_TIMEOUT)
        inst.returncode = proc.returncode
    except asyncio.TimeoutError:
        inst.add("timed out")
        inst.returncode = -1
    except OSError as exc:
        inst.add(f"could not start: {exc}")
        inst.returncode = -1
    if inst.returncode == 0:
        inst.status = "done"
    else:
        inst.status = "failed"
        if inst.returncode in (126, 127) and inst.method == "apt":
            inst.add("Not authorised (password dialog cancelled, or no polkit agent in this session). "
                     f"Run it in a terminal instead: {copy_command(inst.method, inst.package)}")
        elif any("Unable to locate package" in ln for ln in inst.log):
            inst.add("Package not found: run `sudo apt update` first, or try the pipx install if offered.")
