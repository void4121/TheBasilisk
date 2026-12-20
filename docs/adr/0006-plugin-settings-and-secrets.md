# 0006 - Plugin settings and secrets store

Date: 2026-12-20 · Status: accepted

## Context
recon-ng modules and future plugins need API keys and options. Golden rule 5: secrets are never logged
or returned. Plugins must not read each other's configuration.

## Decision
- Manifest `settings:` (validated by `app/settings.py:parse_settings`):
  `- {key: shodan_api, label: Shodan API key, type: secret, help: ...}`; types `string | secret | bool | int | choice`
  (`choice` needs `choices`, `default` allowed except for secrets).
- Non-secret values: `plugin_settings` table (migration 0003). Secrets: `data/secrets.json`, created with mode
  0600 and replaced atomically, kept out of the DB so a DB copy never carries keys. Not encrypted: a key stored
  next to it on the same disk would add nothing; protect the machine/disk instead.
- API: `GET /api/v1/plugins/<id>/settings` (secrets show only `is_set`), `PUT` with `{"values": {...}}`
  (a secret is set by a string and deleted by null). All values are type-checked; nothing is saved on error.
- SDK: `get_setting(key)` / `get_secret(key)` resolve the plugin from `current_run()`, so a plugin only sees its
  own values; asking for an undeclared key raises KeyError.
- Job output and job errors are masked: exact occurrences of the plugin's secret values (4+ chars) become `••••`.
- UI: a Settings button per plugin on the Plugins page (secrets are write-only fields).

## Consequences
- Back up `data/secrets.json` with the DB if you want to keep keys; leave it out when sharing a case DB.
- Masking only catches exact matches (not e.g. base64 of a key); plugins must still not print secrets.
