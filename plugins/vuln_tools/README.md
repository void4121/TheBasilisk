# vuln_tools — vulnerability scanners (Kali)

Wraps three Kali scanners as **active** transforms (scope-checked by the core; only run them on targets you are
authorised to test) plus one read-only lookup:

| Transform | Input | Tool | Output |
|-----------|-------|------|--------|
| Vulnerability scan (nuclei) | domain / host / ip / url | `nuclei` | `vulnerability` per finding |
| Web server scan (nikto) | domain / host / ip / url | `nikto` | `vulnerability` per finding |
| TLS/SSL scan (testssl.sh) | domain / host / ip / url | `testssl.sh` | `vulnerability` per finding |
| `searchsploit` (action) | a CVE or keywords | `searchsploit` (ExploitDB) | candidate exploits (no target traffic) |

Each finding becomes a `vulnerability` entity linked to the asset with `has_finding`. When a finding names a CVE,
the entity's value **is** that CVE, so it merges with Shodan InternetDB CVEs and can be ranked by
**passive_intel → "Prioritise CVEs (EPSS + CISA KEV)"**. Review findings on **Case → Attack surface**; plan what
to do with them on **Case → Exploitation** (which uses the `searchsploit` action to suggest exploits).

Install the tools from **Profile → Tools & installs** (`apt`): `nuclei`, `nikto`, `testssl.sh`, `exploitdb`
(provides `searchsploit`). nuclei downloads its template set on first run. The app never launches an exploit — the
Exploitation page is record-and-plan only.
