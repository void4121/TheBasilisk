"""Shared constants and small helpers (ported from ReconUI)."""
import ipaddress
import re

# Address space of providers that host MANY customers: never treat it as "the org's network".
SHARED = re.compile(
    r"cloudflare|amazon|aws|google|microsoft|azure|akamai|fastly|digitalocean|ovh|hetzner|linode|oracle|github|"
    r"imperva|incapsula|sucuri|netlify|vercel|heroku|shopify|squarespace|wix|godaddy|namecheap|rackspace|"
    r"salesforce|zscaler|edgecast|stackpath|leaseweb|vultr|alibaba|tencent|softlayer|ibm cloud|automattic|hubspot|"
    r"zendesk|atlassian|mailgun|sendgrid|proofpoint|mimecast|fastmail|dreamhost|bluehost|hostgator|ionos|1&1|"
    r"cloudfront|edgio|bunny|cdn77|scaleway|contabo", re.I)
STOP = {"inc", "llc", "ltd", "corp", "corporation", "company", "co", "the", "group", "holdings", "gmbh", "sa",
        "plc", "limited", "incorporated", "of", "and"}
VENDOR_TXT = {
    "google-site-verification": "Google Workspace / Search Console", "ms=ms": "Microsoft 365",
    "atlassian-domain-verification": "Atlassian", "docusign": "DocuSign", "facebook-domain-verification": "Meta",
    "apple-domain-verification": "Apple", "stripe-verification": "Stripe", "zoom": "Zoom",
    "adobe-idp-site-verification": "Adobe", "onetrust": "OneTrust", "slack-domain-verification": "Slack",
    "hubspot": "HubSpot", "amazonses": "AWS SES", "salesforce": "Salesforce", "mailchimp": "Mailchimp",
    "have-i-been-pwned-verification": "HIBP domain verification", "okta": "Okta",
    "cisco-ci-domain-verification": "Cisco", "miro-verification": "Miro", "smartsheet": "Smartsheet",
    "citrix": "Citrix", "webex": "Webex", "pardot": "Pardot", "box-domain": "Box", "dropbox": "Dropbox"}
DKIM_SELECTORS = ["default", "google", "selector1", "selector2", "k1", "k2", "s1", "s2", "mandrill", "mail",
                  "dkim", "smtp", "mxvault", "protonmail"]
MULTI_TLDS = {"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.nz", "co.jp", "com.br", "co.za", "com.mx",
              "co.in", "com.cn", "com.sg"}
SERVICES = {21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns", 80: "http", 110: "pop3", 111: "rpcbind",
            135: "msrpc", 139: "netbios", 143: "imap", 161: "snmp", 389: "ldap", 443: "https", 445: "smb",
            465: "smtps", 587: "submission", 631: "ipp", 993: "imaps", 995: "pop3s", 1433: "mssql",
            1521: "oracle", 1723: "pptp", 2049: "nfs", 2375: "docker", 3000: "http-alt", 3306: "mysql",
            3389: "rdp", 5000: "http-alt", 5432: "postgres", 5601: "kibana", 5900: "vnc", 5985: "winrm",
            6379: "redis", 7001: "weblogic", 8000: "http-alt", 8008: "http-alt", 8080: "http-alt",
            8081: "http-alt", 8443: "https-alt", 8888: "http-alt", 9000: "http-alt", 9090: "http-alt",
            9200: "elasticsearch", 9443: "https-alt", 10000: "webmin", 11211: "memcached", 27017: "mongodb"}
DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9_]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def name_tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP and len(t) > 1]


def org_match(text: str | None, orgs: list[str]) -> bool:
    """True if every significant word of one of the org names occurs in `text`."""
    have = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
    return any(name_tokens(o) and all(t in have for t in name_tokens(o)) for o in orgs)


def base_domain(name: str) -> str | None:
    parts = name.lower().rstrip(".").split(".")
    if len(parts) < 2:
        return None
    if ".".join(parts[-2:]) in MULTI_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def clean_name(n: str, domain: str) -> str | None:
    """Normalise a name from a source; keep it only if it is the domain or under it."""
    n = n.strip().lower().lstrip("*.").rstrip(".")
    if not re.fullmatch(r"[a-z0-9_]([a-z0-9_.-]*[a-z0-9_])?", n or ""):
        return None
    return n if n == domain or n.endswith("." + domain) else None


def range_to_cidrs(rng: str) -> list[str]:
    try:
        a, b = [x.strip() for x in rng.split("-")]
        return [str(n) for n in ipaddress.summarize_address_range(ipaddress.ip_address(a), ipaddress.ip_address(b))]
    except (ValueError, TypeError):
        return []


def is_global(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def check_domain(value: str) -> str:
    v = value.strip().lower().rstrip(".")
    if not DOMAIN.match(v):
        raise ValueError(f"not a valid domain: {value!r}")
    return v
