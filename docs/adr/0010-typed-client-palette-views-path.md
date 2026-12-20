# 0010 - Typed API client, command palette, saved graph views, path finding

Date: 2026-12-20 · Status: accepted

## Decision
- **Typed client**: `scripts/export_openapi.py` writes `apps/web/openapi.json` from the app (no server needed);
  `openapi-typescript` (dev dependency) generates `apps/web/src/generated/openapi.ts`; `api.ts` takes `Case`,
  `Node`, `Edge`, `Job`, views and path types from it. `make api-types` does both. `tests/test_openapi.py` fails
  when the committed schema is stale. Routes gained `response_model`s (graph, entities, path, views) so the
  generated types are meaningful; untyped routes keep hand-written types for now.
- **Command palette** (Ctrl/Cmd+K): pages, plugin tabs, cases, every entity ("Find ..." selects and centres it),
  transforms for the selection, report. Pure frontend.
- **Saved graph views**: `graph_views` table (migration 0005): name, node positions, hidden entity types, zoom/pan;
  `GET/PUT/DELETE /cases/{id}/views` (PUT overwrites by name). The type filter chips hide/show entity types.
- **Path finding**: `GET /cases/{id}/path?source=&target=` -> BFS in `graph.py:shortest_path` (direction ignored);
  the UI highlights the path and fades the rest. Kept server-side so a graph backend can replace it.
- `GraphView.tsx` stays the only cytoscape importer; it exposes a small `GraphHandle` (viewport, restore, focus,
  fit, relayout) via a ref.
- `@transform(needs_options=True)` marks transforms that only make sense from their plugin tab (nmap custom
  scan, recon-ng run module); the generic sidebar and palette hide them.

## Consequences
- After changing a route or schema: `make api-types` and commit `openapi.json` + `generated/openapi.ts`.
