"""The scan builder's option catalog: every nmap flag the UI can produce, with a plain-English explanation.

Only options listed here can reach nmap; values are validated before they become argv items.
"""
import os
import re
from typing import Any

PORTS = re.compile(r"^\d{1,5}(-\d{1,5})?(,\d{1,5}(-\d{1,5})?)*$")

# kind: flag (on/off) | choice | int | ports.  needs_root: nmap needs raw sockets.  intrusive: noisy / may disrupt.
CATALOG: list[dict[str, Any]] = [
    {"id": "scan_type", "group": "What to scan", "kind": "choice", "label": "Scan technique", "default": "connect",
     "choices": {
         "connect": {"args": ["-sT"], "help": "Full TCP connection to each port. Works without root; easy for the target to log."},
         "syn": {"args": ["-sS"], "help": "'Half-open' SYN scan: faster and quieter, but needs root.", "needs_root": True},
         "udp": {"args": ["-sU"], "help": "UDP ports (DNS, SNMP, ...). Slow, and needs root.", "needs_root": True},
         "ping_only": {"args": ["-sn"], "help": "Only find which hosts are up; no port scan."}}},
    {"id": "ports", "group": "What to scan", "kind": "choice", "label": "Which ports", "default": "top1000",
     "choices": {
         "top20": {"args": ["--top-ports", "20"], "help": "The 20 most common ports. Very fast first look."},
         "top100": {"args": ["-F"], "help": "The 100 most common ports. Fast."},
         "top1000": {"args": [], "help": "nmap's default: the 1000 most common ports."},
         "top5000": {"args": ["--top-ports", "5000"], "help": "The 5000 most common ports: catches most odd services, much faster than all."},
         "all": {"args": ["-p-"], "help": "All 65535 ports. Thorough but slow."},
         "custom": {"args": [], "help": "Only the ports you list below."}}},
    {"id": "custom_ports", "group": "What to scan", "kind": "ports", "label": "Port list",
     "help": "Used when 'Which ports' is custom. Example: 22,80,443,8000-8100"},
    {"id": "skip_ping", "group": "Host discovery", "kind": "flag", "args": ["-Pn"], "label": "Assume hosts are up",
     "help": "Skip the 'is it alive?' check. Use when a firewall blocks ping and nmap wrongly says the host is down."},
    {"id": "no_dns", "group": "Host discovery", "kind": "flag", "args": ["-n"], "label": "No reverse DNS",
     "help": "Don't look up names for IPs. Faster and sends no DNS queries."},
    {"id": "service_version", "group": "Detection", "kind": "flag", "args": ["-sV"], "label": "Detect software versions",
     "help": "Talks to open ports to learn which program and version answers (e.g. OpenSSH 9.6)."},
    {"id": "version_depth", "group": "Detection", "kind": "choice", "label": "Version detection depth", "default": "normal",
     "choices": {
         "light": {"args": ["--version-light"], "help": "Fewer probes: faster, sometimes less exact."},
         "normal": {"args": [], "help": "nmap's default balance."},
         "all": {"args": ["--version-all"], "help": "Every probe: slowest, most exact."}}},
    {"id": "os_detect", "group": "Detection", "kind": "flag", "args": ["-O"], "label": "Guess operating system",
     "help": "Fingerprints the TCP/IP stack to guess the OS. Needs root.", "needs_root": True},
    {"id": "scripts", "group": "Scripts (NSE)", "kind": "choice", "label": "Script category", "default": "none",
     "choices": {
         "none": {"args": [], "help": "No scripts."},
         "safe": {"args": ["--script=safe"], "help": "Scripts that only gather information and are unlikely to cause harm."},
         "default": {"args": ["-sC"], "help": "nmap's default set: useful info, mostly safe, a bit noisier."},
         "discovery": {"args": ["--script=discovery"], "help": "Extra discovery (SNMP, SMB shares, DNS...). Can be noisy."},
         "web": {"args": ["--script=http-title,http-server-header,http-headers,http-methods,http-robots.txt,ssl-cert"],
                 "help": "Web pages: title, server software, headers, allowed methods, robots.txt, TLS certificate."},
         "tls": {"args": ["--script=ssl-cert,ssl-enum-ciphers"],
                 "help": "TLS certificates (names, issuer, expiry) and which protocol versions/ciphers are accepted."},
         "smb": {"args": ["--script=smb-os-discovery,smb-protocols,smb2-security-mode,smb-security-mode"],
                 "help": "Windows file sharing: OS/computer name, SMB versions, whether message signing is required."},
         "banner": {"args": ["--script=banner"], "help": "Grab the greeting each open port sends (mail, FTP, SSH...)."},
         "vuln": {"args": ["--script=vuln"], "help": "Checks for known vulnerabilities. INTRUSIVE: can crash fragile services.",
                  "intrusive": True}}},
    {"id": "timing", "group": "Speed", "kind": "choice", "label": "Timing", "default": "T4",
     "choices": {
         "T2": {"args": ["-T2"], "help": "Polite: slow, low load on the network."},
         "T3": {"args": ["-T3"], "help": "Normal (nmap default)."},
         "T4": {"args": ["-T4"], "help": "Aggressive: faster, fine on good networks."},
         "T5": {"args": ["-T5"], "help": "Insane: very fast, may miss ports or overload targets.", "intrusive": True}}},
    {"id": "max_rate", "group": "Speed", "kind": "int", "label": "Max packets per second", "min": 1, "max": 100000,
     "args_template": ["--max-rate", "{}"], "help": "Upper limit on sending speed. Empty = no limit."},
    {"id": "open_only", "group": "Output", "kind": "flag", "args": ["--open"], "label": "Only show open ports",
     "help": "Hide closed/filtered ports in the live output (results only ever contain open ports anyway)."},
    {"id": "reason", "group": "Output", "kind": "flag", "args": ["--reason"], "label": "Show why",
     "help": "Print why nmap decided a port is open/closed (e.g. syn-ack)."},
]
BY_ID = {o["id"]: o for o in CATALOG}

BUILTIN_PRESETS: dict[str, dict[str, Any]] = {
    "Quick (top 100)": {"ports": "top100", "timing": "T4"},
    "Services (top 1000 + versions)": {"ports": "top1000", "service_version": True, "version_depth": "light", "timing": "T4"},
    "Full TCP (all ports + versions)": {"ports": "all", "service_version": True, "timing": "T4", "skip_ping": True},
    "Who is up (ping sweep)": {"scan_type": "ping_only"},
    "Safe scripts": {"ports": "top1000", "service_version": True, "scripts": "safe", "timing": "T3"},
    "Very quick (top 20)": {"ports": "top20", "timing": "T4", "open_only": True},
    "Deep (top 5000 + versions + default scripts)": {"ports": "top5000", "service_version": True, "version_depth": "all",
                                                    "scripts": "default", "timing": "T4", "skip_ping": True},
    "Web servers (common web ports + page info)": {"ports": "custom", "custom_ports": "80,443,3000,5000,8000,8008,8080,8081,8443,8888,9000,9443",
                                                   "service_version": True, "scripts": "web", "timing": "T4", "open_only": True},
    "TLS / certificates": {"ports": "custom", "custom_ports": "443,465,636,993,995,5061,8443", "scripts": "tls", "timing": "T4", "open_only": True},
    "Remote access (SSH, RDP, VNC, Telnet, WinRM)": {"ports": "custom", "custom_ports": "22,23,3389,5900-5903,5985,5986",
                                                     "service_version": True, "timing": "T4", "open_only": True},
    "Databases & caches": {"ports": "custom", "custom_ports": "1433,1521,3306,5432,5984,6379,9042,9200,11211,27017",
                           "service_version": True, "timing": "T4", "open_only": True},
    "Mail servers": {"ports": "custom", "custom_ports": "25,110,143,465,587,993,995", "service_version": True,
                     "scripts": "banner", "timing": "T4", "open_only": True},
    "Windows / SMB": {"ports": "custom", "custom_ports": "135,139,445", "service_version": True, "scripts": "smb", "timing": "T4"},
    "Behind a firewall (no ping, show why)": {"ports": "top1000", "skip_ping": True, "reason": True, "timing": "T3"},
    "Quiet & slow (low load)": {"ports": "top100", "timing": "T2", "max_rate": 20, "skip_ping": True, "no_dns": True},
    "Vulnerability check (intrusive)": {"ports": "top1000", "service_version": True, "scripts": "vuln", "timing": "T3"},
    "SYN scan top 1000 (needs root)": {"scan_type": "syn", "ports": "top1000", "timing": "T4"},
    "Common UDP services (needs root)": {"scan_type": "udp", "ports": "custom", "custom_ports": "53,67,69,123,137,161,500,1900,5353",
                                         "service_version": True, "version_depth": "light", "timing": "T4"},
    "OS + services (needs root)": {"scan_type": "syn", "ports": "top1000", "service_version": True, "os_detect": True, "timing": "T4"},
}


def is_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def build_args(selection: dict[str, Any]) -> tuple[list[str], list[str], bool]:
    """Turn a builder selection into nmap args. Returns (args, warnings, intrusive). Raises ValueError."""
    if not isinstance(selection, dict):
        raise ValueError("options must be an object")
    unknown = set(selection) - set(BY_ID)
    if unknown:
        raise ValueError(f"unknown options: {', '.join(sorted(unknown))}")
    args: list[str] = []
    warnings: list[str] = []
    intrusive = False
    needs_root: list[str] = []
    for opt in CATALOG:
        value = selection.get(opt["id"], opt.get("default"))
        kind = opt["kind"]
        if kind == "flag":
            if value is True:
                args += opt["args"]
                needs_root += [opt["label"]] if opt.get("needs_root") else []
            elif value not in (None, False):
                raise ValueError(f"{opt['id']}: expected true/false")
        elif kind == "choice":
            if value not in opt["choices"]:
                raise ValueError(f"{opt['id']}: must be one of {list(opt['choices'])}")
            choice = opt["choices"][value]
            args += choice["args"]
            needs_root += [f"{opt['label']}: {value}"] if choice.get("needs_root") else []
            if choice.get("intrusive"):
                intrusive = True
                warnings.append(f"{opt['label']} '{value}': {choice['help']}")
        elif kind == "int" and value not in (None, ""):
            if isinstance(value, bool) or not str(value).isdigit() or not opt["min"] <= int(value) <= opt["max"]:
                raise ValueError(f"{opt['id']}: whole number {opt['min']}-{opt['max']}")
            args += [a.format(int(value)) for a in opt["args_template"]]
    if selection.get("ports", BY_ID["ports"]["default"]) == "custom":
        ports = str(selection.get("custom_ports") or "").replace(" ", "")
        if not PORTS.match(ports) or any(int(p) > 65535 for p in re.split(r"[,-]", ports)):
            raise ValueError("custom_ports: list like 22,80,443,8000-8100 (ports 0-65535)")
        args += ["-p", ports]
    if selection.get("scan_type") == "ping_only":
        args = [a for a in args if a not in ("-F", "-p-", "-sV", "--version-light", "--version-all", "-sC", "--open")
                and not a.startswith("--script")]
        if "-p" in args:
            i = args.index("-p")
            del args[i:i + 2]
    if needs_root and not is_root():
        raise ValueError("needs root (the platform never uses sudo): " + "; ".join(needs_root))
    return args, warnings, intrusive


def describe() -> dict[str, Any]:
    """Catalog for the UI (no args templates needed there, but harmless)."""
    return {"options": CATALOG, "presets": BUILTIN_PRESETS, "is_root": is_root()}
