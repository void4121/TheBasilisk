# AGENTS.md - read this first (AI agents and humans)

**What this is:** a self-hosted, modular OSINT investigation platform for Kali Linux. Cases hold entities
(domain, ip, email...) and edges; a Cytoscape graph shows them; plugins add "transforms" (Maltego-style
functions: entities in -> entities/edges out). Planned plugins: recon-ng, nmap UI, more Kali tools.

**Stack:** Python 3.12 + FastAPI + SQLAlchemy 2 + SQLite | React + Vite + TypeScript (strict) + Tailwind 4 + Cytoscape.
Target machines have ~8 GB RAM: keep everything lightweight (no Postgres/Neo4j/Docker requirement).

## Repo map / where do I put X?
| I want to...                         | Put it in                                         |
|--------------------------------------|---------------------------------------------------|
| add a tool integration               | `plugins/<id>/` (copy `plugins/dns_basic`)        |
| add a transform                      | that plugin's `backend/transforms.py` (`@transform`) |
| run an external tool (nmap, ...)     | `app.sdk.run_process(argv, allow={...})` (ADR 0002; see `plugins/nmap`) |
| call a public web API (crt.sh, ...)  | `await app.sdk.fetch(url, ...)`, `as_bytes=True` for files (ADR 0013/0017; see `plugins/passive_intel`) |
| declare a program a plugin needs     | manifest `tools:` (bin + apt/pipx package) → Profile → Tools installs it (ADR 0015) |
| use a colour in the UI               | `zinc-*` = theme neutrals, `sky-*` = theme accent; raw colours in TS via `theme.ts:cssVar` (ADR 0015) |
| add a plugin-specific UI tab         | `plugins/<id>/frontend/index.tsx` + manifest `ui:` (ADR 0004; see `plugins/dns_basic`) |
| add a small plugin backend call for a tab | `@action` in the plugin backend (ADR 0004) |
| change core data model               | `apps/api/app/models.py` + `make migration m="..."` (+ ADR) |
| add a core API route                 | `apps/api/app/routes/`                            |
| change how jobs run / stream         | `apps/api/app/jobs.py` + `routes/jobs.py` (ADR 0001) |
| change an API route/schema           | the route + `make api-types` (commit openapi.json + generated types) |
| change the app shell / graph         | `apps/web/src/` (`components/GraphView.tsx` = only file that imports cytoscape) |
| store plugin-private data/raw output | `<data>/plugins/<id>/` via `app.sdk.plugin_data_dir` (never in core tables) |
| give a plugin options / API keys     | manifest `settings:` + `app.sdk.get_setting/get_secret` (ADR 0006) |
| store case files (evidence)          | `<data>/evidence/case_<id>/` via `routes/notes.py` (ADR 0009) |
| know where `<data>` is               | `config.DATA_DIR` = `~/.local/share/osint-platform` (outside the repo; `make where`, ADR 0016) |
| keep the plain-text case copy fresh  | call `case_files.touch(case_id)` after changing a case (ADR 0016) |
| show entities in one graph of a case | `app/graphs.py` (main graph shows ungrouped entities; ADR 0016) |
| react to new entities (auto-run)     | `app/events.py` + `app/automation.py` (rules ALWAYS start jobs via `start_transform_job`; ADR 0017) |
| wrap a people / Kali recon tool      | `plugins/people`, `plugins/recon_tools` (parsers in `backend/parse.py`, fakes in `tests/fixtures/fakebin`) |
| subject dossier / link confidence    | `app/dossier.py`, `edges.confidence` + `routes/cases.py` edges routes (ADR 0018) |
| record who did what in a case        | `activity.log(db, case_id, action, detail, activity.actor(request))` (ADR 0018) |
| save a web page as evidence          | `app/capture.py` + `POST /cases/{id}/captures` (ADR 0018) |
| add a ready-made web search          | `apps/web/src/searchLinks.ts` (opens in the browser; no data brokers) |
| wrap a vuln scanner (nuclei...)      | `plugins/vuln_tools` (ACTIVE transforms; findings become `vulnerability` entities; ADR 0019) |
| tag an asset's criticality           | `entities.criticality` via `PATCH /cases/{id}/entities/{id}` (ADR 0019) |
| attack-surface summary per domain    | `app/attack_surface.py` + `GET /cases/{id}/attack-surface` (ADR 0019) |
| flag/prioritise CVEs (EPSS, KEV)     | `passive_intel.cve_enrich` (keyless FIRST.org + CISA KEV; ADR 0019) |
| company registry / sanctions lookup  | `passive_intel.opencorporates` / `opensanctions` (key-gated, paid/eligibility; ADR 0020) |
| guess likely emails for a person     | `passive_intel.likely_emails` (name+domain patterns, MX-checked; ADR 0020) |
| read photo EXIF / GPS from evidence  | `app/exif.py` + `POST /cases/{id}/evidence/{id}/metadata` (exiftool; ADR 0020) |
| subject chronology / timeline        | `app/chronology.py` + `GET /cases/{id}/subjects/{id}/timeline` (ADR 0020) |
| record an exploitation plan/attempt  | `app/routes/offense.py` + `exploits` table (RECORD & PLAN ONLY; ADR 0019) |
| add a migration on an existing table | `op.add_column`, never `batch_alter_table` on referenced tables (cascade deletes! ADR 0018) |
| record a design decision             | `docs/adr/NNNN-title.md`                          |

## Golden rules
1. Plugin backends import ONLY `app.sdk`; plugin frontends import ONLY `@osint/plugin-ui`. Never core internals, never other plugins.
2. Never `shell=True`; never build commands by string concatenation. Use argument lists + allowlists + validation.
   Plugins start programs ONLY via `app.sdk.run_process` and validate every target before it reaches argv.
3. Active transforms (`passive=False`) must stay behind the scope check in `routes/cases.py`
   (`start_transform_job`: the only way a transform or job is started).
4. A broken plugin must not break the app (see `plugins.py`). Keep it that way.
5. Secrets (passwords, API keys, session tokens) are never logged or returned by the API.
   Every `/api/` route requires a login (ADR 0005); only add to `routes/auth.py:PUBLIC` with a good reason.
6. Keep files small and single-purpose; type everything; docstring public functions.
7. Change a contract (sdk, manifest schema, API) => update docs + tests + add an ADR in the same change.

## Commands
`make setup` | `make dev-api` + `make dev-web` | `make build && make run` | `make test` |
`make migration m="..."` | `make reset-password u=NAME` | `make api-types` (after any API change) |
`make backup` / `make restore f=ZIP` / `make where` (data folder)

## Status and open seams: see docs/ROADMAP.md
