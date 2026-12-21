# 0015 - Manifest `tools:`, one-click installs, and UI themes

Date: 2026-12-21 · Status: accepted

## Context
The owner wants an "install tools" button in the profile instead of finding packages by hand, and better colour
and theming. More tool plugins (person OSINT, theHarvester, subfinder...) are coming, each needing programs.

## Decision
- **Manifest contract addition** `tools:` (optional list): `bin` (program name), `apt` and/or `pipx` (package
  names, regex-validated), `version_args` (short plain options), `purpose`. Validated by `app.tools.parse_tools`;
  a bad entry makes the manifest bad (plugin shows the error, app keeps running).
- **Core** `app/tools.py` + `routes/tools.py`: `GET /api/v1/tools` (declared tools, path, version),
  `POST /api/v1/tools/install {plugin_id, bin, method}`, `GET /api/v1/tools/installs/{id}` (status + log).
  Only packages declared in a manifest can be installed, with one of two fixed argv lists:
  `pkexec env DEBIAN_FRONTEND=noninteractive apt-get install -y <pkg>` (the desktop's polkit window asks for the
  password; the app never sees it) or `pipx install <pkg>` (user level). One install at a time. The page also
  shows the command to copy (`sudo apt install -y <pkg>`), the fallback when there is no polkit agent.
- `run_process` and the tools page also look in `~/.local/bin` (pipx) and `~/go/bin`, which a service's PATH may lack.
- **Themes** (frontend only): `index.css` maps Tailwind's `zinc` (neutrals) and `sky` (accent) scales to CSS
  variables via `@theme inline`; themes set the variables on `<html data-theme>`, an optional `data-accent`
  overrides the accent. Six themes, ten accents, optional glow; stored in localStorage (`osint.ui.theme`), applied
  before first paint. Status colours (red/amber/emerald) and entity-type colours are fixed on purpose. The graph
  reads the variables (`theme.ts:cssVar`) and recolours on the `osint:theme` event.

## Consequences
- Code keeps writing `zinc-*`/`sky-*` classes; they are now "neutral" and "accent". New raw colours in TS must
  come from `cssVar()`, not hex, or they will ignore the theme.
- Installing software from a web page is a privileged action: it stays behind login + the origin check (ADR 0005),
  the manifest allowlist, and polkit's own password prompt.
