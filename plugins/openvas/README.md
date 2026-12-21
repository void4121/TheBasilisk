# OpenVAS / Greenbone
Runs vulnerability scans with the OpenVAS (gvmd) installed on this machine and turns the findings into graph
data. It speaks GMP (Greenbone Management Protocol) directly over gvmd's Unix socket or TLS port using only the
Python standard library (`backend/gmp.py`): no program is started, the password never appears in argv or logs.

## Setup on Kali
1. `sudo gvm-setup` once (prints the `admin` password), later `sudo gvm-start`; `sudo gvm-check-setup` diagnoses.
2. Let the app's user open gvmd's socket: `sudo usermod -aG _gvm $USER`, then log out and in again
   (or set *Connection* = `tls` if gvmd listens on a TCP port).
3. In the app: profile menu → **Plugins & API keys** → OpenVAS → *Settings & keys*: username (`admin`) and password.
4. Open the **OpenVAS** page (sidebar → Tools): it shows "connected · gvmd <version>".

## Transforms
| Transform | Kind | What it does |
|---|---|---|
| `scan` | **active** (scope-checked) | create target + task in gvmd (default *Full and fast*, *All IANA assigned TCP*, *OpenVAS Default*), start it, stream progress, import the report |
| `import_report` | passive (reads gvmd only) | import a finished report (e.g. from Greenbone's web UI) for the selected entities; started from the tab |

Targets: ip, host, domain, netblock (max /16 IPv4, /112 IPv6), validated before they reach gvmd. Cancelling the job
stops the gvmd task; a task that ends *Stopped*/*Interrupted* still imports its partial results.

## Graph output
`ip` → `port` (`192.0.2.10:443/tcp`) → `vulnerability`, or `ip` → `vulnerability` for host-level findings
(`general/tcp`). One vulnerability entity per NVT name, shared by every affected port/host; attributes: severity,
threat (Critical ≥ 9, High ≥ 7, Medium ≥ 4, Low > 0), CVEs, OID, summary, impact, solution, QoD. Host names from the
report become `host` entities (`resolves_to`). Filters: *Import findings of* (default Low and above) and *Minimum QoD*
(default 70). The full report XML is kept in `<data>/plugins/openvas/reports/case_<id>/<report id>.xml`.

## Tests
`apps/api/tests/test_openvas.py` runs everything against a fake gvmd (`tests/fixtures/fake_gvmd.py`). Real gvmd: verify on Kali.
