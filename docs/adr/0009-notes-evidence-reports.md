# 0009 - Notes, evidence, timeline, reports

Date: 2026-12-20 · Status: accepted (audit log dropped: single-user tool)

## Decision
- `notes` (case, optional entity, body; deleted with their entity) and `evidence` (case, optional entity -> SET NULL
  on entity delete, filename, description, size, sha256) tables, migration 0004.
- Evidence bytes live in `data/evidence/case_<id>/<sha256>` (identical files stored once). Upload is the raw request
  body (`PUT /cases/{id}/evidence?filename=...`), streamed to disk while hashing, limit `OSINT_EVIDENCE_MAX_MB` (50).
  Filenames are reduced to a safe basename. Downloads are always `application/octet-stream` attachments with
  `nosniff`, so an uploaded HTML/SVG file can never run in the app's origin.
- Timeline (`GET /cases/{id}/timeline`) is computed from existing rows (entities, jobs, notes, evidence); no new table.
- Reports (`GET /cases/{id}/report?format=html|md`): HTML is self-contained, every value HTML-escaped, served with
  `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'` and print CSS; PDF = browser print.
  No PDF library (keeps the install light).
- UI: the Cases page side panel has tabs Selection (incl. the entity's notes/evidence), Notes, Evidence, Timeline, Report.

## Consequences
- Back up `data/evidence/` together with the DB.
