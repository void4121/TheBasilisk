# Copilot instructions
Follow `AGENTS.md` at the repo root: it holds the repo map, the golden rules, and the commands.
Quick reminders: plugins import only `app.sdk`; no `shell=True`; add tests for every change; keep PRs small;
update `docs/` and add an ADR when changing the SDK, manifest schema, DB models, or API.
New integration = new folder under `plugins/` (copy `plugins/dns_basic`).
