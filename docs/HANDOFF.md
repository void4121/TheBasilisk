# Handoff: context from the original claude.ai session (2026-12-20)

Save this file as docs/HANDOFF.md in the osint-platform project. Read AGENTS.md first, then this file, then docs/ROADMAP.md.

## Who / what
- Owner is learning recon-ng and building a self-hosted, modular OSINT + Kali toolkit web app.
- Runs on Kali Linux, machines with ~8 GB RAM. Keep it lightweight: native install, SQLite, no Docker/Postgres/Neo4j required.
- GitHub Copilot and future Claude sessions will extend the code, so clarity, small files and docs matter.

## Decisions already made
- Backend: Python 3.12 + FastAPI + SQLAlchemy 2 + SQLite. Frontend: React + Vite + TypeScript (strict) + Tailwind 4 + Cytoscape.js.
- Maltego-style model: entities + edges per case; plugins provide transforms (entities in -> entities/edges out).
- Plugins live in plugins/<id>/ with plugin.yaml and may import only app.sdk.
- Active transforms (passive=False) are blocked outside the case scope. No shell=True anywhere.
- Production = one uvicorn process serving API + built UI on 127.0.0.1:8000 (measured ~70 MB RAM).

## Status
Phase 1 done and tested: core API, models, plugin loader, dns_basic reference plugin, scope check,
React shell with case switcher, graph, transform runner, plugins page. Backend test: apps/api/tests/test_api.py.

## Next (agreed order)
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
