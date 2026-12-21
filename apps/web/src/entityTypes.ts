// Catalog of entity types the UI knows how to draw and offer in the palette. The backend accepts any
// type string (plugins may invent new ones); unknown types get a neutral look via entityStyle().

export interface EntityType { id: string; label: string; category: string; color: string; icon: string; example: string }

export const ENTITY_CATALOG: EntityType[] = [
  { id: "domain", label: "Domain", category: "Infrastructure", color: "#38bdf8", icon: "globe", example: "example.com" },
  { id: "host", label: "Host / subdomain", category: "Infrastructure", color: "#22d3ee", icon: "server", example: "www.example.com" },
  { id: "ip", label: "IP address", category: "Infrastructure", color: "#a78bfa", icon: "network", example: "203.0.113.10" },
  { id: "netblock", label: "Netblock (CIDR)", category: "Infrastructure", color: "#c084fc", icon: "layers", example: "203.0.113.0/24" },
  { id: "asn", label: "AS number", category: "Infrastructure", color: "#818cf8", icon: "share", example: "AS13335" },
  { id: "port", label: "Port / service", category: "Infrastructure", color: "#f87171", icon: "plug", example: "203.0.113.10:443/tcp" },
  { id: "url", label: "URL", category: "Infrastructure", color: "#94a3b8", icon: "link", example: "https://example.com/login" },
  { id: "certificate", label: "Certificate", category: "Infrastructure", color: "#2dd4bf", icon: "lock", example: "CN=example.com" },
  { id: "person", label: "Person", category: "People", color: "#f472b6", icon: "user", example: "Jane Doe" },
  { id: "email", label: "Email address", category: "People", color: "#fb923c", icon: "mail", example: "jane@example.com" },
  { id: "username", label: "Username / alias", category: "People", color: "#4ade80", icon: "at", example: "jdoe" },
  { id: "phone", label: "Phone number", category: "People", color: "#a3e635", icon: "phone", example: "+1 555 0100" },
  { id: "account", label: "Online account", category: "People", color: "#34d399", icon: "user", example: "https://github.com/jdoe" },
  { id: "company", label: "Organization", category: "Organization", color: "#facc15", icon: "building", example: "Example Corp" },
  { id: "location", label: "Location", category: "Organization", color: "#fbbf24", icon: "pin", example: "Berlin, DE" },
  { id: "address", label: "Street address", category: "People", color: "#fcd34d", icon: "pin", example: "1 Main St, Springfield, IL" },
  { id: "photo", label: "Photo / image", category: "People", color: "#f0abfc", icon: "focus", example: "https://…/profile.jpg" },
  { id: "vehicle", label: "Vehicle", category: "People", color: "#fda4af", icon: "share", example: "Blue Ford, plate ABC123" },
  { id: "event", label: "Event / date", category: "People", color: "#c4b5fd", icon: "activity", example: "Graduated 2015" },
  { id: "software", label: "Software / CPE", category: "Findings", color: "#e879f9", icon: "box", example: "cpe:/a:nginx:nginx:1.18" },
  { id: "vulnerability", label: "Vulnerability", category: "Findings", color: "#ef4444", icon: "shield", example: "CVE-2021-44228" },
  { id: "breach", label: "Data breach", category: "Findings", color: "#dc2626", icon: "lock", example: "Adobe" },
  { id: "threat_actor", label: "Threat actor / ransomware group", category: "Findings", color: "#b91c1c", icon: "target", example: "lockbit3" },
  { id: "bucket", label: "Cloud bucket", category: "Findings", color: "#f59e0b", icon: "box", example: "https://acme-backup.s3.amazonaws.com/" },
];

const BY_ID = new Map(ENTITY_CATALOG.map((t) => [t.id, t]));
export const ENTITY_TYPES = ENTITY_CATALOG.map((t) => t.id);

/** Colour/icon/label for any type string, including types a plugin invented. */
export function entityStyle(type: string): EntityType {
  return BY_ID.get(type) ?? { id: type, label: type, category: "Other", color: "#a1a1aa", icon: "dot", example: "" };
}

const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;
const TWO_PART_TLD = /\.(co|com|org|net|ac|gov|edu)\.[a-z]{2}$/i;

/** Best guess of the entity type for something typed into the quick-add box. */
export function detectType(raw: string): string {
  const v = raw.trim();
  if (!v) return "domain";
  if (/^https?:\/\//i.test(v)) return "url";
  if (/^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i.test(v)) return "email";
  if (/^(cve|ghsa)-\d{4}-\d+/i.test(v)) return "vulnerability";
  if (/^as\d{1,10}$/i.test(v)) return "asn";
  if (/^cpe:/i.test(v)) return "software";
  const [addr, bits] = v.split("/");
  if ((IPV4.test(addr) || (addr.includes(":") && /^[0-9a-f:.]+$/i.test(addr))) && bits !== undefined) return "netblock";
  if (IPV4.test(v) || (v.includes(":") && /^[0-9a-f:.]+$/i.test(v) && v.split(":").length > 2)) return "ip";
  if (/^\+?[\d\s().-]{7,}$/.test(v)) return "phone";
  if (/^(?=.{4,253}$)([a-z0-9_]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i.test(v)) {
    const labels = v.split(".").length - (TWO_PART_TLD.test(v) ? 1 : 0);
    return labels > 2 ? "host" : "domain";
  }
  if (/\s/.test(v)) return "person";
  return "username";
}
