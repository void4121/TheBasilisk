# 0020 - PI round two: company/sanctions lookups, likely emails, photo EXIF, subject chronology

Date: 2026-12-21 · Status: accepted

## Context
ADR 0018 turned the platform into a usable private-investigation workflow (subjects, dossiers, link confidence,
captures, search launcher). The owner, who does PI work, asked for a second round of depth: company-registry and
sanctions lookups as real transforms (not just launcher links), person → likely emails, photo metadata (camera +
GPS) from evidence, a per-subject chronology, and a few more entity types.

## Decision
- **People-intel transforms** (`plugins/passive_intel/backend/people_intel.py`):
  - `opencorporates` (person/company): officer/director roles and the company record. **Key-gated** on secret
    `opencorporates_token` — OpenCorporates has no keyless API and the token is a paid plan. Off unless the analyst
    adds their own key; 401/403 surface a clear "needs a paid token" error.
  - `opensanctions` (person/company): sanctions-list and PEP matches. **Key-gated** on `opensanctions_api_key`
    (`Authorization: ApiKey …`). Its free tier is non-commercial / public-interest only and `/search` is billed per
    request, so it is off by default with that caveat in the setting help. Yields `possible_sanctions_match` leads.
  - `likely_emails` (person + domain/company): generates common address patterns (`first.last@`, `flast@`, …) and,
    when the domain has MX, emits them as `email` entities linked `possible_email` — labelled guesses, never
    asserted. `email_patterns(name, domain)` is a pure, unit-tested helper.
  - Registered via `from .people_intel import *` in `transforms.py`; `__all__` lists the three transforms.
- **Photo EXIF** (`app/exif.py`, `POST /cases/{id}/evidence/{eid}/metadata`): runs `exiftool -json` on an evidence
  file via `run_process` and returns readable metadata, camera software and any embedded people. GPS is parsed to
  `{lat, lon, value, maps_url}`; with `create_location=true` it adds a `location` entity from the coordinates and a
  `photo_location` edge to the evidence's entity. Activity-logged. UI: a **metadata** button per evidence row that
  expands to show the fields, GPS (map link) and a **Create location entity** action.
- **Subject chronology** (`app/chronology.py`, `GET /cases/{id}/subjects/{id}/timeline`): builds a newest-first
  timeline from dated attributes across the dossier (depth ≤ 3), plus evidence capture times and dated notes.
  UI: a **Chronology** section on the subject page (hidden when there are no dated facts).
- **New entity types** (`entityTypes.ts`): `photo`, `vehicle`, `event`. `photo` joins the dossier "online" section
  and triggers the reverse-image launcher; `AddFinding`'s existing relationship presets (relative_of, associate_of,
  alias_of, works_at, lived_at …) cover the new link kinds.

## Consequences
- Two lookups need the analyst's own paid/eligible key; this is intentional (licensing), surfaced in the UI, and
  the launcher links remain as a keyless fallback.
- `exiftool` is a declared tool of `passive_intel`; metadata reading no-ops cleanly if it is absent.
- Everything above was tested against fake binaries and mocked HTTP; first real runs happen on Kali. See ADR 0013
  (`sdk.fetch`), 0017 (automation/events) and 0018 (subjects/captures) for the pieces this builds on.
