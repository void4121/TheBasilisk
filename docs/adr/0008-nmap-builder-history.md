# 0008 - nmap scan builder, presets, history and diff

Date: 2026-12-20 · Status: accepted

## Decision
- **Option catalog** (`plugins/nmap/backend/options.py`): the only nmap flags the builder can produce, each with
  a plain-English explanation, `needs_root` and `intrusive` markers. `build_args(selection)` validates every value
  (choices, ints with ranges, a strict port-list regex); unknown keys are refused. NSE scripts are limited to
  categories (`safe`, `default`, `discovery`, `vuln`): no script names or paths.
- Root-only options are refused unless the app itself runs as root (the platform never calls sudo).
- `custom_scan` transform (active, scope-checked, 4 h timeout) takes `options.selection`; the UI shows the exact
  command via the `preview` action (same `build_args`) and asks for confirmation, with an extra warning when intrusive.
- Presets: built-ins in code, user presets in `data/plugins/nmap/presets.json` (only valid selections can be saved).
- History: every scan (preset or custom) writes `scans/case_<id>/<UTC time>-<id>.xml` + `.json` metadata.
  `history` lists finished scans; `diff` compares two by host/port/service. Scan ids are regex-checked (no traversal).
- Backend split into `options.py`, `parse.py`, `history.py`, `transforms.py`; the tab into `index.tsx`, `History.tsx`.

## Consequences
- Scans from before this change (in `scans/` directly) are not shown in history.
- Adding an nmap option = one catalog entry (+ a test).
