// Censys-style query language over asset records (ported from ReconUI), evaluated in the browser.
//   space = AND, "or" = OR, -term = NOT, "quoted phrase", field:value, field:"quoted value", has:field
//   ip: prefix or CIDR · port: exact · everything else: case-insensitive substring
// Examples: port:3389 · service:ssh -asn:AS16509 · cpe:wordpress or cpe:drupal · title:"index of" · has:vuln

export type AssetFields = Record<string, string[]>;
export interface Term { neg: boolean; field: string | null; value: string }

export const FIELDS = ["ip", "port", "service", "asn", "holder", "org", "country", "cpe", "vuln", "hostname", "title",
  "server", "banner", "cert", "tag", "source", "shared"];

/** Split into OR-groups of AND-terms. */
export function parse(q: string): Term[][] {
  const tokens = q.match(/-?[a-z_]+:"[^"]*"|-?"[^"]*"|\S+/gi) ?? [];
  const groups: Term[][] = [[]];
  for (const raw of tokens) {
    if (raw.toLowerCase() === "or") { if (groups[groups.length - 1].length) groups.push([]); continue; }
    if (raw.toLowerCase() === "and") continue;
    let t = raw, neg = false;
    if (t.startsWith("-") && t.length > 1) { neg = true; t = t.slice(1); }
    const m = t.match(/^([a-z_]+):(.*)$/i);
    let field: string | null = null, value = t;
    if (m && (FIELDS.includes(m[1].toLowerCase()) || m[1].toLowerCase() === "has")) { field = m[1].toLowerCase(); value = m[2]; }
    value = value.replace(/^"(.*)"$/, "$1").toLowerCase();
    if (value || field === "has") groups[groups.length - 1].push({ neg, field, value });
  }
  return groups.filter((g) => g.length > 0);
}

const ip4 = (s: string): number | null => {
  const p = s.split(".");
  if (p.length !== 4 || p.some((x) => !/^\d{1,3}$/.test(x) || Number(x) > 255)) return null;
  return p.reduce((a, x) => a * 256 + Number(x), 0);
};

/** Is `ip` inside `cidr` (IPv4) or, for anything else, does it start with the text? */
export function ipMatch(ip: string, value: string): boolean {
  if (value.includes("/")) {
    const [base, bitsS] = value.split("/");
    const a = ip4(ip), b = ip4(base), bits = Number(bitsS);
    if (a === null || b === null || !(bits >= 0 && bits <= 32)) return ip.toLowerCase().startsWith(base);
    const size = 2 ** (32 - bits);
    return Math.floor(a / size) === Math.floor(b / size);
  }
  return ip.toLowerCase().startsWith(value);
}

function termMatches(f: AssetFields, t: Term): boolean {
  if (t.field === "has") return (f[t.value]?.length ?? 0) > 0;
  if (t.field === "ip") return (f.ip ?? []).some((ip) => ipMatch(ip, t.value));
  if (t.field === "port") return (f.port ?? []).includes(t.value);
  if (t.field) return (f[t.field] ?? []).some((v) => v.toLowerCase().includes(t.value));
  return Object.values(f).some((vs) => vs.some((v) => v.toLowerCase().includes(t.value)));
}

export function matches(f: AssetFields, groups: Term[][]): boolean {
  if (groups.length === 0) return true;
  return groups.some((g) => g.every((t) => termMatches(f, t) !== t.neg));
}

const IPV4 = /^(\d{1,3}\.){3}\d{1,3}$/;
const DOMAIN = /^(?=.{4,253}$)([a-z0-9_]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i;
/** If the search box holds a single IP / CIDR / domain, say which (for the optional live lookup). */
export function detectTarget(q: string): { type: "ip" | "netblock" | "domain"; value: string } | null {
  const v = q.trim();
  if (/\s/.test(v) || v.includes(":") && !/^[0-9a-f:]+(\/\d+)?$/i.test(v)) return null;
  if (IPV4.test(v) && ip4(v) !== null) return { type: "ip", value: v };
  if (/^[0-9a-f:]+$/i.test(v) && v.split(":").length > 2) return { type: "ip", value: v };
  if (/\/\d{1,3}$/.test(v) && (ip4(v.split("/")[0]) !== null || v.includes(":"))) return { type: "netblock", value: v };
  if (DOMAIN.test(v)) return { type: "domain", value: v.toLowerCase() };
  return null;
}
