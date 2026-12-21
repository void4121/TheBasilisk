// Case → Attack surface (ADR 0019): per-domain rollup of reachable assets, with asset-criticality tags and the
// case's vulnerabilities ranked worst-first (CISA KEV + EPSS + severity). Read-only analysis; it links out to the
// graph and to the Exploitation planner.
import { useCallback, useEffect, useState } from "react";
import { api, AssetVuln, AttackSurface, Case, Node } from "../api";
import { CRITICALITIES, crit } from "../criticality";
import { Icon } from "../icons";
import { btn, card, page, sectionTitle } from "../ui";

const SEV: Record<string, string> = {
  critical: "bg-red-950 text-red-300", high: "bg-orange-950 text-orange-300", medium: "bg-amber-950 text-amber-300",
  low: "bg-emerald-950 text-emerald-300", info: "bg-sky-950 text-sky-300", "": "bg-zinc-800 text-zinc-400",
};

export interface Plan { title: string; technique: string; entity_id: number | null; target: string }

interface Props { c: Case; nodes: Node[]; say: (m: string) => void; onShow: (id: number) => void; onPlan: (p: Plan) => void }

export default function AttackSurfacePage({ c, nodes, say, onShow, onPlan }: Props) {
  const [data, setData] = useState<AttackSurface | null>(null);
  const [busy, setBusy] = useState(false);
  const vulnId = useCallback((value: string) => nodes.find((n) => n.type === "vulnerability" && n.value === value)?.id ?? null, [nodes]);
  const load = useCallback(() => { setBusy(true); api.attackSurface(c.id).then(setData).catch((e) => say(String(e))).finally(() => setBusy(false)); }, [c.id, say]);
  useEffect(load, [load]);

  const plan = (v: AssetVuln) => onPlan({ title: `Exploit ${v.label || v.value}`, technique: v.value, entity_id: vulnId(v.value), target: "" });

  return (
    <div className={page}>
      <div className="flex items-center gap-3">
        <h1 className="flex items-center gap-2 text-lg font-semibold"><Icon name="shield" size={18} />Attack surface</h1>
        <button className={btn} onClick={load} disabled={busy}><Icon name="activity" size={14} />Refresh</button>
      </div>

      {data && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className={sectionTitle}>Criticality tags</span>
          {CRITICALITIES.filter((x) => x.id).map((x) => (
            <span key={x.id} className="inline-flex items-center gap-1 rounded-full border border-zinc-800 bg-zinc-900 px-2 py-0.5">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: x.dot }} />{x.label}
              <span className="text-zinc-500">{data.counts[x.id as string] ?? 0}</span>
            </span>
          ))}
          <span className="text-zinc-500">· tag assets in the inspector (select a node)</span>
        </div>
      )}

      {data && (
        <section className={card}>
          <div className="mb-2 flex items-center justify-between">
            <div className={sectionTitle}>Priority findings</div>
            <div className="text-xs text-zinc-500">Run <b>passive_intel → Prioritise CVEs (EPSS + CISA KEV)</b> on CVEs to fill EPSS/KEV</div>
          </div>
          {data.priority.length === 0 ? <p className="text-sm text-zinc-500">No vulnerabilities yet. Run nuclei / nikto / testssl, OpenVAS or IP enrichment.</p> : (
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-zinc-500"><th className="py-1">finding</th><th>severity</th><th>EPSS</th><th>KEV</th><th>priority</th><th></th></tr></thead>
              <tbody>
                {data.priority.slice(0, 100).map((v) => (
                  <tr key={v.value} className="border-t border-zinc-800/70">
                    <td className="py-1.5 pr-2"><div className="font-mono text-xs text-zinc-200">{v.value}</div><div className="text-xs text-zinc-500">{v.label !== v.value ? v.label : ""}</div></td>
                    <td><span className={`rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ${SEV[v.severity] ?? SEV[""]}`}>{v.severity || "—"}</span></td>
                    <td className="text-xs text-zinc-300">{v.epss != null ? `${(v.epss * 100).toFixed(1)}%` : "—"}</td>
                    <td>{v.kev ? <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${v.ransomware ? "bg-red-950 text-red-300" : "bg-orange-950 text-orange-300"}`} title={v.ransomware ? "On CISA KEV, used in ransomware" : "On CISA KEV"}>{v.ransomware ? "KEV · ransomware" : "KEV"}</span> : <span className="text-zinc-600">—</span>}</td>
                    <td><div className="flex items-center gap-2"><div className="h-1.5 w-16 rounded bg-zinc-800"><div className="h-1.5 rounded bg-sky-500" style={{ width: `${v.priority}%` }} /></div><span className="text-xs tabular-nums text-zinc-400">{v.priority}</span></div></td>
                    <td className="text-right">
                      {vulnId(v.value) != null && <button className="mr-1 text-zinc-500 hover:text-zinc-200" title="Show in graph" onClick={() => onShow(vulnId(v.value)!)}><Icon name="share" size={13} /></button>}
                      <button className="text-zinc-500 hover:text-sky-300" title="Plan an exploit for this finding" onClick={() => plan(v)}><Icon name="target" size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {data?.assets.map((a) => (
        <section key={a.domain.id} className={card}>
          <div className="flex flex-wrap items-center gap-2">
            <Icon name="globe" size={15} className="text-sky-400" />
            <button className="font-mono text-sm text-zinc-100 hover:underline" onClick={() => onShow(a.domain.id)}>{a.domain.value}</button>
            <span className={`inline-flex items-center gap-1 rounded-full border border-zinc-800 px-2 py-0.5 text-xs ${crit(a.criticality).tone}`}>
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: crit(a.criticality).dot }} />{crit(a.criticality).label}</span>
            <div className="ml-auto flex gap-3 text-xs text-zinc-400">
              <span>{a.hosts} hosts</span><span>{a.ips} IPs</span><span>{a.services.length} services</span><span>{a.urls} URLs</span>
              <span>{a.software.length} software</span><span className={a.vulns.length ? "text-amber-300" : ""}>{a.vulns.length} findings</span>
            </div>
          </div>
          {(a.services.length > 0 || a.software.length > 0) && (
            <div className="mt-2 flex flex-wrap gap-1 text-xs">
              {a.services.slice(0, 40).map((s) => <span key={s} className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-zinc-300">{s}</span>)}
              {a.software.slice(0, 30).map((s) => <span key={s} className="rounded bg-zinc-800/60 px-1.5 py-0.5 text-zinc-400">{s}</span>)}
            </div>
          )}
          {a.vulns.length > 0 && (
            <ul className="mt-2 space-y-1 text-xs">
              {a.vulns.slice(0, 20).map((v) => (
                <li key={v.value} className="flex items-center gap-2">
                  <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ${SEV[v.severity] ?? SEV[""]}`}>{v.severity || "—"}</span>
                  <span className="font-mono text-zinc-200">{v.value}</span>
                  {v.kev && <span className="text-red-300">KEV</span>}
                  <button className="ml-auto text-zinc-500 hover:text-sky-300" title="Plan an exploit" onClick={() => plan(v)}><Icon name="target" size={12} /></button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}

      {data && data.assets.length === 0 && <p className="text-sm text-zinc-500">No domains in this case yet. Add a domain and run recon to build its attack surface.</p>}
      {data && data.unassigned > 0 && <p className="text-xs text-zinc-500">{data.unassigned} infrastructure entities are not reachable from any domain (orphan IPs, stray findings). Link them so they appear under a domain.</p>}
    </div>
  );
}
