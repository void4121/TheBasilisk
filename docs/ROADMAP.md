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
- People OSINT + Kali recon tools plugins, more passive sources, automations (event bus), merge on rename, web restore, typed routes (ADR 0017).
- PI workflow: subjects & dossiers, link confidence, case intake, activity log, web capture, search launcher, breach & ransomware intel, gowitness results file (ADR 0018).

## Next (suggestions, not agreed yet)
1. Verify on Kali against the real programs/APIs: recon-ng, OpenVAS, passive footprint, the people tools
   (maigret, sherlock, holehe, theHarvester, phoneinfoga) and recon tools (subfinder, amass, dnsrecon, whatweb,
   httpx-toolkit, gowitness); fix parser differences in each plugin's `backend/parse.py`.
2. PI round 2: OpenCorporates officers + OpenSanctions transforms, person → likely emails, photo EXIF/GPS from
   evidence, subject chronology (dated facts on a timeline), more entity types (vehicle note, date of birth attr).
3. Case delete/archive, import/export of one case: NOT wanted for now (owner, 2026-12-21).

## Seams left open on purpose
Alternate graph backend (`graph.py`, incl. `shortest_path`), alternate DB (`OSINT_DB_URL`), extra entity types
(free-form `type` string), auth providers (`routes/auth.py`), AI-assist features.
