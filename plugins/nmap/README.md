# nmap
Runs nmap through `app.sdk.run_process` (argument list, allowlist `{"nmap"}`, no shell) and turns the XML
output into graph data. Every transform is **active** (`passive=False`): the core refuses targets outside the case scope.

| Transform | nmap arguments | Input | Output |
|---|---|---|---|
| `quick_scan` | `-T4 -F` (top 100 ports) | ip, domain, host | ip, port |
| `service_scan` | `-T4 -sV --version-light` (top 1000 ports + versions) | ip, domain, host | ip, port |
| `ping_sweep` | `-sn` (which hosts are up, no port scan) | netblock, ip | ip, host |

All runs add `-v --stats-every 15s -oX <file>` so progress streams to the Jobs panel and the raw XML is kept in
`data/plugins/nmap/scans/`. Runs as a normal user (TCP connect scans); no sudo needed.
Port entities look like `192.0.2.10:22/tcp` with attrs `state, service, product, version`.
Targets are validated before nmap sees them (hostnames/IPs/CIDRs only, nothing starting with `-`);
IPv4 netblocks larger than /16 and IPv6 blocks larger than /112 are refused.
Next: scan builder UI (needs the plugin UI host), presets in config, history + diff of scans.
