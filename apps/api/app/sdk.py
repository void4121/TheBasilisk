"""
PLUGIN SDK - the ONLY module plugins may import from the core.

A plugin exposes transforms: async generators that take input entities and yield
EntityOut / EdgeOut objects. The core persists them and records provenance.
Transforms may also yield LogLine objects: progress/output text that is streamed live to the
UI and stored in the job's history, but never turned into graph data.

    from app.sdk import transform, InputEntity, EntityOut, EdgeOut

    @transform(id="email_to_domain", name="Email -> Domain",
               input_types=["email"], output_types=["domain"], passive=True)
    async def email_to_domain(inputs, options):
        for e in inputs:
            d = EntityOut("domain", e.value.split("@")[1])
            yield d
            yield EdgeOut(e.type, e.value, d.type, d.value, "belongs_to")

Running external tools (ADR 0002): use run_process, never subprocess/os.system yourself.

    proc = run_process(["nmap", "-F", target], allow={"nmap"})
    async for line in proc:      # LogLine per stdout/stderr line, streamed to the Jobs panel
        yield line
    if proc.returncode != 0:
        raise RuntimeError(f"nmap exited {proc.returncode}")

Private files (raw tool output, caches) go in plugin_data_dir("<plugin id>").

Querying public web APIs (ADR 0013): use fetch, never your own HTTP client. It enforces timeouts, size caps,
retries and a per-host limit; errors are FetchError with a short message.

    data = await fetch("https://internetdb.shodan.io/192.0.2.1", ok_status=(200, 404))
    pdf = await fetch("https://example.com/a.pdf", as_bytes=True)   # raw bytes, e.g. to save and run exiftool on
"""
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import config


@dataclass
class InputEntity:
    type: str
    value: str
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass
class EntityOut:
    type: str
    value: str
    label: str | None = None
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass
class EdgeOut:
    source_type: str
    source_value: str
    target_type: str
    target_value: str
    type: str


@dataclass
class LogLine:
    """Human-readable output from a transform. `stream` is "stdout" or "stderr"."""
    text: str
    stream: str = "stdout"


@dataclass
class TransformMeta:
    id: str
    name: str
    description: str
    input_types: list[str]
    output_types: list[str]
    passive: bool  # False = touches the target directly -> scope check + warning in UI
    timeout: float | None = None  # seconds; None = OSINT_TRANSFORM_TIMEOUT
    needs_options: bool = False  # True = started from the plugin's own tab (with options), hidden in the sidebar


def transform(*, id: str, name: str, input_types: list[str], output_types: list[str] | None = None,
              passive: bool = True, description: str = "", timeout: float | None = None,
              needs_options: bool = False) -> Callable:
    """Mark an async generator as a transform. `timeout` overrides the default for slow tools;
    `needs_options=True` hides it from the generic transform list (your tab starts it with options)."""
    def wrap(fn):
        fn._transform_meta = TransformMeta(id, name, description, input_types, output_types or [], passive, timeout,
                                           needs_options)
        return fn
    return wrap


@dataclass(frozen=True)
class RunContext:
    """Where the current transform or action runs. `job_id` is None for actions, `case_id` may be None."""
    plugin_id: str
    case_id: int | None
    job_id: int | None = None


_RUN: ContextVar[RunContext | None] = ContextVar("osint_run", default=None)  # set by the core only


def current_run() -> RunContext:
    """Return the RunContext of the transform/action being executed (e.g. to keep per-case files)."""
    ctx = _RUN.get()
    if ctx is None:
        raise RuntimeError("current_run() is only available inside a transform or action")
    return ctx


@dataclass
class ActionMeta:
    id: str
    description: str
    timeout: float = 30.0


def action(*, id: str, description: str = "", timeout: float = 30.0) -> Callable:
    """Mark `async def fn(params: dict) -> JSON-able` as an action the plugin's UI tab can call.

    Exposed as POST /api/v1/plugins/<plugin>/actions/<id> with body {"case_id": int|null, "params": {...}}.
    Actions should be quick (default 30 s, `timeout` up to 900 for e.g. downloads) and must NOT touch targets: anything that sends traffic is a
    transform, so it gets the scope check and runs as a job. Raise ValueError for a bad request (-> 400).
    """
    def wrap(fn):
        fn._action_meta = ActionMeta(id, description, min(float(timeout), 900.0))
        return fn
    return wrap


def _setting_spec(key: str, want_secret: bool) -> tuple[str, dict[str, Any]]:
    from .plugins import REGISTRY  # lazy: plugins.py imports this module
    pid = current_run().plugin_id
    plugin = REGISTRY.get(pid)
    spec = next((s for s in (plugin.settings if plugin else []) if s["key"] == key), None)
    if spec is None:
        raise KeyError(f"plugin {pid} declares no setting {key!r} in plugin.yaml")
    if (spec["type"] == "secret") != want_secret:
        raise KeyError(f"{key!r}: use {'get_secret' if spec['type'] == 'secret' else 'get_setting'}()")
    return pid, spec


def get_setting(key: str) -> Any:
    """Value of one of the calling plugin's own (non-secret) settings; the manifest default if unset."""
    from . import settings
    pid, spec = _setting_spec(key, want_secret=False)
    return settings.effective(pid, [spec])[key]


def get_secret(key: str) -> str | None:
    """Value of one of the calling plugin's own secrets (API keys...), or None if not set.

    Never log it yourself; job output is masked, but only for exact matches.
    """
    from . import settings
    pid, _ = _setting_spec(key, want_secret=True)
    return settings.get_secret(pid, key)


_PLUGIN_ID = re.compile(r"^[a-z0-9_]{1,64}$")


def plugin_data_dir(plugin_id: str) -> Path:
    """Return (and create) data/plugins/<plugin_id>/, the only place a plugin may keep files."""
    if not _PLUGIN_ID.match(plugin_id):
        raise ValueError(f"bad plugin id {plugin_id!r}")
    path = config.DATA_DIR / "plugins" / plugin_id
    path.mkdir(parents=True, exist_ok=True)
    return path


# Imported last: app.process needs LogLine defined above.
from .http import FetchError, fetch  # noqa: E402
from .process import Process, ProcessError, run_process  # noqa: E402

__all__ = ["InputEntity", "EntityOut", "EdgeOut", "LogLine", "TransformMeta", "transform", "ActionMeta", "action",
           "RunContext", "current_run", "get_setting", "get_secret", "plugin_data_dir", "run_process", "Process", "ProcessError",
           "fetch", "FetchError"]
