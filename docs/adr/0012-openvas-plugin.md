# 0012 - OpenVAS plugin talks GMP directly (no gvm-cli)

Date: 2026-12-20 · Status: accepted

## Context
The owner has OpenVAS (Greenbone Community Edition) on Kali and wants scans and findings in the graph.
Options: run `gvm-cli` via `run_process`, use the `python-gvm` library, or speak GMP ourselves.

## Decision
- `plugins/openvas/backend/gmp.py`: a ~150-line async GMP client on `asyncio.open_unix_connection` / TLS, standard library
  only. Commands are built with ElementTree (values escaped, never concatenated); responses are read with
  `XMLPullParser` until the root element closes; DTDs are refused; responses are capped at 256 MB.
- Why not gvm-cli: it would need the password in argv (visible in `ps`) or in a config file we write; and it adds a
  dependency. python-gvm would add a dependency to the core venv for one plugin. Golden rule 2 is about starting
  programs; this plugin starts none.
- Credentials: `username` setting + `password` secret (ADR 0006); a fresh authenticated connection per operation
  (cheap on a local socket, survives gvmd restarts during long scans).
- `scan` is active (scope check, UI confirmation, targets validated, netblocks capped at /16 and /112). Defaults are
  picked by name from gvmd's lists (no hard-coded UUIDs); ids from the tab are validated against those lists.
  Job cancel -> `stop_task`. Progress is polled (`poll_seconds`, default 15) and streamed as log lines.
- `import_report` is passive (reads the local gvmd only) and `needs_options` (report id from the tab); it imports only
  findings for the selected entities.
- Graph model: one `vulnerability` entity per NVT name (shared across hosts), linked from the port or the ip;
  severity/CVEs/solution as attributes; raw report XML kept under `data/plugins/openvas/reports/`.

## Consequences
- The app's OS user must be in the `_gvm` group (or use TLS). Documented in the tab and the plugin README.
- Tested against a fake gvmd only; verify on Kali (GMP 22.4+; scan configs come from <get_configs usage_type="scan">; an unknown command makes gvmd close the session).
