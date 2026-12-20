// Scan history of the case + diff of two scans.
import { callAction, ui, useCallback, useEffect, useState } from "@osint/plugin-ui";
import type { HostDiff, Scan } from "./types";

export default function History({ pluginId, caseId, reloadKey }: { pluginId: string; caseId: number; reloadKey: number }) {
  const [scans, setScans] = useState<Scan[]>([]);
  const [pick, setPick] = useState<string[]>([]);
  const [diff, setDiff] = useState<HostDiff[] | null>(null);
  const [msg, setMsg] = useState("");

  const load = useCallback(() => {
    callAction<{ scans: Scan[] }>(pluginId, "history", {}, caseId).then((r) => setScans(r.scans)).catch((e: unknown) => setMsg(String(e)));
  }, [pluginId, caseId]);
  useEffect(load, [load, reloadKey]);

  const toggle = (id: string) => { setDiff(null); setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2))); };
  const compare = async () => {
    const [a, b] = [...pick].sort(); // ids start with the timestamp: older first
    try { setDiff((await callAction<{ hosts: HostDiff[] }>(pluginId, "diff", { old: a, new: b }, caseId)).hosts); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };

  return (
    <section className={`${ui.card} space-y-3`}>
      <div className="flex items-center gap-2"><h2 className="text-lg font-semibold">Scan history</h2>
        <button className={ui.btn} onClick={load}>Reload</button>
        <button className={ui.primary} disabled={pick.length !== 2} onClick={compare}>Compare 2 selected</button>
        <span className="text-sm text-zinc-400">{msg}</span></div>
      {scans.length === 0 && <p className="text-sm text-zinc-500">No finished scans in this case yet.</p>}
      <ul className="max-h-72 overflow-auto text-sm">
        {scans.map((s) => (
          <li key={s.id} className="border-b border-zinc-800 py-1"><label className="flex items-center gap-2">
            <input type="checkbox" checked={pick.includes(s.id)} onChange={() => toggle(s.id)} />
            <span className="w-36 font-mono text-xs text-zinc-500">{s.time.replace("T", " ")}</span>
            <span className="flex-1">{s.label} · <span className="font-mono">{s.targets.join(" ")}</span>
              <div className="font-mono text-xs text-zinc-500">{s.args.join(" ")}</div></span>
            <span className="text-xs text-zinc-400">{s.hosts_up} up · {s.open_ports} open</span>
          </label></li>
        ))}
      </ul>
      {diff && (diff.length === 0 ? <p className="text-sm text-emerald-400">No differences.</p> : (
        <ul className="space-y-2 text-sm">
          {diff.map((h) => (
            <li key={h.ip}><span className="font-mono">{h.ip}</span>
              {h.state !== "same" && <span className={`ml-2 text-xs ${h.state === "new" ? "text-emerald-400" : "text-red-400"}`}>host {h.state}</span>}
              {Object.entries(h.opened).map(([p, d]) => <div key={p} className="text-emerald-300">+ {p} {d}</div>)}
              {Object.entries(h.closed).map(([p, d]) => <div key={p} className="text-red-300">− {p} {d}</div>)}
              {Object.entries(h.changed).map(([p, c]) => <div key={p} className="text-amber-300">~ {p} {c.from} → {c.to}</div>)}
            </li>
          ))}
        </ul>
      ))}
    </section>
  );
}
