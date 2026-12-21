# Passive intel (ReconUI merged in)
Censys/Shodan-style asset discovery from **free, keyless public sources**, plus one light active probe. Ported from
the standalone ReconUI tool (`reconui.py`); its Search / Domains / Run tabs became the core **Assets** and **Domains**
pages and this plugin's **Recon runner** tab. All HTTP goes through `app.sdk.fetch` (ADR 0013).

| Transform | Kind | Input → output | Sources |
|---|---|---|---|
| `domain_profile` | passive | domain → host (MX/NS), netblock (SPF), company (SaaS) + domain attrs | RDAP, Google DoH (MX, NS, TXT, CAA, DMARC, 14 DKIM selectors, SPF walk) |
| `subdomains` | passive | domain → host (`sources` attr) | crt.sh, CertSpotter, HackerTarget, AlienVault OTX, Wayback CDX |
| `resolve` | passive | domain/host → ip, host (CNAME); flags `dangling_cname`, `private_ip` | Google DoH |
| `ip_enrich` | passive | ip / netblock ≤ /24 → asn, netblock, host, port, software, vulnerability | RIPEstat, RDAP, DoH PTR, Shodan InternetDB |
| `asn_prefixes` | passive | asn → netblock (refuses cloud/CDN and > 200 prefixes) | RIPEstat |
| `org_netblocks` | passive | company → netblock (confidence high/medium/review), asn | ARIN RDAP, RIPE DB |
| `org_domains` | passive | company → domain (confidence review) | crt.sh |
| `footprint` | passive | domain → everything above (profile → subdomains → resolve → enrich) | all |
| `probe` | **active** (scope-checked) | ip → port (banner, HTTP status/server/title, TLS), url, certificate, host (SANs) | the target itself |
| `code_leaks` | passive | domain → url (code files) | GitHub code search (token), GitLab blob search (token) |
| `hibp_domain` | passive | domain → breach (breaches OF that site) | Have I Been Pwned (keyless) |
| `archived_documents` | passive | domain → url (PDF/Office docs, `archived` attr) | Wayback CDX |
| `document_metadata` | passive | url (with `archived`) → person, software, company | Wayback copy + exiftool |
| `cloud_buckets` | **active** | domain → bucket (`access`: public/private) | S3, Google Cloud Storage, Azure Blob (name guesses) |
| `asn_neighbours` | passive | asn → asn (upstream/peer) | RIPEstat asn-neighbours |
| `rir_org_search` | passive | company → netblock | APNIC / LACNIC / AFRINIC RDAP (best effort) |
| `dns_history` | passive | domain/host → ip (`dns_history` attr with first/last seen) | AlienVault OTX passive DNS |

Guard rails kept from ReconUI: shared-infrastructure denylist (cloud/CDN/SaaS holders are tagged `third-party`, never
expanded, not InternetDB-queried in the pipeline); discovered assets are *candidates, not scope*; passive CPEs/CVEs are
stored as **unverified leads** (attribute `note`); the pipeline never escalates to active scanning; the probe sends no
exploits, logins or fuzzing. Settings: max subdomains (1000), pipeline IP cap (512), probe ports and timeout.

Google's resolver (DoH), not your machine, queries the target's name servers; certificate logs and passive DNS never
touch the target. Free APIs rate-limit: every source is best-effort and a failure is logged, never fatal.
Tests: `apps/api/tests/test_passive_intel.py` (all sources mocked; probe against a local listener).
