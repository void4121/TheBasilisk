# 0004 - Plugin UI host, plugin actions, run context

Date: 2026-12-20 · Status: accepted

## Context
Plugins (nmap scan builder, recon-ng marketplace, bulk import...) need their own screens and small
backend calls that are not graph transforms. Plugins must stay isolated: backends import only `app.sdk`.

## Decision
- **Manifest `ui:`** (validated in `plugins.py:parse_tabs`, schema_version stays 1, the section is optional):
  ```yaml
  ui:
    tabs:
      - {id: bulk_import, title: Bulk import, component: BulkImport, placement: case}   # or: global
  ```
  Bad `ui` marks the plugin broken (shown on the Plugins page) without affecting others.
- **Frontend**: `plugins/<id>/frontend/index.tsx` default-exports `definePlugin({ tabs: { BulkImport } })`.
  It may import ONLY `@osint/plugin-ui` (`apps/web/src/plugin-ui/sdk.ts`): React hooks, `TabProps`,
  `callAction`, `host` (addEntity, graph, startJob, jobs, cancelJob), `JobLog`, `ui` (class strings), types.
  Plugin frontends are compiled into the app by `make build` (type-checked with the app; Vite `import.meta.glob`),
  each as its own lazily loaded chunk sharing the app's React. No runtime code download, no eval.
- **Isolation in the UI**: a missing module/component shows an error box; render crashes are caught by an
  error boundary around each tab. A plugin frontend with TypeScript errors fails `make build` (fix or remove it).
- **Actions**: `@action(id=...) async def fn(params) -> JSON` -> `POST /api/v1/plugins/<id>/actions/<action>`
  with `{"case_id": int|null, "params": {}}`. 30 s limit; `ValueError` -> 400, other errors -> 502.
  Actions must not touch targets: traffic belongs in transforms (scope check + job).
- **Run context**: `app.sdk.current_run()` -> `RunContext(plugin_id, case_id, job_id)` inside transforms and
  actions (a ContextVar set by the core), e.g. for per-case recon-ng workspaces.
- **Multi-file plugin backends**: the entry is loaded inside a per-plugin package, so `from .parse import x` works.
- Jobs accept `options` from the UI (`host.startJob(..., options)`); plugins must validate every option.

## Consequences
- Adding a plugin with a frontend requires `make build` (dev server picks it up on restart).
- `@osint/plugin-ui` is a contract like `app.sdk`: changing it needs an ADR.
