# Handoff: context from the original claude.ai session (2026-12-20)

Save this file as docs/HANDOFF.md in the osint-platform project. Read AGENTS.md first, then this file, then docs/ROADMAP.md.

## Who / what
- Owner is learning recon-ng and building a self-hosted, modular OSINT + Kali toolkit web app.
- Runs on Kali Linux, machines with ~8 GB RAM. Keep it lightweight: native install, SQLite, no Docker/Postgres/Neo4j required.
- Future Claude sessions will extend the code (no GitHub remote or Copilot for now), so clarity, small files and docs matter: CLAUDE.md, AGENTS.md and docs/ are how each session picks up where the last stopped.

## Decisions already made
- Backend: Python 3.12 + FastAPI + SQLAlchemy 2 + SQLite. Frontend: React + Vite + TypeScript (strict) + Tailwind 4 + Cytoscape.js.
- Maltego-style model: entities + edges per case; plugins provide transforms (entities in -> entities/edges out).
- Plugins live in plugins/<id>/ with plugin.yaml and may import only app.sdk.
- Active transforms (passive=False) are blocked outside the case scope. No shell=True anywhere.
- Production = one uvicorn process serving API + built UI on 127.0.0.1:8000 (measured ~70 MB RAM).

## Status
Phase 1 done and tested: core API, models, plugin loader, dns_basic reference plugin, scope check,
React shell with case switcher, graph, transform runner, plugins page. Backend test: apps/api/tests/test_api.py.

## Next (agreed order, as of session 1; see the session 2 update below)
1. Jobs system: persisted background jobs, streamed output (SSE or WebSocket), cancel, history.
2. Plugin UI host: plugins contribute tabs/panels via manifest.
3. Auth (local accounts) before exposing beyond localhost.
4. recon-ng plugin: one recon-ng workspace per case, modules as transforms, marketplace + keys.
   Notes from testing recon-ng 5.1.2: `marketplace`, `workspaces`, `snapshots` only work at global context
   (must `back` out of a loaded module first); `recon-cli` supports -w -m -o -x for non-interactive runs.
5. nmap plugin: visual scan builder with plain-English option descriptions, presets, live output,
   XML parsing into hosts/ports/services entities, history and diff, scope check + confirmation for intrusive scans.
6. Alembic migrations, audit log, notes/evidence/timeline, reports, OpenAPI-generated TS client.

## Also produced earlier (not in the repo)
- recon_gui.py: a Tkinter recon-ng GUI driving recon-ng via pexpect (useful reference for the recon-ng plugin).
- osint_platform_prompt.txt: the full project brief describing the whole vision.

## Session 2 update (Claude Code, 2026-12-20) - branch `phase2-jobs-and-tools`
Done, tested (31 backend tests, strict TS build), committed:
- **Jobs** (ADR 0001): every transform run is a persisted background job (`jobs`, `job_logs` tables) running as an
  asyncio task in the one uvicorn process (`app/jobs.py`, max `OSINT_MAX_JOBS`=2 at once). API: `POST /cases/{id}/jobs`
  (202), `GET /cases/{id}/jobs` (history), `GET /jobs/{id}`, `POST /jobs/{id}/cancel`, `GET /jobs/{id}/stream` (SSE,
  resumable via Last-Event-ID). The old sync `/transforms/run` still works and also records a job.
  Graph data is written only when a job succeeds. Jobs left running by a restart are marked failed. UI: Jobs panel.
- **Scope check** stays in `routes/cases.py:start_transform_job`, the only way a transform/job starts.
  Netblocks are now scope-checked too (must lie entirely inside a scope CIDR). UI confirms before active transforms.
- **SDK additions** (ADR 0002): `LogLine` (stream output), `run_process(argv, allow=...)` (safe subprocess: argv list,
  allowlist, no shell, killed with its process group on cancel/timeout), `@transform(timeout=...)`, `plugin_data_dir(id)`.
- **nmap plugin** (`plugins/nmap`): quick scan (`-T4 -F`), service scan (`-T4 -sV --version-light`), ping sweep (`-sn`);
  unprivileged; targets validated; XML saved in `data/plugins/nmap/scans/` and parsed into ip / host / `port` entities.
  Verified with a real scan of 127.0.0.1.
Known gaps / decisions still open:
- Not yet run on Kali. Venv here was Python 3.14 (docs say 3.12+; works). npm blocks esbuild's postinstall script, build still works.
- No auth: keep it on 127.0.0.1. No job-history pruning. Should the sync `/transforms/run` endpoint stay long-term?
- recon-ng plugin not started (use `run_process` with `recon-cli -w <workspace> -m <module> -o ... -x`).
- nmap scan builder UI needs the plugin UI host (ROADMAP #2). A cancelled scan adds nothing to the graph.

## Backups and moving to Kali (no GitHub remote for now)
- The repo lives on one disk only: copy it to another drive now and then, or make a bundle:
  `git bundle create ../osint.bundle --all` (contains every commit and branch; uncommitted work and `data/` are NOT in it).
  Case data is `data/osint.db` (+ `data/plugins/`): copy it separately if you want to keep it.
- On Kali: `git clone osint.bundle osint-platform && cd osint-platform && git checkout phase2-jobs-and-tools`,
  then `make setup && make build` (the venv and node_modules do not transfer between machines), then `make run`.
- Then repeat the click test on Kali (Kali's nmap/Python may differ): new case -> scope `127.0.0.1` -> add ip `127.0.0.1`
  -> select it -> run "Nmap: quick port scan" -> confirm -> watch the Jobs panel; ports appear in the graph.

## Session 3 update (Claude Code, 2026-12-20) - branch `phase2-jobs-and-tools`, phases 3-10 done
All committed; 71 backend tests pass; strict TS build passes; UI clicked through in headless Firefox
(cases, palette, side panel tabs, Nmap, recon-ng, Bulk import, Plugins, Account; setup/logout/login).
- **3 Migrations** (ADR 0003): Alembic in `apps/api/migrations`, applied at startup; old create_all DBs are stamped.
  `make migration m="..."`. SQLite: foreign keys ON, WAL. Finished jobs pruned after 90 days (`OSINT_JOB_RETENTION_DAYS`).
- **4 Plugin UI host** (ADR 0004): manifest `ui: tabs:`; `plugins/<id>/frontend/index.tsx` imports only
  `@osint/plugin-ui`; `@action` endpoints; `current_run()`; plugin backends may span several files.
- **5 Auth** (ADR 0005): first-run account screen, scrypt, HttpOnly/SameSite=Strict cookie, every /api route
  protected, login throttling, Origin check, `make reset-password u=NAME`. Still binds to 127.0.0.1.
- **6 Settings + secrets** (ADR 0006): manifest `settings:`; secrets in `data/secrets.json` (0600), never returned,
  masked in job output; Plugins page -> Settings.
- **7 recon-ng** (ADR 0007): workspace `osint_case_<id>`, private HOME under data/plugins/recon_ng/home (setting
  `home_dir` to share), keys synced into keys.db, marketplace tab, `run_module` + 4 passive presets.
  ONLY TESTED WITH A FAKE recon-cli (`apps/api/tests/fixtures/fakebin`): verify on Kali.
- **8 nmap part 2** (ADR 0008): scan builder (allowlisted option catalog with plain-English help, live command
  preview, root-only options refused unless running as root), presets, per-case history + diff.
- **9 Case work** (ADR 0009): notes + evidence files (sha256, download-only), timeline, HTML/Markdown report.
  Audit log dropped by the owner (single user).
- **10 Polish** (ADR 0010): OpenAPI-generated TS types (`make api-types`, drift test), Ctrl+K palette, saved graph
  views, path finding, `needs_options` transforms hidden from the sidebar.
Owner decisions: no GitHub/Copilot; single user; backups by copying the repo/bundle + `data/`.
Kali checks to do: recon-ng tab (refresh marketplace, install recon/domains-hosts/hackertarget, run on a domain),
nmap builder scan, login setup. Next ideas: docs/ROADMAP.md "Next".

## Session 4 update (Claude Code, 2026-12-20) - branch `phase2-jobs-and-tools`, phases 11-13
84 backend tests pass; strict TS build passes; every new page screenshotted in headless Firefox (Marionette).
- **11 UI redesign** (ADR 0011): top bar (case switcher, scope badge, Ctrl+K button, jobs indicator, **profile menu**
  top-right with Plugins & API keys / Account & password / Log out); grouped collapsible sidebar (Case: Graph, Assets,
  Domains, Notes, Evidence, Report; Tools: plugin tabs); Timeline removed from the UI (owner request; API kept);
  graph workspace with draggable dividers (palette | graph | inspector, jobs dock below; sizes in localStorage);
  Maltego-style entity palette (quick add with type detection, drag a type onto the canvas); own tree layout
  (`treeLayout.ts`, default "Tree →") with orthogonal links; zoom clamped so a single node is not huge; right-click
  transform menu; legend with counts.
- **12 OpenVAS** (ADR 0012): `plugins/openvas`, GMP over gvmd's socket/TLS (stdlib, no gvm-cli); scan as a job
  (progress, cancel = stop_task), report import, tab. ONLY TESTED WITH A FAKE gvmd: verify on Kali
  (`sudo usermod -aG _gvm $USER`, then set username/password in Plugins & API keys).
- **13 ReconUI merged** (ADR 0013): `app.sdk.fetch` (SDK contract addition), `plugins/passive_intel` (keyless
  subdomains/DNS profile/RDAP/RIPEstat/InternetDB/org search/footprint pipeline + active `probe`), core **Assets**
  (Censys-style query language + facets + drawer + CSV) and **Domains** pages, **Recon runner** tab.
  ONLY TESTED WITH MOCKED SOURCES: run a footprint of a domain you own on Kali to check the live APIs.
Kali checks to do: OpenVAS tab connects + a scan of a lab host; passive footprint of a real domain; graph layouts on a
big case; everything from the session 3 list.

## Session 5 update (Claude Code, 2026-12-21) - branch `phase2-jobs-and-tools`, ADR 0016
94 backend tests pass; strict TS build passes; clicked through in headless Firefox (Marionette): right-click menu
scrolls/fits, break out, double-click rename, Data page.
- **Data folder moved out of the repo** to `~/.local/share/osint-platform` (`OSINT_DATA_DIR` still wins). First
  start copies an old `<repo>/data` there (old folder kept, `MOVED.txt` added). Fixes "every update = new account,
  re-enter OpenVAS password, re-install recon-ng modules". `make where | backup | restore f=...`.
  Profile → **Data folder & backup** (paths, sizes, backup download WITHOUT secrets; `make backup` includes them).
- **Plain-text cases**: `<data>/cases/<id>-<name>/case.txt|entities.csv|links.csv|report.md`, rewritten ~3 s after
  each change (`case_files.touch`).
- **Several graphs per case**: tabs above the canvas; right-click → Break out (moves the branch that hangs only off
  the node; shared nodes stay); jobs/adds land in the open graph; main graph shows anything in no graph.
- **Rename entities**: double-click a node / menu "Rename…" / inspector pencil (value + display name).
Kali checks: after extracting the new code, `make run` once and confirm the old account/keys/cases are there
(they are copied from the old `data/` folder if it is still in the project folder).

## Session 6 update (Claude Code, 2026-12-21) - ADR 0017
108 backend tests; strict TS build; Automations + Tools pages checked in headless Firefox.
- nmap: 15 more built-in presets (web, TLS, remote access, DBs, mail, SMB, deep, quiet, firewall, root-only SYN/UDP/OS).
- `plugins/people` and `plugins/recon_tools` (+ Screenshots tab), passive_intel extras, `fetch(as_bytes=True)`.
- Automations (event bus), merge on rename clash, web restore (applied at next start), response models for the rest.
- Owner: no case archive/import/export for now.
Kali checks: install the new tools from Profile → Tools and run each transform once; report any parse problems.

## Session 7 update (Claude Code, 2026-12-21) - ADR 0018
114 backend tests; strict TS build; Subjects / Breaches / Report / inspector checked in headless Firefox; breach_intel
checked once against the live ransomware.live and RansomLook APIs.
- PI workflow: subjects + dossier, link confidence, intake, activity log, web capture, search launcher, client report.
- `plugins/breach_intel` (ransomware.live + RansomLook), Case → Breaches page, tracker launcher with the owner's list.
- gowitness writes its jsonl (title/status/final URL); tools manifest `manual:` (phoneinfoga); chromium declared.
- Migration 0008 uses plain ADD COLUMN: batch mode would cascade-delete edges (caught by a new upgrade test).
Kali checks: capture a page (needs chromium), run ransomware_claims on a known victim, mark a subject and print reports.

## Session 8 update (Claude Code, 2026-12-21) - ADR 0019 + 0020
132 backend tests; strict TS build; Attack surface / Exploitation / Subjects pages checked in headless Firefox (Marionette).
- **ADR 0019 vuln analysis & exploitation**: asset `criticality` tag (inspector), attack-surface summary per domain
  (`app/attack_surface.py`, worst-first CVE priority from severity + CISA KEV + EPSS), `plugins/vuln_tools`
  (nuclei/nikto/testssl.sh ACTIVE scanners + searchsploit read-only action), `passive_intel.cve_enrich` (keyless
  EPSS+KEV), and a **record-only** Exploitation section (`exploits` table, `routes/offense.py`; the app NEVER
  launches anything). Migration 0009 = plain ADD COLUMN.
- **ADR 0020 PI round 2**: `passive_intel.opencorporates` + `opensanctions` transforms (KEY-GATED — both need the
  owner's own paid/eligible key; launcher links remain the keyless fallback), `likely_emails` (MX-checked name
  patterns), photo EXIF/GPS (`app/exif.py`, evidence `metadata` route, GPS → optional `location` entity), subject
  chronology (`app/chronology.py`, timeline route), entity types photo/vehicle/event.
- ALL tested against fake binaries + mocked HTTP only. First real runs happen on Kali.
Kali checks: tag an asset's criticality + open Attack surface; run nuclei/nikto/testssl on a lab host; cve_enrich a
CVE; read EXIF on a photo with GPS; add OpenCorporates/OpenSanctions keys then run those transforms.
