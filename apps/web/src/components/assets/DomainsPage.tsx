// Domains: per-domain intel cards (registration, mail security, SaaS vendors, SPF) and a subdomain table with
// takeover / internal-address flags.
import { useMemo, useState } from "react";
import type { Edge, Node } from "../../api";
import { Icon } from "../../icons";
import { btn, card, input } from "../../ui";
import type { AssetActions } from "./AssetsPage";
import { buildDomains, DomainRecord } from "./records";

export default function DomainsPage({ nodes, edges, actions, onIp }: { nodes: Node[]; edges: Edge[]; actions: AssetActions; onIp: (ip: string) => void }) {
  const domains = useMemo(() => buildDomains(nodes, edges), [nodes, edges]);
  if (domains.length === 0) return (
    <div className="mx-auto mt-16 max-w-md text-center text-sm text-zinc-500">
      <Icon name="globe" size={32} className="mx-auto mb-3 text-zinc-700" />
      <p>No domains in this case yet. Add one on the graph (Quick add) or in the Recon runner, then run <b>Full passive footprint</b>.</p>
    </div>
  );
  return <div className="min-h-0 flex-1 overflow-y-auto"><div className="mx-auto w-full max-w-6xl space-y-6 p-6">
    {domains.map((d) => <DomainCard key={d.node.id} d={d} actions={actions} onIp={onIp} />)}
  </div></div>;
}

function DomainCard({ d, actions, onIp }: { d: DomainRecord; actions: AssetActions; onIp: (ip: string) => void }) {
  const [q, setQ] = useState("");
  const a = d.node.attrs as Record<string, unknown>;
  const s = (k: string) => (a[k] === undefined || a[k] === null ? "" : String(a[k]));
  const rows = d.subs.filter((r) => {
    const t = q.trim().toLowerCase();
    if (t === "dangling") return r.dangling;
    if (t === "private") return r.private;
    return !t || `${r.node.value} ${r.ips.join(" ")} ${r.cnames} ${r.sources}`.toLowerCase().includes(t);
  });
  const dangling = d.subs.filter((r) => r.dangling).length, priv = d.subs.filter((r) => r.private).length;
  const Item = ({ k, v, warn = false }: { k: string; v: string; warn?: boolean }) => v ? <div><div className="text-[11px] uppercase tracking-wider text-zinc-500">{k}</div>
    <div className={`break-words text-sm ${warn ? "text-amber-300" : "text-zinc-200"}`}>{v}</div></div> : null;
  return (
    <section className={card}>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h2 className="font-mono text-lg text-sky-300">{d.node.value}</h2>
        <span className="text-xs text-zinc-500">{d.subs.length - 1} subdomains</span>
        {dangling > 0 && <span className="rounded bg-red-950 px-2 py-0.5 text-xs text-red-300">{dangling} dangling CNAME</span>}
        {priv > 0 && <span className="rounded bg-amber-950 px-2 py-0.5 text-xs text-amber-300">{priv} → private IP</span>}
        <div className="ml-auto flex gap-2">
          <button className={btn} onClick={() => actions.showInGraph(d.node.id)}><Icon name="share" size={14} />Graph</button>
          {actions.has("passive_intel.footprint") && <button className={btn} onClick={() => actions.run("passive_intel.footprint", [d.node.id], false)}>Run footprint</button>}
        </div>
      </div>
      {s("profiled") ? (
        <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Item k="Registrar" v={s("registrar")} /><Item k="Created" v={s("created").slice(0, 10)} /><Item k="Expires" v={s("expires").slice(0, 10)} />
          <Item k="DMARC" v={s("dmarc") === "MISSING" ? "missing (spoofing risk)" : s("dmarc")} warn={s("dmarc") === "MISSING"} />
          <Item k="MX" v={s("mx")} /><Item k="Name servers" v={s("ns")} /><Item k="DKIM selectors" v={s("dkim_selectors") || "none found"} />
          <Item k="SaaS vendors (TXT)" v={s("saas_vendors")} /><Item k="SPF ranges" v={s("spf_ranges")} /><Item k="SPF third-party includes" v={s("spf_third_party")} />
        </div>
      ) : <p className="mb-4 text-sm text-zinc-500">Not profiled yet: run “Domain profile” or “Full passive footprint” on it.</p>}
      <div className="mb-2 flex items-center gap-2">
        <input className={`${input} w-72`} placeholder='Filter… or "dangling" / "private"' value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="text-xs text-zinc-500">{rows.length} shown</span>
      </div>
      <div className="max-h-[28rem] overflow-auto rounded border border-zinc-800">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-zinc-900 text-zinc-500"><tr><th className="px-2 py-1.5">Name</th><th className="px-2">IPs</th><th className="px-2">CNAME</th><th className="px-2">Sources</th><th className="px-2">Flags</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.node.id} className="border-t border-zinc-800/70 hover:bg-zinc-900">
                <td className="px-2 py-1 font-mono text-zinc-200">{r.node.value}</td>
                <td className="px-2 font-mono">{r.ips.map((ip) => <button key={ip} className="mr-1.5 text-sky-300 hover:underline" onClick={() => onIp(ip)}>{ip}</button>)}</td>
                <td className="max-w-64 truncate px-2 font-mono text-zinc-400" title={r.cnames}>{r.cnames}</td>
                <td className="px-2 text-zinc-500">{r.sources}</td>
                <td className="px-2">{r.dangling && <span className="mr-1 rounded bg-red-950 px-1.5 text-red-300" title="CNAME points to a name that does not exist: possible subdomain takeover">dangling</span>}
                  {r.private && <span className="rounded bg-amber-950 px-1.5 text-amber-300" title="Public DNS name resolving to an internal address">private IP</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
