# 0018 - PI workflow: subjects & dossiers, link confidence, intake + activity log, web capture, search launcher, breach & ransomware intel

Date: 2026-12-21 · Status: accepted

## Context
The owner also does private-investigator work. The platform was built for infrastructure ("what does this domain
lead to"); investigating a person needs a subject-centred view, a way to tell your person from namesakes, a record
of where each fact came from (captured pages with hashes), who the work is for and on what basis, and an audit
trail. They also check ransomware/extortion trackers by hand and asked how that could fit.

## Decision
- **Subjects** (`entities.subject`): any entity can be marked a subject. `GET /cases/{id}/subjects/{eid}/dossier`
  (`app/dossier.py`) walks the case graph from it (direction ignored, depth 1-4, default 2) and groups what it finds
  by kind (names, contact, accounts, people, organizations, places, breaches, infrastructure, other) with the link
  that reaches each item, its path and note/evidence counts. Ruled-out links are not followed; other subjects are
  listed but not walked through. UI: Case → Subjects, right-click → Mark as subject / Open dossier.
- **Link confidence** (`edges.confidence`, `edges.note`): "" / confirmed / likely / possible / ruled_out plus a
  reason. `POST /edges` (manual links), `PATCH /edges/{id}` (rate), `DELETE /edges/{id}`. The graph draws them
  (confirmed green, likely blue, possible dashed, ruled out dotted/faint). Edge JSON gains `confidence`, `note`,
  `origin` (what created the link; `source` stays the source entity id).
- **Case intake** (`cases.intake` JSON, `schemas.Intake`): client, reference, purpose, legal basis, authorized
  by/on, retention date, restrictions. Printed at the top of reports and case.txt.
- **Activity log** (table `activity`, `app/activity.py`): who did what (entity add/rename/merge/delete, subject,
  link add/rate/delete, runs incl. automation, notes, evidence, captures, case changes, report downloads), logged
  in the same transaction as the change. `GET /cases/{id}/activity`; printed in the full report. Brings back
  the per-case audit log that was dropped early on: client work needs it.
- **Web capture** (`app/capture.py`, `POST /cases/{id}/captures`): HTTP GET (status, final URL, a few headers)
  + headless Chromium screenshot and rendered DOM when Chromium is installed, + a manifest JSON with UTC time and
  the SHA-256 of each file. All stored as evidence (`evidence.meta`). Captures are NOT scope-checked: they are
  one visit to a public page the analyst chose (a profile, a post), like opening it in a browser. Only http(s).
- **Reports**: subject sections, confidence + reason on every relationship, a separate "Ruled out" table,
  evidence capture details, activity log. `confirmed_only=true` = client version (only confirmed links and what
  they touch, no job history/activity log).
- **Search launcher** (`apps/web/src/searchLinks.ts`): per entity type, ready-made searches (Google/Bing dorks,
  profile URLs, CourtListener, OpenCorporates officers, OpenSanctions, reverse image search, maps, the owner's
  list of ransomware trackers). They open in the analyst's own browser; the app never visits them. People-search
  / data-broker sites are deliberately not included. "Add a finding" turns a result into an entity linked to the
  subject with a rating, optionally captured.
- **`plugins/breach_intel`**: `ransomware_claims` (domain/company → breach + threat_actor) from the free keyless
  APIs of ransomware.live (`/v2/searchvictims/<word>`) and RansomLook (`/api/search?q=`, not `query` as its docs
  say). Each claim has `match`: domain > exact name > name only. Stored: victim, group, dates, country, sector,
  tracker page links, infostealer counts. NEVER stored: leak-site URLs (`claim_url`, onion locations), post
  descriptions (they carry archive passwords), magnet links, leak-page screenshots, group contact channels.
  `group_profile` (threat_actor): description, first seen, aliases, public references. Case → Breaches lists
  every breach entity (HIBP + claims) with what it affects and the tracker launcher.
- New entity types in the UI catalog: `threat_actor`, `address`.
- **Tools manifest**: optional `manual:` text for programs with no apt/pipx package (phoneinfoga), shown on the
  Tools page. recon_tools declares `chromium` (gowitness + captures).
- gowitness 3.x now writes `--write-jsonl` (title, status, final URL; silences its "no writers" warning), with
  fallbacks to the bare 3.x and the 2.x command lines.

## Migration note (important for future migrations)
0008 adds columns with plain `ALTER TABLE ADD COLUMN` (`op.add_column`), NOT `batch_alter_table`. Batch mode
rebuilds the table (copy, DROP, rename); with `PRAGMA foreign_keys=ON` dropping `entities` cascades and deletes
every edge, note and graph membership. A test upgrades a populated 0007 database and checks the links survive.

## Consequences
- Not done in this round (suggested next): OpenCorporates/OpenSanctions transforms, person → likely emails,
  photo EXIF, subject chronology, more PI entity types.
- Tracker APIs are third-party and unauthenticated; they may rate-limit or change shape (parsers are tolerant).
