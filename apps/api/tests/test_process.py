"""app.sdk.run_process: allowlist, streaming, exit code, kill on cancel."""
import asyncio
import os

import pytest

from app.sdk import LogLine, ProcessError, run_process

PY = ["python3", "-c"]


def collect(argv: list[str], allow: set[str]) -> tuple[list[LogLine], int | None]:
    async def go():
        proc = run_process(argv, allow=allow)
        lines = [ln async for ln in proc]
        return lines, proc.returncode
    return asyncio.run(go())


@pytest.mark.parametrize("argv,allow", [
    ([], {"python3"}),
    (["python3"], {"nmap"}),                 # not allowlisted
    (["/usr/bin/python3"], {"/usr/bin/python3"}),  # paths are never allowed, only bare names
    (["python3", None], {"python3"}),        # non-string argument
    (["python3", "a\x00b"], {"python3"}),    # NUL byte
    (["no-such-tool-xyz"], {"no-such-tool-xyz"}),  # not installed
])
def test_refused(argv, allow):
    with pytest.raises(ProcessError):
        run_process(argv, allow=allow)


def test_streams_stdout_stderr_and_exit_code():
    lines, rc = collect([*PY, "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"], {"python3"})
    assert rc == 3
    assert LogLine("out", "stdout") in lines and LogLine("err", "stderr") in lines


def test_arguments_are_not_interpreted_by_a_shell():
    lines, rc = collect([*PY, "import sys; print(sys.argv[1])", "$(id); echo pwned"], {"python3"})
    assert rc == 0 and lines == [LogLine("$(id); echo pwned", "stdout")]


def test_cancel_kills_the_process():
    async def go():
        proc = run_process([*PY, "import time; print('started', flush=True); time.sleep(60)"], allow={"python3"})

        async def consume():
            async for _ in proc:
                pass
        task = asyncio.create_task(consume())
        while proc.pid is None:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return proc.pid
    pid = asyncio.run(go())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
