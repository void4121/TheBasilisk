// Assets: Censys-style search over the hosts (IPs) of the case, with facets, host cards, a detail drawer and CSV export.
import { useMemo, useState } from "react";
import type { Edge, Node } from "../../api";
import { Icon } from "../../icons";
import { btn, iconBtn, input, primary } from "../../ui";
import { AssetHost, buildHosts, toCsv } from "./records";
import { detectTarget, matches, parse } from "./query";

export interface AssetActions {
  showInGraph: (id: number) => void;
  run: (transformId: string, ids: number[], active: boolean) => void;
  addAndRun: (type: string, value: string, transformId: string) => void;
  has: (transformId: string) => boolean;
}

const FACETS: [string, string][] = [["port", "Ports"], ["service", "Services"], ["asn", "ASN"], ["holder", "Network holder"], ["country", "Country"],
  ["cpe", "Software / CPE"], ["vuln", "Vulnerabilities"], ["server", "HTTP server"], ["cert", "Certificate names"], ["tag", "Tags"], ["source", "Source"]];
const EXAMPLES = ["port:3389", "service:ssh -asn:AS16509", "has:vuln", "title:\"index of\"", "shared:false has:port", "cpe:wordpress or cpe:drupal"];
const chip = "rounded px-1.5 py-0.5 text-[11px] font-mono";

export default function AssetsPage({ nodes, edges, actions, initialQuery = "" }: { nodes: Node[]; edges: Edge[]; actions: AssetActions; initialQuery?: string }) {
  const [q, setQ] = useState(initialQuery);
  const [applied, setApplied] = useState(initialQuery);
  const [live, setLive] = useState(true);
  const [shown, setShown] = useState(50);
  const [open, setOpen] = useState<AssetHost | null>(null);
  const hosts = useMemo(() => buildHosts(nodes, edges), [nodes, edges]);
  const groups = useMemo(() => parse(applied), [applied]);
  const result = useMemo(() => hosts.filter((h) => matches(h.fields, groups)), [hosts, groups]);
  const facets = useMemo(() => FACETS.map(([f, title]) => {
    const c = new Map<string, number>();
    result.forEach((h) => new Set(h.fields[f] ?? []).forEach((v) => c.set(v, (c.get(v) ?? 0) + 1)));
    return { f, title, top: [...c.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8) };
  }).filter((x) => x.top.length > 0), [result]);

  const search = (text = q) => {
    setApplied(text); setShown(50);
    const t = detectTarget(text);
    if (live && t) {
      const tid = t.type === "domain" ? "passive_intel.footprint" : "passive_intel.ip_enrich";
      if (actions.has(tid)) actions.addAndRun(t.type, t.value, tid);
    }
  };
  const addTerm = (f: string, v: string) => { const term = `${f}:${/\s/.test(v) ? `"${v}"` : v}`; const next = `${q} ${term}`.trim(); setQ(next); setApplied(next); setShown(50); };
  const exportCsv = () => {
    const url = URL.createObjectURL(new Blob([toCsv(result)], { type: "text/csv" }));
    const a = document.createElement("a"); a.href = url; a.download = "assets.csv"; a.click(); URL.revokeObjectURL(url);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="border-b border-zinc-800 bg-zinc-950/60 p-4">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Icon name="search" size={16} className="absolute left-3 top-2.5 text-zinc-500" />
            <input className={`${input} w-full py-2 pl-9 font-mono`} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()}
              placeholder='Search hosts: port:443 service:ssh -shared:true has:vuln "index of" … or type an IP / domain' />
          </div>
          <button className={primary} onClick={() => search()}>Search</button>
          <button className={btn} onClick={exportCsv} disabled={result.length === 0} title="Export the current results"><Icon name="upload" size={14} className="rotate-180" />CSV</button>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} />
            a single IP, CIDR or domain also starts a live passive lookup</label>
          <span className="mx-1">·</span>try
          {EXAMPLES.map((x) => <button key={x} className="rounded bg-zinc-900 px-1.5 py-0.5 font-mono text-zinc-400 hover:text-sky-300" onClick={() => { setQ(x); setApplied(x); }}>{x}</button>)}
        </div>
      </div>
      <div className="flex min-h-0 flex-1">
        <aside className="w-64 shrink-0 overflow-y-auto border-r border-zinc-800 p-3 text-sm">
          <div className="mb-3 text-zinc-400"><span className="text-lg font-semibold text-zinc-100">{result.length}</span> of {hosts.length} hosts</div>
          {facets.map(({ f, title, top }) => (
            <div key={f} className="mb-4">
              <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">{title}</div>
              {top.map(([v, n]) => (
                <button key={v} onClick={() => addTerm(f, v)} className="flex w-full items-center gap-2 rounded px-1.5 py-0.5 text-left hover:bg-zinc-800">
                  <span className="flex-1 truncate font-mono text-xs text-zinc-300" title={v}>{v}</span><span className="text-xs text-zinc-500">{n}</span>
                </button>
              ))}
            </div>
          ))}
        </aside>
        <div className="min-w-0 flex-1 overflow-y-auto p-4">
          {hosts.length === 0 && <Empty />}
          <div className="space-y-2">
            {result.slice(0, shown).map((h) => <HostCard key={h.ip.id} h={h} onOpen={() => setOpen(h)} onIp={(ip) => { setQ(`ip:${ip}`); setApplied(`ip:${ip}`); }} />)}
          </div>
          {result.length > shown && <button className={`${btn} mt-3`} onClick={() => setShown(shown + 50)}>Show more ({result.length - shown} left)</button>}
        </div>
        {open && <HostDrawer h={open} onClose={() => setOpen(null)} actions={actions} />}
      </div>
    </div>
  );
}

function Empty() {
  return (
    <div className="mx-auto mt-16 max-w-md text-center text-sm text-zinc-500">
      <Icon name="table" size={32} className="mx-auto mb-3 text-zinc-700" />
      <p>No IP addresses in this case yet. Type a domain above and press Search to run the full passive footprint, or
        open the <b>Recon runner</b> tool.</p>
    </div>
  );
}

function HostCard({ h, onOpen, onIp }: { h: AssetHost; onOpen: () => void; onIp: (ip: string) => void }) {
  const a = h.ip.attrs as Record<string, unknown>;
  const title = h.fields.title[0], server = h.fields.server[0];
  return (
    <div className="cursor-pointer rounded-lg border border-zinc-800 bg-zinc-900/60 p-3 hover:border-zinc-600" onClick={onOpen}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <button className="font-mono text-base text-sky-300 hover:underline" onClick={(e) => { e.stopPropagation(); onIp(h.ip.value); }}>{h.ip.value}</button>
        {h.hostnames.slice(0, 4).map((n) => <span key={n} className="font-mono text-xs text-zinc-400">{n}</span>)}
        {h.hostnames.length > 4 && <span className="text-xs text-zinc-600">+{h.hostnames.length - 4}</span>}
        <span className="ml-auto text-xs text-zinc-500">{[h.fields.asn[0], h.fields.holder[0], a.country].filter(Boolean).join(" · ")}</span>
      </div>
      {(title || server) && <div className="mt-1 truncate text-sm text-zinc-300">{title}{server && <span className="ml-2 text-xs text-zinc-500">{server}</span>}</div>}
      <div className="mt-2 flex flex-wrap gap-1">
        {h.services.map((s) => <span key={s.node.id} className={`${chip} bg-zinc-800 text-zinc-200`}>{s.port}/{s.proto}{(s.node.attrs as Record<string, unknown>).service ? ` ${String((s.node.attrs as Record<string, unknown>).service)}` : ""}</span>)}
        {h.vulns.slice(0, 6).map((v) => <span key={v.id} className={`${chip} bg-red-950 text-red-300`} title={v.label}>{v.value.length > 28 ? v.value.slice(0, 26) + "…" : v.value}</span>)}
        {h.vulns.length > 6 && <span className={`${chip} bg-red-950 text-red-300`}>+{h.vulns.length - 6}</span>}
        {h.software.slice(0, 3).map((s) => <span key={s.id} className={`${chip} bg-fuchsia-950 text-fuchsia-300`}>{s.value.replace(/^cpe:\/?[aoh]?:?/, "")}</span>)}
        {h.tags.map((t) => <span key={t} className={`${chip} ${t === "third-party" ? "bg-amber-950 text-amber-300" : "bg-zinc-800 text-zinc-400"}`}>{t}</span>)}
      </div>
    </div>
  );
}

function HostDrawer({ h, onClose, actions }: { h: AssetHost; onClose: () => void; actions: AssetActions }) {
  const a = h.ip.attrs as Record<string, unknown>;
  const row = (k: string, v: unknown) => (v === undefined || v === null || v === "" ? null : <><dt className="text-zinc-500">{k}</dt><dd className="break-all text-zinc-200">{String(v)}</dd></>);
  return (
    <aside className="w-[30rem] shrink-0 overflow-y-auto border-l border-zinc-800 bg-zinc-950 p-4 text-sm">
      <div className="mb-3 flex items-center gap-2">
        <span className="font-mono text-lg text-sky-300">{h.ip.value}</span>
        <button className={`${iconBtn} ml-auto`} onClick={onClose} aria-label="Close"><Icon name="x" /></button>
      </div>
      <div className="mb-4 flex flex-wrap gap-2">
        <button className={btn} onClick={() => actions.showInGraph(h.ip.id)}><Icon name="share" size={14} />Show in graph</button>
        {actions.has("passive_intel.ip_enrich") && <button className={btn} onClick={() => actions.run("passive_intel.ip_enrich", [h.ip.id], false)}>Refresh passive</button>}
        {actions.has("passive_intel.probe") && <button className={btn} onClick={() => actions.run("passive_intel.probe", [h.ip.id], true)}>Active probe…</button>}
        {actions.has("openvas.scan") && <button className={btn} onClick={() => actions.run("openvas.scan", [h.ip.id], true)}>OpenVAS scan…</button>}
      </div>
      <dl className="grid grid-cols-[7rem_1fr] gap-x-3 gap-y-1 text-xs">
        {row("hostnames", h.hostnames.join(", "))}{row("ASN", h.fields.asn.join(", "))}{row("holder", a.holder)}{row("prefix", a.prefix)}
        {row("org", a.org)}{row("netname", a.netname)}{row("country", a.country)}{row("tags", h.tags.join(", "))}{row("sources", h.sources.join(", "))}
      </dl>
      {h.shared && <p className="mt-3 rounded border border-amber-900 bg-amber-950/40 p-2 text-xs text-amber-200">Shared cloud/CDN/hosting space: do not scan it as the client's network without explicit permission.</p>}
      <h3 className="mb-2 mt-5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">Services ({h.services.length})</h3>
      <div className="space-y-2">
        {h.services.map((s) => {
          const at = s.node.attrs as Record<string, unknown>;
          return (
            <div key={s.node.id} className="rounded border border-zinc-800 bg-zinc-900/60 p-2 text-xs">
              <div className="font-mono text-zinc-100">{s.port}/{s.proto} <span className="text-zinc-400">{String(at.service ?? "")} {String(at.product ?? "")} {String(at.version ?? "")}</span>
                <span className="float-right text-zinc-600">{String(at.seen_by ?? s.node.source)}</span></div>
              {at.title || at.server || at.http_status ? <div className="text-zinc-300">HTTP {String(at.http_status ?? "")} {String(at.server ?? "")} {at.title ? `“${String(at.title)}”` : ""} {at.redirect ? `→ ${String(at.redirect)}` : ""}</div> : null}
              {at.banner ? <pre className="mt-1 whitespace-pre-wrap break-all text-zinc-400">{String(at.banner)}</pre> : null}
              {s.certs.map((c) => <div key={c.id} className="text-teal-300">{c.label} <span className="text-zinc-500">{String((c.attrs as Record<string, unknown>).issuer ?? "")}</span></div>)}
              {s.vulns.map((v) => <div key={v.id} className="text-red-300">{v.label}</div>)}
            </div>
          );
        })}
      </div>
      {h.vulns.length > 0 && <>
        <h3 className="mb-2 mt-5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">Vulnerabilities / leads ({h.vulns.length})</h3>
        <ul className="space-y-1 text-xs">{h.vulns.map((v) => {
          const cve = /^CVE-\d{4}-\d{4,}$/i.test(v.value) ? v.value.toUpperCase() : null;
          const va = v.attrs as Record<string, unknown>;
          return <li key={v.id}>{cve ? <a className="font-mono text-red-300 hover:underline" href={`https://nvd.nist.gov/vuln/detail/${cve}`} target="_blank" rel="noreferrer noopener">{cve}</a>
            : <span className="text-red-300">{v.label}</span>}<span className="ml-2 text-zinc-500">{String(va.note ?? va.threat ?? "")}</span></li>;
        })}</ul>
        <p className="mt-2 text-[11px] text-zinc-500">Passive CVEs/CPEs are leads to verify, never confirmed vulnerabilities.</p>
      </>}
      {h.software.length > 0 && <>
        <h3 className="mb-2 mt-5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">Software (CPE)</h3>
        <ul className="space-y-0.5 font-mono text-xs text-fuchsia-300">{h.software.map((s) => <li key={s.id}>{s.value}</li>)}</ul>
      </>}
      <details className="mt-5 text-xs"><summary className="cursor-pointer text-zinc-500">Raw attributes</summary>
        <pre className="mt-2 whitespace-pre-wrap break-all rounded bg-zinc-900 p-2 text-zinc-400">{JSON.stringify(h.ip.attrs, null, 2)}</pre></details>
    </aside>
  );
}
