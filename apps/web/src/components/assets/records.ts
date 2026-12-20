// Build per-IP asset records (Censys-style host view) and per-domain records from the case graph.
import type { Edge, Node } from "../../api";
import type { AssetFields } from "./query";

export interface Service { port: number; proto: string; node: Node; vulns: Node[]; certs: Node[]; urls: Node[] }
export interface AssetHost {
  ip: Node; hostnames: string[]; services: Service[]; vulns: Node[]; software: Node[]; asn: Node | null;
  tags: string[]; shared: boolean; sources: string[]; fields: AssetFields;
}
export interface SubdomainRow { node: Node; ips: string[]; cnames: string; sources: string; dangling: boolean; private: boolean }
export interface DomainRecord { node: Node; subs: SubdomainRow[] }

const str = (v: unknown) => (v === undefined || v === null || v === "" ? "" : String(v));
const split = (v: unknown) => str(v).split(/,\s*/).filter(Boolean);
const uniq = <T,>(a: T[]) => [...new Set(a)];

export function buildIndex(nodes: Node[], edges: Edge[]) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const out = new Map<number, { n: Node; type: string }[]>();
  const inn = new Map<number, { n: Node; type: string }[]>();
  for (const e of edges) {
    const s = byId.get(e.source), t = byId.get(e.target);
    if (!s || !t) continue;
    (out.get(s.id) ?? out.set(s.id, []).get(s.id)!).push({ n: t, type: e.type });
    (inn.get(t.id) ?? inn.set(t.id, []).get(t.id)!).push({ n: s, type: e.type });
  }
  return { byId, out: (id: number) => out.get(id) ?? [], inn: (id: number) => inn.get(id) ?? [] };
}

export function buildHosts(nodes: Node[], edges: Edge[]): AssetHost[] {
  const ix = buildIndex(nodes, edges);
  return nodes.filter((n) => n.type === "ip").map((ip) => {
    const outs = ix.out(ip.id), ins = ix.inn(ip.id);
    const hostnames = uniq([...ins.filter((x) => ["host", "domain"].includes(x.n.type)).map((x) => x.n.value),
      ...outs.filter((x) => x.n.type === "host").map((x) => x.n.value)]).sort();
    const services: Service[] = outs.filter((x) => x.n.type === "port").map(({ n }) => {
      const m = n.value.match(/:(\d+)\/(\w+)$/);
      const po = ix.out(n.id);
      return { port: m ? Number(m[1]) : 0, proto: m?.[2] ?? "tcp", node: n, vulns: po.filter((x) => x.n.type === "vulnerability").map((x) => x.n),
        certs: po.filter((x) => x.n.type === "certificate").map((x) => x.n), urls: po.filter((x) => x.n.type === "url").map((x) => x.n) };
    }).sort((a, b) => a.port - b.port);
    const vulns = uniq([...outs.filter((x) => x.n.type === "vulnerability").map((x) => x.n), ...services.flatMap((s) => s.vulns)]);
    const software = outs.filter((x) => x.n.type === "software").map((x) => x.n);
    const asn = outs.find((x) => x.n.type === "asn")?.n ?? null;
    const a = ip.attrs as Record<string, unknown>;
    const shared = a.shared === true;
    const tags = uniq([...split(a.tags), ...(shared ? ["third-party"] : [])]);
    const sources = uniq([ip, ...services.map((s) => s.node)].map((n) => n.source));
    const sa = (key: string) => services.map((s) => str((s.node.attrs as Record<string, unknown>)[key])).filter(Boolean);
    const fields: AssetFields = {
      ip: [ip.value], port: services.map((s) => String(s.port)), service: sa("service"),
      asn: uniq([str(a.asn), asn?.value ?? ""].filter(Boolean)), holder: uniq([str(a.holder), str((asn?.attrs as Record<string, unknown> | undefined)?.holder)].filter(Boolean)),
      org: [str(a.org), str(a.netname)].filter(Boolean), country: [str(a.country)].filter(Boolean),
      cpe: software.map((s) => s.value), vuln: vulns.flatMap((v) => [v.value, ...split((v.attrs as Record<string, unknown>).cves)]),
      hostname: hostnames, title: [...sa("title"), ...services.flatMap((s) => s.urls.map((u) => str((u.attrs as Record<string, unknown>).title)))].filter(Boolean),
      server: sa("server"), banner: sa("banner"), cert: services.flatMap((s) => s.certs.flatMap((c) => [c.label, ...split((c.attrs as Record<string, unknown>).sans)])),
      tag: tags, source: sources, shared: [shared ? "true" : "false"],
    };
    return { ip, hostnames, services, vulns, software, asn, tags, shared, sources, fields };
  });
}

export function buildDomains(nodes: Node[], edges: Edge[]): DomainRecord[] {
  const ix = buildIndex(nodes, edges);
  const row = (n: Node): SubdomainRow => {
    const a = n.attrs as Record<string, unknown>;
    return { node: n, ips: ix.out(n.id).filter((x) => x.type === "resolves_to").map((x) => x.n.value), cnames: str(a.cnames),
      sources: str(a.sources), dangling: a.dangling_cname === true, private: a.private_ip === true };
  };
  return nodes.filter((n) => n.type === "domain").map((d) => ({
    node: d, subs: [row(d), ...ix.out(d.id).filter((x) => x.type === "subdomain").map((x) => row(x.n))].sort((a, b) => a.node.value.localeCompare(b.node.value)),
  })).sort((a, b) => b.subs.length - a.subs.length);
}

export function toCsv(hosts: AssetHost[]): string {
  const cols = ["ip", "hostname", "port", "service", "asn", "holder", "org", "country", "cpe", "vuln", "title", "server", "tag", "source"];
  const esc = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  // neutralise spreadsheet formulas: scan data comes from hostile targets
  const safe = (s: string) => (/^[=+\-@\t\r]/.test(s) ? `'${s}` : s);
  return [cols.join(","), ...hosts.map((h) => cols.map((c) => esc(safe((h.fields[c] ?? []).join(" | ")))).join(","))].join("\n");
}
