# 0016 - Data folder outside the code, plain-text case files, several graphs per case, entity rename

Date: 2026-12-21 · Status: accepted

## Context
Owner feedback after using the platform on Kali:
1. Every new version (tarball) meant recreating the account, re-entering the OpenVAS password and re-installing
   recon-ng modules: all of it lived in `<repo>/data/`, which a fresh copy of the code does not have.
2. They want cases readable as plain text files, without the app.
3. Some scans return so much that one graph per case is unreadable: "break out" part of it into its own graph.
4. Entities (e.g. one dropped from the palette) could not be renamed; the right-click menu could not scroll.

## Decision
- **Data folder** `config.DATA_DIR` defaults to `$XDG_DATA_HOME/osint-platform` (= `~/.local/share/osint-platform`),
  still overridable with `OSINT_DATA_DIR`. On first start (when that folder has no `osint.db` and no
  `OSINT_DATA_DIR` is set) `app.datadir.adopt_legacy_data` COPIES `<repo>/data` there and leaves a `MOVED.txt`
  in the old folder. Nothing is deleted. `make where` prints the folder.
- **Backups**: `make backup [f=...]` zips the whole folder incl. `secrets.json` (file 0600, written on the machine);
  `make restore f=...` replaces the folder (server must be stopped; old folder kept as `.before-restore-<time>`;
  zip paths validated; a backup without secrets keeps the current `secrets.json`). The web UI
  (`GET /api/v1/system/backup`, Profile → Data folder & backup) offers the same zip WITHOUT `secrets.json`:
  golden rule 5 (secrets never returned by the API) stays intact. The DB goes in via SQLite's backup API.
- **Plain-text case files** (`app/case_files.py`): `<data>/cases/<id>-<name>/case.txt`, `entities.csv`,
  `links.csv`, `report.md`. Routes/jobs call `case_files.touch(case_id)`; a background task started in the app
  lifespan rewrites touched cases every 3 s (also all cases at startup, and once more at shutdown). Atomic writes;
  the DB stays the source of truth, these files are never read back. `POST /api/v1/system/case-files` rewrites all.
- **Several graphs per case** (tables `case_graphs`, `graph_members`, migration 0006). Entities and edges still
  belong to the case (dedupe per case unchanged, Assets/Domains/report see the whole case). A graph shows a set of
  entities; an edge is shown when both ends are. The **main** graph (lowest id, created on demand) also shows every
  entity that is in no graph, so plugins that know nothing about graphs can never "lose" an entity.
  - `POST /cases/{id}/entities` and `RunIn` (jobs) take an optional `graph_id` (None = main); a job's results join
    the graph it was started from (stored in `job.params.graph_id`; deleted graph -> main).
  - `GET/POST /cases/{id}/graphs`, `PATCH/DELETE /cases/{id}/graphs/{gid}` (main cannot be deleted; deleting a
    graph returns its entities that are nowhere else to main), `POST .../{gid}/remove` (non-main only).
  - `POST .../{gid}/breakout {entity_ids, name, move}`: new graph = the roots + everything reachable along edge
    direction inside the source graph. `move` takes out of the source only the part that hangs *only* off the
    branch (iterated: a node with an incoming link from outside the branch stays, and so does what only it feeds).
    Roots stay in both graphs as the bridge.
  - UI: tabs above the canvas (double-click renames, × deletes, + new); right-click / inspector "Break out";
    open tab remembered per case in localStorage. Plugin tab SDK unchanged (no graph id: main).
- **Entity rename**: `PATCH /cases/{id}/entities/{eid} {value?, label?}`; value normalised like on create, 409
  if the case already has that type+value (no silent merge). A label that just mirrored the value follows it.
  UI: double-click a node, context menu "Rename…", or the pencil in the inspector.
- Context menu: header + actions fixed, transform list scrolls, filter box above 8 transforms, placed after
  measuring so it always fits the window. (`menuBox` lost `overflow-hidden`, which beat `overflow-auto`.)

## Consequences
- Updating the code no longer touches user data. Old `<repo>/data` folders stay until the owner deletes them.
- Saved views store positions by entity id, so they work in any graph (missing ids are ignored).
- Deleting an entity still deletes it from the whole case; "Remove from graph" is the non-destructive action.
- Not done: merging two entities on a rename clash, restoring a backup from the web UI (needs a restart anyway).
