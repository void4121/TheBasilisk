# 0013 - `app.sdk.fetch` for public web APIs; ReconUI merged as `passive_intel` + Assets/Domains pages

Date: 2026-12-20 · Status: accepted

## Context
The owner had a separate single-file tool (ReconUI) with Censys/Shodan-style passive discovery from keyless sources
and asked to merge whatever this platform lacked. Plugins had no sanctioned way to make HTTP requests.

## Decision
- **SDK contract change**: `app.sdk.fetch(url, *, params, headers, as_json=True, timeout=25, retries=2,
  max_bytes=16 MB, ok_status=(200,))` and `FetchError` (`app/http.py`, httpx, already a dependency). http/https only,
  timeout clamped to 1-120 s, response size cap, retries with backoff on network errors/429/5xx, at most 4 concurrent
  requests per host, generic User-Agent (nothing about the user). Tests replace `app.http._transport` with an
  `httpx.MockTransport`. Plugins must use it instead of their own HTTP clients.
- **Plugin `passive_intel`**: ReconUI's discovery/enrichment/probe logic as transforms (see its README). Passive
  transforms contact only third-party services; `probe` (TCP connect/banner/TLS/HTTP with asyncio sockets, no program
  started) is active and scope-checked. ReconUI's guard rails are kept (shared-infra denylist, confidence tiers,
  CVE/CPE wording, no auto-escalation).
- **Core pages** (frontend only, built from `/cases/{id}/graph`): **Assets** (per-IP host records; ReconUI's query
  language: AND/or/-NOT/quotes/field:value/has:, facets, host cards, detail drawer with actions, CSV export with
  formula neutralisation) and **Domains** (profile cards; subdomain table with dangling-CNAME / private-IP flags).
  A single IP/CIDR/domain typed in Assets search adds it and starts the passive lookup (toggle).
- ReconUI pieces *not* carried over: its own job/file storage, token auth and HTTP server (the platform has jobs,
  login and a DB); the "load candidates" step is replaced by netblock entities with `confidence`/`reason` attributes.

## Consequences
- Core UI references `passive_intel.*` / `openvas.scan` transform ids only behind `has(tid)` checks, so the pages work
  (minus those buttons) when the plugin is absent.
