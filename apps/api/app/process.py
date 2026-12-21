"""Safe, streaming subprocess runner exposed to plugins as `app.sdk.run_process` (ADR 0002).

Rules it enforces (golden rule 2): argument list only, never a shell; the program must be a
bare name on an allowlist and is resolved through PATH; output is streamed line by line as
LogLine objects; on cancel/timeout the whole process group is terminated, then killed.
"""
import asyncio
import os
import signal
from collections.abc import AsyncIterator, Iterable

from .sdk import LogLine
from .tools import which

READ_LIMIT = 1 << 20  # longest single output line we accept (bytes)
KILL_GRACE_SECONDS = 3.0


class ProcessError(Exception):
    """Raised for a refused command (not allowlisted, not installed, bad argv)."""


def _validate(argv: list[str], allow: Iterable[str]) -> str:
    if not isinstance(argv, list) or not argv:
        raise ProcessError("argv must be a non-empty list")
    for a in argv:
        if not isinstance(a, str) or "\x00" in a:
            raise ProcessError(f"invalid argument {a!r}")
    prog = argv[0]
    if os.sep in prog or prog not in set(allow):
        raise ProcessError(f"program {prog!r} is not allowlisted")
    path = which(prog)   # PATH plus ~/.local/bin (pipx) and ~/go/bin
    if not path:
        raise ProcessError(f"{prog} is not installed (not found on PATH)")
    return path


class Process:
    """Iterate it to get LogLines; afterwards `returncode` holds the exit status.

        proc = run_process(["nmap", "-F", host], allow={"nmap"})
        async for line in proc:
            yield line
        if proc.returncode != 0: ...
    """

    def __init__(self, argv: list[str], allow: Iterable[str], cwd: str | None, env: dict[str, str] | None):
        self._path = _validate(argv, allow)  # fail fast, before anything is started
        self.argv = argv
        self._cwd = cwd
        self._env = {**os.environ, **env} if env else None
        self.returncode: int | None = None
        self.pid: int | None = None

    async def __aiter__(self) -> AsyncIterator[LogLine]:
        proc = await asyncio.create_subprocess_exec(
            self._path, *self.argv[1:], cwd=self._cwd, env=self._env, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            limit=READ_LIMIT, start_new_session=True)  # own process group, so we can kill children too
        self.pid = proc.pid
        queue: asyncio.Queue[LogLine | None] = asyncio.Queue()

        async def pump(stream: asyncio.StreamReader, name: str) -> None:
            try:
                while line := await stream.readline():
                    await queue.put(LogLine(line.decode("utf-8", "replace").rstrip("\r\n"), name))
            except ValueError:  # a line longer than READ_LIMIT
                await queue.put(LogLine(f"[{name} line too long; rest of {name} dropped]", "stderr"))
            finally:
                await queue.put(None)

        pumps = [asyncio.create_task(pump(proc.stdout, "stdout")), asyncio.create_task(pump(proc.stderr, "stderr"))]
        try:
            open_streams = 2
            while open_streams:
                item = await queue.get()
                if item is None:
                    open_streams -= 1
                else:
                    yield item
            self.returncode = await proc.wait()
        finally:
            if proc.returncode is None:  # cancelled, timed out, or the consumer stopped early
                await _terminate(proc)
            for t in pumps:
                t.cancel()


async def _terminate(proc: asyncio.subprocess.Process) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            await asyncio.wait_for(asyncio.shield(proc.wait()), KILL_GRACE_SECONDS)
            return
        except TimeoutError:
            continue


def run_process(argv: list[str], *, allow: Iterable[str], cwd: str | None = None,
                env: dict[str, str] | None = None) -> Process:
    """Prepare a safe subprocess. Raises ProcessError at once if argv/allowlist checks fail.

    Never pass secrets in argv if the plugin also echoes the command (rule 5); use `env`.
    """
    return Process(argv, allow, cwd, env)
