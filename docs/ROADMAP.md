# Roadmap and intentional extension points
Done (Phase 1): core API, SQLite models, plugin loader + reference plugin, scope check on active transforms,
React shell with case switcher, Cytoscape graph, transform runner, plugin list.
Done: **Jobs** (ADR 0001) - persisted background jobs, SSE output, cancel, history, Jobs panel in the UI.

Done: **`app.sdk.run_process`**, per-transform timeouts, netblock scope check (ADR 0002).
Done: **Alembic migrations** + job-history pruning (ADR 0003). **Plugin UI host** + actions (ADR 0004). **Auth** (ADR 0005). **Plugin settings + secrets store** (ADR 0006). **recon-ng plugin** (ADR 0007, fake-tested; verify on Kali). **nmap builder, presets, history/diff** (ADR 0008). **Notes, evidence, timeline, reports** (ADR 0009).
Done (first cut): **nmap plugin** - quick / service / ping-sweep presets, live output, XML -> ip/host/port entities.

Next, in order:
1. (done)
2. (done)
3. (done)
4. (done)
5. (done)
6. (done; audit log dropped: single user) OpenAPI-generated TS client -> phase 10.
7. Command palette, saved graph views, path finding, event bus/hooks.
Seams left open on purpose: alternate graph backend (see `graph.py`), alternate DB (`OSINT_DB_URL`),
extra entity types (free-form `type` string), auth providers, AI-assist features.
