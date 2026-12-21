# recon_ng
Drives recon-ng 5.x through `recon-cli` (via `app.sdk.run_process`, argv lists, no shell). ADR 0007.

- **One workspace per case**: `osint_case_<case id>`. Results already in the workspace are not re-imported;
  only rows a run adds (rowid diff of the workspace `data.db`) become graph entities:
  domains, hosts (+ ip, resolves_to), contacts (email, person), netblocks, ports, profiles (username, url), companies.
  Credentials/leaks/vulnerabilities/locations are left in recon-ng on purpose.
- **Home**: recon-ng runs with `HOME=<data>/plugins/recon_ng/home` so your own `~/.recon-ng` is untouched.
  Set the `home_dir` setting (e.g. `/home/kali`) to share modules/workspaces with your normal recon-ng.
- **API keys**: set them on Plugins → recon-ng → Settings. Before each run they are written into recon-ng's
  `keys.db` (never on the command line). To support another key, add it to `plugin.yaml` and `backend/cli.py:KEY_NAMES`.
- **Transforms**: `run_module` (any installed module, chosen in the recon-ng tab; always scope-checked) and
  passive presets `hackertarget`, `certificate_transparency`, `whois_pocs`, `profiler` (install those modules first).
- **Tab**: status, marketplace (refresh / filter / install / remove), run a module on the selected entities with live output.
- Tests use a fake `recon-cli` (`apps/api/tests/fixtures/fakebin`). Check the real one on Kali.
