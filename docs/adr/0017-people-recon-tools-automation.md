# 0017 - People OSINT and Kali recon plugins, more passive sources, automations, merge, web restore, typed routes

Date: 2026-12-21 · Status: accepted

## Context
Person searches gave almost nothing: no transform took `person` or `phone`, `email` only had email → domain. The
roadmap listed more Kali tools, ReconUI's extension sources, an event bus, entity merge, web restore of backups,
response models for the remaining routes and a decision on the sync run endpoint. Case archive/import/export:
dropped by the owner for now.

## Decision
- **`plugins/people`**: maigret, sherlock, holehe, theHarvester, phoneinfoga (optional; built-in calling-code
  table otherwise), Gravatar (keyless), HIBP per email (secret `hibp_api_key`), username guesses from a name. New
  entity types `account` (value = profile URL or `site: owner`) and `breach`. Parsers are pure functions accepting
  several output shapes (`backend/parse.py`).
- **`plugins/recon_tools`**: subfinder, amass (passive); dnsrecon, whatweb, httpx-toolkit, gowitness (active).
  Active transforms accept only domain/host/ip: those are what `graph.in_scope` checks, a `url` would bypass the
  scope check (golden rule 3). Screenshots tab reads images via an `@action` (data URLs, size-capped).
- **`passive_intel` extras** (`backend/extras.py`): GitHub/GitLab code search (tokens as secrets), HIBP breaches of
  a domain, Wayback documents + exiftool metadata (archived copies only, never the live site), cloud bucket name
  guesses on S3/GCS/Azure (ACTIVE, domain only, entity type `bucket`), RIPEstat BGP neighbours, APNIC/LACNIC/AFRINIC
  RDAP search (best effort: support differs per registry), OTX DNS history.
- **SDK contract addition**: `fetch(..., as_bytes=True)` returns raw bytes (for documents). Backwards compatible.
- **Event bus** `app/events.py` (in-process subscribe/emit). `entities_added` is emitted for NEW entities by
  `POST /entities` (depth 0) and by jobs (depth of the job). `graph.upsert_entity(created=set)` reports new ids.
- **Automations** `app/automation.py`, table `auto_rules` (migration 0007), routes `/cases/{id}/automations`,
  Case → Automations page. A rule = (entity type, transform). Runs ALWAYS go through
  `routes/cases.py:start_transform_job` (scope check intact); a refused run is stored as a failed job
  "automation skipped: ...". Chains stop at depth 3; max 10 jobs and 500 entities per event; transforms that need
  tab options can't be automated. Jobs started by a rule carry `params.auto = {rule, depth}` ("auto" badge).
  Jobs are asyncio tasks, so the subscriber hops to the loop with `call_soon_threadsafe` (routes run in threads).
  Plugin-defined hooks are NOT offered: anything that touches the network must stay a transform.
- **Merge on rename**: `PATCH /entities/{id}` with `merge: true` folds the entity into the existing one with that
  value (links, notes, evidence, graph tabs move; duplicate/self links dropped; attrs merged, target wins).
- **Web restore**: `PUT /api/v1/system/restore` (raw zip body) is validated and parked next to the data folder;
  `db.py` applies it at the next start before opening the database (bad file -> `.failed`, data untouched).
  `DELETE` cancels. The current folder is kept as `.before-restore-<time>`.
- **Response models** for auth status, notes, evidence, timeline, plugins, plugin settings, tools; the UI's types
  for them now come from the generated OpenAPI file instead of hand-written interfaces.
- **Sync `POST /cases/{id}/transforms/run`**: kept but marked deprecated in OpenAPI (scripts/tests); the UI no
  longer has a client for it. New code uses `/jobs` + SSE.

## Consequences
- All new tools are tested only against fake programs/mocked APIs: verify on Kali (output formats drift).
- Automations can create a lot of jobs on a big case; MAX_JOBS still limits how many run at once.
