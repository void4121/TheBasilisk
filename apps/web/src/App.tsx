import { useCallback, useEffect, useState } from "react";
import { api, Case, ENTITY_TYPES, Edge, Job, Node, PluginInfo } from "./api";
import GraphView from "./components/GraphView";
import JobsPanel from "./components/JobsPanel";

type View = "cases" | "plugins";
const btn = "rounded-md bg-zinc-800 px-3 py-1.5 text-sm hover:bg-zinc-700 disabled:opacity-40";
const primary = "rounded-md bg-sky-600 px-3 py-1.5 text-sm font-medium hover:bg-sky-500 disabled:opacity-40";
const input = "rounded-md border border-zinc-700 bg-zinc-900 px-2 py-1.5 text-sm outline-none focus:border-sky-500";

export default function App() {
  const [view, setView] = useState<View>("cases");
  const [cases, setCases] = useState<Case[]>([]);
  const [caseId, setCaseId] = useState<number | null>(null);
  const [plugins, setPlugins] = useState<PluginInfo[]>([]);
  const [graph, setGraph] = useState<{ nodes: Node[]; edges: Edge[] }>({ nodes: [], edges: [] });
  const [selected, setSelected] = useState<number[]>([]);
  const [msg, setMsg] = useState("");
  const [type, setType] = useState("domain");
  const [value, setValue] = useState("");
  const [focusJob, setFocusJob] = useState<number | null>(null);

  const current = cases.find((c) => c.id === caseId) ?? null;
  const fail = (e: unknown) => setMsg(e instanceof Error ? e.message : String(e));

  const loadCases = useCallback(() => api.cases().then((c) => { setCases(c); setCaseId((id) => id ?? c[0]?.id ?? null); }).catch(fail), []);
  const loadGraph = useCallback(() => { if (caseId) api.graph(caseId).then(setGraph).catch(fail); }, [caseId]);
  useEffect(() => { loadCases(); api.plugins().then(setPlugins).catch(fail); }, [loadCases]);
  useEffect(() => { setSelected([]); setFocusJob(null); loadGraph(); }, [loadGraph]);

  const newCase = async () => {
    const name = prompt("Case name?");
    if (!name) return;
    const c = await api.createCase({ name, description: "", scope: "" });
    await loadCases(); setCaseId(c.id);
  };
  const editScope = async () => {
    if (!current) return;
    const scope = prompt("Scope (one domain / IP / CIDR per line, use \\n between entries). Active transforms are blocked outside scope:", current.scope.replace(/\n/g, "\\n"));
    if (scope === null) return;
    await api.updateCase(current.id, { name: current.name, description: current.description, scope: scope.replace(/\\n/g, "\n") });
    loadCases();
  };
  const add = async () => {
    if (!caseId || !value.trim()) return;
    try { await api.addEntity(caseId, type, value); setValue(""); setMsg(""); loadGraph(); } catch (e) { fail(e); }
  };
  const del = async () => {
    if (!caseId) return;
    await Promise.all(selected.map((id) => api.deleteEntity(caseId, id)));
    setSelected([]); loadGraph();
  };
  const run = async (tid: string) => {
    if (!caseId) return;
    const t = plugins.flatMap((p) => p.transforms).find((x) => x.id === tid);
    if (t && !t.passive && !confirm(`"${t.name}" is ACTIVE: it sends traffic to the selected targets.\n\n${t.description}\n\nOnly scan systems you are authorised to test. Run it?`)) return;
    try { const j = await api.startJob(caseId, tid, selected); setFocusJob(j.id); setMsg(`Job #${j.id} started`); } catch (e) { fail(e); }
  };
  const jobFinished = (j: Job) => {
    if (j.status === "succeeded") { loadGraph(); setMsg(`Job #${j.id} done: ${j.result.entities_emitted ?? 0} entities, ${j.result.edges_emitted ?? 0} edges`); }
    else setMsg(`Job #${j.id} ${j.status}${j.error ? `: ${j.error}` : ""}`);
  };

  const selNodes = graph.nodes.filter((n) => selected.includes(n.id));
  const selTypes = new Set(selNodes.map((n) => n.type));
  const applicable = plugins.flatMap((p) => p.transforms.map((t) => ({ ...t, plugin: p.name })))
    .filter((t) => selTypes.size > 0 && [...selTypes].some((x) => t.input_types.includes(x)));

  return (
    <div className="flex h-full">
      <nav className="flex w-52 flex-col gap-1 border-r border-zinc-800 bg-zinc-900/60 p-3">
        <div className="mb-3 text-lg font-semibold tracking-tight">OSINT Platform</div>
        {(["cases", "plugins"] as View[]).map((v) => (
          <button key={v} onClick={() => setView(v)} className={`rounded-md px-3 py-2 text-left text-sm capitalize ${view === v ? "bg-sky-600/20 text-sky-300" : "text-zinc-400 hover:bg-zinc-800"}`}>{v}</button>
        ))}
        <div className="mt-auto text-xs text-zinc-600">v0.1 · Phase 1</div>
      </nav>

      <main className="flex min-w-0 flex-1 flex-col">
        {view === "plugins" ? (
          <div className="space-y-4 overflow-auto p-6">
            <h1 className="text-xl font-semibold">Plugins</h1>
            {plugins.map((p) => (
              <div key={p.id} className="rounded-lg border border-zinc-800 bg-zinc-900 p-4">
                <div className="flex items-baseline gap-2"><span className="font-medium">{p.name}</span><span className="text-xs text-zinc-500">v{p.version}</span></div>
                <p className="text-sm text-zinc-400">{p.description}</p>
                {p.error && <p className="mt-2 text-sm text-red-400">Error: {p.error}</p>}
                <ul className="mt-3 space-y-1.5">
                  {p.transforms.map((t) => (
                    <li key={t.id} className="text-sm"><span className="font-mono text-sky-300">{t.id}</span>
                      <span className={`ml-2 rounded px-1.5 text-xs ${t.passive ? "bg-emerald-900 text-emerald-300" : "bg-amber-900 text-amber-300"}`}>{t.passive ? "passive" : "active"}</span>
                      <div className="text-zinc-500">{t.description} ({t.input_types.join(", ")} → {t.output_types.join(", ") || "—"})</div></li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ) : (
          <>
            <header className="flex flex-wrap items-center gap-2 border-b border-zinc-800 p-3">
              <select className={input} value={caseId ?? ""} onChange={(e) => setCaseId(Number(e.target.value))}>
                {cases.length === 0 && <option value="">No cases yet</option>}
                {cases.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              <button className={btn} onClick={newCase}>New case</button>
              <button className={btn} onClick={editScope} disabled={!current}>Scope{current?.scope ? " ✓" : ""}</button>
              <div className="mx-2 h-6 w-px bg-zinc-800" />
              <select className={input} value={type} onChange={(e) => setType(e.target.value)}>{ENTITY_TYPES.map((t) => <option key={t}>{t}</option>)}</select>
              <input className={`${input} w-64`} placeholder="Add entity value…" value={value} onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} />
              <button className={primary} onClick={add} disabled={!caseId}>Add</button>
              <span className="ml-auto text-sm text-zinc-400">{msg}</span>
            </header>
            <div className="flex min-h-0 flex-1">
              <div className="min-w-0 flex-1">{caseId ? <GraphView nodes={graph.nodes} edges={graph.edges} selected={selected} onSelect={setSelected} /> : <p className="p-6 text-zinc-500">Create a case to begin.</p>}</div>
              <aside className="w-80 overflow-auto border-l border-zinc-800 bg-zinc-900/60 p-4">
                <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-zinc-500">Selection</h2>
                {selNodes.length === 0 ? <p className="text-sm text-zinc-500">Click a node to see its details and available transforms.</p> : (
                  <>
                    <ul className="mb-3 space-y-1 text-sm">{selNodes.map((n) => <li key={n.id}><span className="text-zinc-500">{n.type}</span> {n.value}<div className="text-xs text-zinc-600">source: {n.source}</div>
                      {Object.entries(n.attrs ?? {}).filter(([, v]) => v !== "" && v !== null).map(([k, v]) => <div key={k} className="text-xs text-zinc-400">{k}: {String(v)}</div>)}</li>)}</ul>
                    <h3 className="mb-1 text-sm font-semibold uppercase tracking-wide text-zinc-500">Transforms</h3>
                    {applicable.length === 0 && <p className="text-sm text-zinc-500">No transforms for this type yet.</p>}
                    <div className="flex flex-col gap-2">
                      {applicable.map((t) => (
                        <button key={t.id} className={btn + " text-left"} onClick={() => run(t.id)} title={t.description}>
                          {t.name} <span className={`ml-1 text-xs ${t.passive ? "text-emerald-400" : "text-amber-400"}`}>{t.passive ? "passive" : "active"}</span>
                          <div className="text-xs text-zinc-500">{t.plugin}</div>
                        </button>
                      ))}
                    </div>
                    <button className="mt-4 text-sm text-red-400 hover:text-red-300" onClick={del}>Delete selected</button>
                  </>
                )}
              </aside>
            </div>
            {caseId !== null && <JobsPanel caseId={caseId} focusId={focusJob} onFocus={setFocusJob} onFinished={jobFinished} />}
          </>
        )}
      </main>
    </div>
  );
}
