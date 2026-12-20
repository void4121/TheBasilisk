# dns_basic
Reference plugin. Transforms: `email_to_domain` (offline), `domain_to_ip` (DNS lookup, active).
Copy this folder and edit `plugin.yaml` + `backend/transforms.py` to create a new plugin.
Transforms run as background jobs; yield `LogLine("text", "stdout"|"stderr")` to show progress in the Jobs panel.
