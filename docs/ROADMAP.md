# Roadmap and intentional extension points

## Done
- Phase 1: core API, SQLite models, plugin loader + reference plugin, scope check, React shell, graph, plugin list.
- Jobs: background runs, live SSE output, cancel, history (ADR 0001).
- `run_process` safe subprocess helper, per-transform timeouts, netblock scope check, nmap plugin (ADR 0002).
- Alembic migrations, SQLite pragmas, job-history pruning (ADR 0003).
- Plugin UI host: plugin tabs, `@action`s, `current_run()`, multi-file plugins (ADR 0004).
- Local accounts / login / sessions (ADR 0005).
- Plugin settings + secrets store (ADR 0006).
- recon-ng plugin: workspace per case, marketplace, keys, module transforms (ADR 0007) - tested with a fake recon-cli.
- nmap scan builder, presets, per-case history and diff (ADR 0008).
- Notes, evidence files, timeline, HTML/Markdown reports (ADR 0009). Audit log dropped (single user).
- Typed API client, command palette, saved graph views, path finding (ADR 0010).

- UI redesign (ADR 0011), OpenVAS plugin (ADR 0012), `app.sdk.fetch` + ReconUI merged as `passive_intel`, Assets and Domains pages (ADR 0013).
- Graph Select/Pan modes, own wheel zoom, keyboard shortcuts, bulk delete (ADR 0014).
- Profile → Tools & installs (manifest `tools:`, pkexec/pipx installs) and Appearance themes (ADR 0015).
- Data folder outside the repo + backups + plain-text case files, several graphs per case (break out), entity rename (ADR 0016).

## Next (suggestions, not agreed yet)
1. Verify recon-ng against the real tool on Kali; fix any CLI/schema differences in `plugins/recon_ng/backend/`.
2. More Kali tool plugins (e.g. theHarvester, whois, dnsrecon, subfinder, amass, whatweb, httpx, gowitness screenshots) - copy `plugins/nmap`.
   ReconUI's extension list: GitHub/GitLab secret search, HIBP domain check, exiftool on documents, cloud bucket checks, BGP peers (bgp.he.net), APNIC/LACNIC/AFRINIC search, DNS history.
3. Event bus / hooks (plugins react to "entity added", "job finished").
4. Case delete/archive, import/export of a single case (zip of DB rows + evidence). Merge entities on rename clash.
5. Response models for the remaining routes (plugins, notes, timeline) so more of the UI is typed from OpenAPI.

## Seams left open on purpose
Alternate graph backend (`graph.py`, incl. `shortest_path`), alternate DB (`OSINT_DB_URL`), extra entity types
(free-form `type` string), auth providers (`routes/auth.py`), AI-assist features.
