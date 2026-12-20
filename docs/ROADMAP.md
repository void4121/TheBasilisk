# Roadmap and intentional extension points
Done (Phase 1): core API, SQLite models, plugin loader + reference plugin, scope check on active transforms,
React shell with case switcher, Cytoscape graph, transform runner, plugin list.
Done: **Jobs** (ADR 0001) - persisted background jobs, SSE output, cancel, history, Jobs panel in the UI.

Done: **`app.sdk.run_process`**, per-transform timeouts, netblock scope check (ADR 0002).
Done (first cut): **nmap plugin** - quick / service / ping-sweep presets, live output, XML -> ip/host/port entities.

Next, in order:
1. **Test on Kali** with real targets you are authorised to scan; job history pruning.
2. **Plugin UI host** - plugins contribute tabs/panels (manifest `ui:` section; shell renders them). `TODO(owner-idea)`
3. **Auth** - local accounts (hashed), session/token. Currently relies on 127.0.0.1 binding only. NOT safe to expose.
4. **recon-ng plugin** - one workspace per case, modules as transforms, keys via secrets store.
5. **nmap plugin, part 2** - visual scan builder with plain-English option explanations (needs #2), user presets,
   scan history + diff (raw XML already kept in data/plugins/nmap/scans/).
6. **Alembic migrations**, audit log, evidence/notes/timeline, reports (MD/HTML/PDF), OpenAPI-generated TS client.
7. Command palette, saved graph views, path finding, event bus/hooks, secrets store, per-plugin config UI.
Seams left open on purpose: alternate graph backend (see `graph.py`), alternate DB (`OSINT_DB_URL`),
extra entity types (free-form `type` string), auth providers, AI-assist features.
