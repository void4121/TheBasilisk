# dns_basic
Reference plugin. Transforms: `email_to_domain` (offline), `domain_to_ip` (DNS lookup, active).
Copy this folder and edit `plugin.yaml` + `backend/transforms.py` to create a new plugin.
Transforms run as background jobs; yield `LogLine("text", "stdout"|"stderr")` to show progress in the Jobs panel.
It also shows a plugin UI tab: `frontend/index.tsx` ("Bulk import", declared under `ui:` in plugin.yaml) calling the
backend `@action` `extract`. Copy that pattern for your own tabs (ADR 0004).
