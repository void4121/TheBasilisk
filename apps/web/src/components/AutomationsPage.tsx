// Case → Automations (ADR 0017): "when a new <type> appears, run <transform> on it". Runs go through the normal
// scope check; chains stop after 3 steps.
import { useEffect, useMemo, useState } from "react";
import { api, AutoRule, Case, Node, PluginInfo } from "../api";
import { ENTITY_CATALOG, entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { btn, card, input, page, primary } from "../ui";

interface Props { c: Case; plugins: PluginInfo[]; nodes: Node[]; say: (m: string) => void }

export default function AutomationsPage({ c, plugins, nodes, say }: Props) {
  const [rules, setRules] = useState<AutoRule[]>([]);
  const [type, setType] = useState("domain");
  const [tid, setTid] = useState("");
  const fail = (e: unknown) => say(e instanceof Error ? e.message : String(e));
  const load = () => api.automations(c.id).then(setRules).catch(fail);
  useEffect(() => { void load(); }, [c.id]);
  const transforms = useMemo(() => plugins.filter((p) => !p.error).flatMap((p) => p.transforms.map((t) => ({ ...t, plugin: p.name }))), [plugins]);
  const byId = new Map(transforms.map((t) => [t.id, t]));
  const types = [...new Set([...ENTITY_CATALOG.map((t) => t.id), ...nodes.map((n) => n.type)])].filter((t) => transforms.some((x) => !x.needs_options && x.input_types.includes(t)));
  const fits = transforms.filter((t) => !t.needs_options && t.input_types.includes(type));
  const chosen = byId.get(tid);
  const add = () => api.addAutomation(c.id, type, tid).then(() => { setTid(""); void load(); say("Automation added"); }).catch(fail);
  return (
    <div className={`${page} max-w-3xl`}>
      <div><h1 className="text-xl font-semibold">Automations</h1>
        <p className="text-sm text-zinc-400">Run a transform automatically whenever a <b>new</b> entity of a type appears in “{c.name}”, whether you added it
          or a transform found it. Results can trigger further rules, up to 3 steps deep. Active transforms still only run on targets inside the case scope;
          a skipped run shows up as a failed job marked <span className="rounded bg-sky-950 px-1 text-[11px] text-sky-300">auto</span>.</p></div>

      <section className={`${card} space-y-3`}>
        <h2 className="font-medium">New rule</h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-zinc-400">When a new</span>
          <select className={input} value={type} onChange={(e) => { setType(e.target.value); setTid(""); }}>
            {types.map((t) => <option key={t} value={t}>{entityStyle(t).label}</option>)}
          </select>
          <span className="text-zinc-400">appears, run</span>
          <select className={`${input} min-w-64 flex-1`} value={tid} onChange={(e) => setTid(e.target.value)}>
            <option value="">choose a transform…</option>
            {fits.map((t) => <option key={t.id} value={t.id}>{t.plugin}: {t.name}{t.passive ? "" : " (ACTIVE)"}</option>)}
          </select>
          <button className={primary} disabled={!tid} onClick={() => void add()}><Icon name="plus" size={14} />Add</button>
        </div>
        {chosen && <p className="text-xs text-zinc-500">{chosen.description}{!chosen.passive && <b className="text-amber-400"> Active: it will contact every new in-scope target without asking.</b>}</p>}
      </section>

      <section className="space-y-2">
        {rules.length === 0 && <p className="text-sm text-zinc-500">No automations in this case yet. Example: when a new <i>Domain</i> appears, run <i>Subdomains (CT logs…)</i>; when a new <i>Username</i> appears, run <i>sherlock</i>.</p>}
        {rules.map((r) => {
          const t = byId.get(r.transform), st = entityStyle(r.entity_type);
          return (
            <div key={r.id} className={`${card} flex items-center gap-3 py-3 ${r.enabled ? "" : "opacity-60"}`}>
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: st.color }}><Icon name={st.icon} size={14} /></span>
              <div className="min-w-0 flex-1 text-sm">
                <div>New <b>{st.label}</b> → {t ? <>{t.name} {!t.passive && <span className="rounded bg-amber-950 px-1.5 text-[10px] uppercase text-amber-400">active</span>}</> : <code>{r.transform}</code>}</div>
                {r.problem && <div className="text-xs text-red-400">Not running: {r.problem}</div>}
              </div>
              <label className="flex items-center gap-1.5 text-xs text-zinc-400"><input type="checkbox" checked={r.enabled}
                onChange={(e) => api.setAutomation(c.id, r.id, e.target.checked).then(() => void load()).catch(fail)} />on</label>
              <button className={btn} title="Delete rule" onClick={() => api.deleteAutomation(c.id, r.id).then(() => void load()).catch(fail)}><Icon name="trash" size={14} /></button>
            </div>
          );
        })}
      </section>
    </div>
  );
}
