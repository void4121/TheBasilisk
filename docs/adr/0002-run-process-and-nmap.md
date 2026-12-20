# 0002 - Safe subprocess helper, per-transform timeouts, netblock scope, nmap plugin

Date: 2026-12-20 · Status: accepted

## Context
Plugins that drive Kali tools (nmap, recon-ng, ...) need to start programs, stream their output and be
killable, without each plugin re-implementing (and getting wrong) golden rule 2. Scans also run far
longer than the 60 s default timeout, and a ping sweep targets netblocks, which the scope check ignored.

## Decision
- **`app.sdk.run_process(argv, *, allow, cwd=None, env=None) -> Process`** (implemented in `app/process.py`):
  - `argv` must be a non-empty list of strings without NUL bytes; `argv[0]` must be a bare program name
    that is in `allow` and found on PATH. Otherwise `ProcessError` is raised before anything starts.
  - Runs with `asyncio.create_subprocess_exec` (never a shell), stdin closed, in its own process group.
  - Iterating the `Process` yields `LogLine`s for stdout and stderr as they arrive; `returncode` is set after.
  - If the consumer is cancelled, times out or stops early, the whole process group gets SIGTERM, then
    SIGKILL after 3 s. Job cancel therefore really stops nmap.
  - Plugins validate their own target strings (e.g. never let a value starting with `-` reach argv).
- **`@transform(..., timeout=seconds)`**: per-transform timeout; `None` keeps `OSINT_TRANSFORM_TIMEOUT`.
  `/api/v1/plugins` now reports each transform's effective `timeout`.
- **`app.sdk.plugin_data_dir(plugin_id)`**: returns/creates `data/plugins/<id>/` for raw tool output.
- **Scope**: `netblock` entities are now scope-checked; a block is in scope only if it lies entirely inside
  one IP/CIDR scope entry. (Before, any netblock passed.) Domain/host targets are checked by name; the IP
  a name resolves to is not re-checked.
- **nmap plugin** (`plugins/nmap`): three active presets (quick `-T4 -F`, service `-T4 -sV --version-light`,
  ping sweep `-sn`), unprivileged (no sudo), XML kept in `data/plugins/nmap/scans/`, parsed into
  `ip`, `host` (PTR) and new `port` entities (`<ip>:<port>/<proto>`, attrs service/product/version).
  Netblocks larger than IPv4 /16 or IPv6 /112 are refused. The UI asks for confirmation before any active transform.

## Consequences
- New free-form entity type `port` (no schema change; `type` is a string).
- Tools still must be installed on the host; a missing tool fails the job with "X is not installed".
- XML is parsed with the stdlib ElementTree on output from a local nmap we started; acceptable.
- Graph data is still written only when the whole job succeeds (ADR 0001); a cancelled scan adds nothing.
