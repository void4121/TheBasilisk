# Architecture (v0.2)
```
browser (React shell + GraphView) --HTTP/JSON--> FastAPI core --SQLAlchemy--> SQLite (<data>/osint.db; <data> = ~/.local/share/osint-platform, ADR 0016)
                                                   |
                                      plugin loader (plugins/*/plugin.yaml)
                                                   |
                       job runner (asyncio tasks) -> transforms (async generators) -> EntityOut / EdgeOut / LogLine
                                                   |
                          SSE /api/v1/jobs/{id}/stream  (live + replayed output)
```
- **Core** owns: cases, entities, edges (with `source` provenance), scope checks, plugin loading, API.
- **Plugins** own: tool integration logic and any private data (`<data>/plugins/<id>/`).
- **Transform contract:** `async def fn(inputs: list[InputEntity], options: dict)` yields `EntityOut`/`EdgeOut`
  (graph data) and optionally `LogLine` (streamed output, never graph data).
  The core dedupes (case, type, normalized value) and stamps `source="transform:<plugin>.<id>"`.
- **Jobs** (`app/jobs.py`, ADR 0001): every transform run is a persisted job (`jobs`, `job_logs`) running as an
  asyncio task in the server process; `POST /cases/{id}/jobs` starts one (202), `GET .../jobs` is history,
  `POST /jobs/{id}/cancel` cancels, `GET /jobs/{id}/stream` streams output over SSE. Graph data is written
  once, when the job succeeds. Jobs left running by a crash/restart are marked failed at startup.
- **External tools** (ADR 0002): plugins run programs only via `app.sdk.run_process(argv, allow={...})`
  (argv list, allowlist, no shell, own process group killed on cancel/timeout); output streams as `LogLine`s.
  Raw tool output goes to `app.sdk.plugin_data_dir("<id>")` = `<data>/plugins/<id>/`.
  `@transform(timeout=...)` overrides the default timeout for slow tools.
- **Active vs passive:** `passive=False` transforms are refused when the target is outside the case scope
  (domain/host by name, ip by CIDR, netblock must lie entirely inside a scope CIDR); the UI also asks to confirm.
- **Manifest** `plugin.yaml`: `schema_version: 1`, `id`, `name`, `version`, `description`, `entry`, optional `ui:` tabs, `settings:` (ADR 0006), `tools:` (programs + apt/pipx packages, ADR 0015).
- **Plugin UI** (ADR 0004): `plugins/<id>/frontend/index.tsx` exports tab components, compiled into the app by
  `make build`, imports only `@osint/plugin-ui`, rendered inside an error boundary. Tabs call plugin backends via
  `@action` (`POST /api/v1/plugins/<id>/actions/<action>`). `app.sdk.current_run()` gives plugin/case/job ids.
- **API** is versioned under `/api/v1`; OpenAPI at `/docs` when the server runs.
- **Production:** `make build && make run` serves the built UI and API from one process (~150-300 MB RAM).
- **Schema** (ADR 0003): Alembic migrations in `apps/api/migrations/`, applied automatically at startup.
  Change `models.py`, run `make migration m="..."`, review the file; a test fails if models and migrations differ.
  Adding columns to existing tables: use `op.add_column`, not `batch_alter_table` (a rebuild of `entities` with
  foreign keys on cascades and deletes edges/notes; ADR 0018).
- **PI workflow** (ADR 0018): `dossier.py` (subject view), `activity.py` (audit log), `capture.py` (web capture).
  SQLite runs with foreign keys ON and WAL. Finished jobs older than `OSINT_JOB_RETENTION_DAYS` (90; 0 = forever) are pruned.
- **Auth** (ADR 0005): local accounts (scrypt), HttpOnly SameSite=Strict session cookie, middleware on every `/api/`
  route, first-run setup screen, login throttling, Origin check, `make reset-password`. Still binds to 127.0.0.1.
- **Plugin settings & secrets** (ADR 0006): declared in `plugin.yaml` `settings:`; values in `plugin_settings`, secrets in
  `<data>/secrets.json` (0600, never returned by the API, masked in job output); read with `get_setting` / `get_secret`.
- **Tool plugins**: `plugins/nmap` (ADR 0002) and `plugins/recon_ng` (ADR 0007, one recon-ng workspace per case,
  keys synced from the secrets store, marketplace in its tab). Both run tools only via `run_process`.
  `plugins/openvas` (ADR 0012) speaks GMP to the local gvmd over its socket (no program started).
- **Public web APIs** (ADR 0013): plugins call `app.sdk.fetch` (timeouts, size cap, retries, per-host limit). `as_bytes=True` returns raw bytes (ADR 0017).
- **Events / automations** (ADR 0017): `app/events.py` emits `entities_added`; `app/automation.py` turns rules into jobs via `start_transform_job`.
  `plugins/passive_intel` = ReconUI merged in (keyless subdomain/DNS/RDAP/RIPEstat/InternetDB sources, light probe);
  core **Assets** (Censys-style query + facets) and **Domains** pages are computed in the browser from the case graph.
- **Case work** (ADR 0009): notes and evidence files on cases/entities (`<data>/evidence/`, always served as downloads),
  computed timeline, HTML/Markdown reports (HTML -> browser print for PDF).
- **Vuln & exploitation** (ADR 0019): `entities.criticality` tag, `attack_surface.py` (per-domain rollup + worst-first
  CVE priority from severity/KEV/EPSS), `plugins/vuln_tools` (nuclei/nikto/testssl ACTIVE scanners + searchsploit
  read-only action), `passive_intel.cve_enrich` (keyless EPSS+CISA KEV), `routes/offense.py` + `exploits` table —
  **record & plan only, the app never launches an exploit**.
- **PI round 2** (ADR 0020): `passive_intel.people_intel` (opencorporates/opensanctions KEY-GATED, likely_emails),
  `exif.py` (exiftool read, GPS → optional `location` entity), `chronology.py` (per-subject timeline), entity types
  photo/vehicle/event.
- **Frontend typing & UX** (ADR 0010): types generated from OpenAPI (`make api-types`), Ctrl+K command palette,
  saved graph views (`graph_views`), server-side shortest path, `GraphView.tsx` as the only cytoscape importer.
- **UI shell** (ADR 0011): top bar with case switcher + profile menu (plugins, account), grouped collapsible sidebar,
  resizable graph workspace (entity palette, inspector, jobs dock), tree/organic/... layouts with orthogonal links.
