# 0007 - recon-ng plugin

Date: 2026-12-20 · Status: accepted

## Context
recon-ng 5.x is interactive; its marketplace/workspace commands work only at the global context. `recon-cli`
offers a non-interactive interface: `-w workspace`, `-C global command` (repeatable), `-m module`,
`-o NAME=value` (repeatable), `-x` run, `--no-version`, `--no-analytics`.

## Decision
- Drive `recon-cli` only through `run_process` (allowlist `{"recon-cli"}`), never the interactive shell/pexpect.
- One workspace per case (`osint_case_<id>`); runs per case are serialised with an asyncio lock.
- Inputs are written one per line to a temp file passed as `-o SOURCE=<file>` (recon-ng reads a file path as a
  list of values), so entity values never become separate argv items.
- Results: rowid snapshot of the workspace `data.db` before the run, read-only read of new rows after it,
  mapped to entities/edges in `backend/workspace.py`. Sensitive tables (credentials, leaks) are not imported.
- `HOME` points at `data/plugins/recon_ng/home` unless the `home_dir` setting is set.
- API keys come from the secrets store (ADR 0006) and are written straight into `~/.recon-ng/keys.db`
  (`keys(name PRIMARY KEY, value)`) before each run; unset keys are deleted there.
- Generic `run_module` is `passive=False` (scope-checked) because some modules contact targets; four well-known
  third-party-only modules get passive preset transforms.
- Marketplace refresh/search/install/remove are plugin actions (longer action timeouts, now supported by `@action(timeout=)`).
- Tests run against a fake `recon-cli` reproducing the CLI flags, workspace layout and table schema.

## Consequences
- Not yet verified against real recon-ng here (not installed on the dev machine): check on Kali.
- If recon-ng changes its CLI flags, keys.db or table schema, `backend/cli.py` / `workspace.py` need updating.
