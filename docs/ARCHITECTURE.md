# Architecture (v0.1)
```
browser (React shell + GraphView) --HTTP/JSON--> FastAPI core --SQLAlchemy--> SQLite (data/osint.db)
                                                   |
                                      plugin loader (plugins/*/plugin.yaml)
                                                   |
                                   transforms (async generators) -> EntityOut / EdgeOut
```
- **Core** owns: cases, entities, edges (with `source` provenance), scope checks, plugin loading, API.
- **Plugins** own: tool integration logic and any private data (`data/plugins/<id>/`).
- **Transform contract:** `async def fn(inputs: list[InputEntity], options: dict)` yields `EntityOut`/`EdgeOut`.
  The core dedupes (case, type, normalized value) and stamps `source="transform:<plugin>.<id>"`.
- **Active vs passive:** `passive=False` transforms are refused when the target is outside the case scope.
- **Manifest** `plugin.yaml`: `schema_version: 1`, `id`, `name`, `version`, `description`, `entry`.
- **API** is versioned under `/api/v1`; OpenAPI at `/docs` when the server runs.
- **Production:** `make build && make run` serves the built UI and API from one process (~150-300 MB RAM).
