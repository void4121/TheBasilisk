// App shell: top bar, grouped sidebar, and the current page (graph workspace, case pages, plugin tabs,
// or the profile pages Plugins / Account that are reached from the profile menu).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, Case, CaseGraph, Edge, Job, Node, PluginInfo, streamJob } from "./api";
import AssetsPage, { AssetActions } from "./components/assets/AssetsPage";
import DomainsPage from "./components/assets/DomainsPage";
import AppearancePage from "./components/AppearancePage";
import ToolsPage from "./components/ToolsPage";
import CaseDialog from "./components/CaseDialog";
import { EvidencePage, NotesPage, ReportPage } from "./components/CasePages";
import CommandPalette, { Command } from "./components/CommandPalette";
import GraphPage from "./components/GraphPage";
import { GraphHandle } from "./components/GraphView";
import AccountPage from "./components/AccountPage";
import AutomationsPage from "./components/AutomationsPage";
import BreachesPage from "./components/BreachesPage";
import AttackSurfacePage, { Plan } from "./components/AttackSurfacePage";
import ExploitsPage from "./components/ExploitsPage";
import SubjectsPage from "./components/subjects/SubjectsPage";
import DataPage from "./components/DataPage";
import PluginsPage from "./components/PluginsPage";
import Sidebar, { NavGroup } from "./components/Sidebar";
import { useStored } from "./components/Splitter";
import TopBar from "./components/TopBar";
import PluginTab from "./plugin-ui/PluginTab";
import { Icon } from "./icons";

type View = "graph" | "subjects" | "breaches" | "assets" | "domains" | "attack" | "exploit" | "notes" | "evidence" | "report" | "automations" | "plugins" | "tools" | "appearance" | "account" | "data" | `tab:${string}:${string}`; // tab:<plugin>:<tab id>
const CASE_VIEWS = ["graph", "subjects", "breaches", "assets", "domains", "attack", "exploit", "notes", "evidence", "report", "automations"];
const TAB_ICONS: Record<string, string> = { nmap: "target", recon_ng: "search", dns_basic: "upload", openvas: "shield", passive_intel: "route", recon_tools: "focus" };

export default function App() {
  const [view, setViewRaw] = useStored<string>("view", "graph");
  const setView = (v: View) => setViewRaw(v);
  const [cases, setCases] = useState<Case[]>([]);
  const [caseId, setCaseId] = useStored<number | null>("caseId", null);
  const [plugins, setPlugins] = useState<PluginInfo[]>([]);
  const [graph, setGraph] = useState<{ nodes: Node[]; edges: Edge[] }>({ nodes: [], edges: [] });
  const [selected, setSelected] = useState<number[]>([]);
  const [graphs, setGraphs] = useState<CaseGraph[]>([]);
  const [graphByCase, setGraphByCase] = useStored<Record<string, number>>("graphByCase", {}); // open graph tab per case
  const [toast, setToast] = useState<{ text: string; id: number } | null>(null);
  const [focusJob, setFocusJob] = useState<number | null>(null);
  const [jobsOpen, setJobsOpen] = useStored("jobsOpen", false);
  const [running, setRunning] = useState(0);
  const [collapsed, setCollapsed] = useStored("navCollapsed", false);
  const [dialog, setDialog] = useState<"new" | "edit" | null>(null);
  const [dossierId, setDossierId] = useState<number | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const openDossier = (id: number) => { setDossierId(id); setView("subjects"); };
  const graphRef = useRef<GraphHandle | null>(null);

  const current = cases.find((c) => c.id === caseId) ?? null;
  const say = useCallback((text: string) => setToast({ text, id: Date.now() }), []);
  const fail = (e: unknown) => say(e instanceof Error ? e.message : String(e));
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 6000); return () => clearTimeout(t); }, [toast]);

  const loadCases = useCallback(() => api.cases().then((c) => {
    setCases(c); setCaseId(c.some((x) => x.id === caseId) ? caseId : c[0]?.id ?? null);
  }).catch(fail), [caseId]);
  const loadGraph = useCallback(() => {
    if (!caseId) { setGraph({ nodes: [], edges: [] }); setGraphs([]); return; }
    // both in one go so the canvas never filters new nodes with old graph membership
    Promise.all([api.graph(caseId), api.graphs(caseId)]).then(([g, gs]) => { setGraph(g); setGraphs(gs); }).catch(fail);
  }, [caseId]);
  useEffect(() => { void loadCases(); api.plugins().then(setPlugins).catch(fail); }, []);
  useEffect(() => { setSelected([]); setFocusJob(null); setDossierId(null); loadGraph(); }, [loadGraph]);

  const activeGraph = graphs.find((g) => g.id === graphByCase[String(caseId)]) ?? graphs[0] ?? null;
  const setActiveGraph = (id: number) => { if (caseId) { setGraphByCase({ ...graphByCase, [String(caseId)]: id }); setSelected([]); } };
  const shownGraph = useMemo(() => {
    if (!activeGraph) return graph;
    const ids = new Set(activeGraph.entity_ids);
    return { nodes: graph.nodes.filter((n) => ids.has(n.id)), edges: graph.edges.filter((e) => ids.has(e.source) && ids.has(e.target)) };
  }, [graph, activeGraph]);

  const del = async () => {
    if (!caseId || selected.length === 0) return;
    if (selected.length > 1 && !confirm(`Delete ${selected.length} entities and their links?`)) return;
    try {
      const r = await api.deleteEntities(caseId, selected);
      say(`Deleted ${r.deleted.length} ${r.deleted.length === 1 ? "entity" : "entities"}`);
    } catch (e) { fail(e); }
    setSelected([]); loadGraph();
  };
  const run = async (tid: string) => {
    if (!caseId) return;
    const t = plugins.flatMap((p) => p.transforms).find((x) => x.id === tid);
    if (t && !t.passive && !confirm(`"${t.name}" is ACTIVE: it sends traffic to the selected targets.\n\n${t.description}\n\nOnly scan systems you are authorised to test. Run it?`)) return;
    try { const j = await api.startJob(caseId, tid, selected, {}, activeGraph?.id ?? null); setFocusJob(j.id); setJobsOpen(true); say(`Job #${j.id} started: ${t?.name ?? tid}`); } catch (e) { fail(e); }
  };
  const jobFinished = (j: Job) => {
    if (j.status === "succeeded") { loadGraph(); say(`Job #${j.id} done: ${j.result.entities_emitted ?? 0} entities, ${j.result.edges_emitted ?? 0} links`); }
    else say(`Job #${j.id} ${j.status}${j.error ? `: ${j.error}` : ""}`);
  };

  const selNodes = graph.nodes.filter((n) => selected.includes(n.id));
  const pluginTabs = plugins.filter((p) => !p.error).flatMap((p) => p.tabs.map((t) => ({ ...t, pluginId: p.id, view: `tab:${p.id}:${t.id}` as View })));
  const activeTab = pluginTabs.find((t) => t.view === view);
  const selTypes = new Set(selNodes.map((n) => n.type));
  const applicable = plugins.flatMap((p) => p.transforms.map((t) => ({ ...t, plugin: p.name })))
    .filter((t) => !t.needs_options && selTypes.size > 0 && [...selTypes].some((x) => t.input_types.includes(x)));

  const assetCount = graph.nodes.filter((n) => n.type === "ip").length;
  const subjectCount = graph.nodes.filter((n) => n.subject).length;
  const breachCount = graph.nodes.filter((n) => n.type === "breach").length;
  const vulnCount = graph.nodes.filter((n) => n.type === "vulnerability").length;
  const allTransforms = plugins.flatMap((p) => p.transforms);
  const runOn = async (tid: string, ids: number[], active: boolean) => {
    if (!caseId) return;
    const t = allTransforms.find((x) => x.id === tid);
    if ((active || (t && !t.passive)) && !confirm(`"${t?.name ?? tid}" is ACTIVE: it sends traffic to the target.\n\nOnly scan systems you are authorised to test. Run it?`)) return;
    try {
      const j = await api.startJob(caseId, tid, ids);
      setFocusJob(j.id);
      say(`Job #${j.id} started: ${t?.name ?? tid}. Results appear when it finishes.`);
      streamJob(j.id, () => undefined, (done) => jobFinished(done));
    } catch (e) { fail(e); }
  };
  const actions: AssetActions = {
    showInGraph: (id) => { setView("graph"); setSelected([id]); setTimeout(() => graphRef.current?.focus(id), 150); },
    run: (tid, ids, active) => void runOn(tid, ids, active),
    addAndRun: (type, value, tid) => { if (caseId) api.addEntity(caseId, type, value).then((n) => { loadGraph(); void runOn(tid, [n.id], false); }).catch(fail); },
    has: (tid) => allTransforms.some((t) => t.id === tid),
  };
  const [assetQuery, setAssetQuery] = useState("");

  const groups: NavGroup[] = [
    { title: "Case", items: [
      { view: "graph", label: "Graph", icon: "share", badge: graph.nodes.length ? String(graph.nodes.length) : undefined },
      { view: "subjects", label: "Subjects", icon: "user", badge: subjectCount ? String(subjectCount) : undefined },
      { view: "breaches", label: "Breaches", icon: "lock", badge: breachCount ? String(breachCount) : undefined },
      { view: "assets", label: "Assets", icon: "table", badge: assetCount ? String(assetCount) : undefined },
      { view: "domains", label: "Domains", icon: "globe" },
      { view: "attack", label: "Attack surface", icon: "shield", badge: vulnCount ? String(vulnCount) : undefined },
      { view: "exploit", label: "Exploitation", icon: "target" },
      { view: "notes", label: "Notes", icon: "file" }, { view: "evidence", label: "Evidence", icon: "clip" }, { view: "report", label: "Report", icon: "printer" },
      { view: "automations", label: "Automations", icon: "activity" }] },
    { title: "Tools", items: pluginTabs.map((t) => ({ view: t.view, label: t.title, icon: TAB_ICONS[t.pluginId] ?? "wrench" })) },
  ];

  const commands = useMemo<Command[]>(() => {
    const go = (v: View) => () => setView(v);
    const list: Command[] = [
      { id: "v:graph", label: "Go to Graph", run: go("graph") },
      { id: "v:subjects", label: "Go to Subjects (dossiers, search launcher)", run: go("subjects") },
      { id: "v:breaches", label: "Go to Breaches & ransomware claims", run: go("breaches") },
      { id: "v:assets", label: "Go to Assets (host search)", run: go("assets") },
      { id: "v:domains", label: "Go to Domains", run: go("domains") },
      { id: "v:attack", label: "Go to Attack surface (criticality, prioritised findings)", run: go("attack") },
      { id: "v:exploit", label: "Go to Exploitation (plan & record)", run: go("exploit") },
      { id: "v:notes", label: "Go to Notes", run: go("notes") },
      { id: "v:evidence", label: "Go to Evidence", run: go("evidence") },
      { id: "v:report", label: "Go to Report", run: go("report") },
      { id: "v:automations", label: "Go to Automations (auto-run transforms)", run: go("automations") },
      { id: "v:plugins", label: "Plugins & API keys", run: go("plugins") },
      { id: "v:tools", label: "Tools & installs", run: go("tools") },
      { id: "v:appearance", label: "Appearance / theme", run: go("appearance") },
      { id: "v:account", label: "Account & password", run: go("account") },
      { id: "v:data", label: "Data folder & backup", run: go("data") },
      ...graphs.map((g) => ({ id: `g:${g.id}`, label: `Open graph: ${g.name}`, hint: "graph", run: () => { setActiveGraph(g.id); setView("graph"); } })),
      { id: "c:new", label: "New case", run: () => setDialog("new") },
      { id: "c:scope", label: "Edit case settings & scope", run: () => setDialog("edit") },
      { id: "j:toggle", label: "Show / hide jobs", run: () => setJobsOpen(!jobsOpen) },
      ...pluginTabs.map((t) => ({ id: t.view, label: `Open ${t.title}`, hint: "tool", run: go(t.view) })),
      ...cases.map((c) => ({ id: `case:${c.id}`, label: `Switch to case: ${c.name}`, hint: "case", run: () => { setCaseId(c.id); setView("graph"); } })),
      ...graph.nodes.map((n) => ({ id: `n:${n.id}`, label: `Find ${n.value}`, hint: n.type,
        run: () => { setView("graph"); setSelected([n.id]); setTimeout(() => graphRef.current?.focus(n.id), 80); } })),
      ...applicable.map((t) => ({ id: `t:${t.id}`, label: `Run ${t.name} on selection`, hint: t.passive ? "passive" : "active", run: () => void run(t.id) })),
    ];
    if (caseId !== null) list.push({ id: "r:html", label: "Open printable report", run: () => window.open(api.reportUrl(caseId, "html"), "_blank") });
    return list;
  }, [cases, graph.nodes, graphs, pluginTabs.length, applicable.length, caseId, selected.join(","), jobsOpen]); // rebuilt when inputs change

  const needsCase = CASE_VIEWS.includes(view) || activeTab?.placement === "case";
  const body = () => {
    if (view === "plugins") return <div className="min-h-0 flex-1 overflow-auto"><PluginsPage plugins={plugins} /></div>;
    if (view === "tools") return <div className="min-h-0 flex-1 overflow-auto"><ToolsPage /></div>;
    if (view === "appearance") return <div className="min-h-0 flex-1 overflow-auto"><AppearancePage /></div>;
    if (view === "data") return <div className="min-h-0 flex-1 overflow-auto"><DataPage say={say} /></div>;
    if (view === "account") return <div className="min-h-0 flex-1 overflow-auto"><AccountPage /></div>;
    if (needsCase && !current) return <NoCase onNew={() => setDialog("new")} />;
    if (activeTab) return (
      <div className="min-h-0 flex-1 overflow-auto">
        <PluginTab key={activeTab.view} component={activeTab.component} pluginId={activeTab.pluginId} caseId={caseId}
          currentCase={current} selected={selNodes} refreshGraph={loadGraph} />
      </div>
    );
    if (current && view === "assets") return <AssetsPage key={assetQuery} nodes={graph.nodes} edges={graph.edges} actions={actions} initialQuery={assetQuery} />;
    if (current && view === "domains") return <DomainsPage nodes={graph.nodes} edges={graph.edges} actions={actions} onIp={(ip) => { setAssetQuery(`ip:${ip}`); setView("assets"); }} />;
    if (current && view === "subjects") return <div className="min-h-0 flex-1 overflow-auto"><SubjectsPage c={current} nodes={graph.nodes} edges={graph.edges} reload={loadGraph} say={say}
      focusId={dossierId} setFocusId={setDossierId} onShow={actions.showInGraph} /></div>;
    if (current && view === "breaches") return <div className="min-h-0 flex-1 overflow-auto"><BreachesPage c={current} nodes={graph.nodes} edges={graph.edges} reload={loadGraph} say={say}
      onShow={actions.showInGraph} run={(tid, ids) => void runOn(tid, ids, false)} has={actions.has} /></div>;
    if (current && view === "attack") return <div className="min-h-0 flex-1 overflow-auto"><AttackSurfacePage c={current} nodes={graph.nodes} say={say}
      onShow={actions.showInGraph} onPlan={(p) => { setPlan(p); setView("exploit"); }} /></div>;
    if (current && view === "exploit") return <div className="min-h-0 flex-1 overflow-auto"><ExploitsPage c={current} nodes={graph.nodes} say={say}
      onShow={actions.showInGraph} prefill={plan} clearPrefill={() => setPlan(null)} /></div>;
    if (current && view === "notes") return <div className="min-h-0 flex-1 overflow-auto"><NotesPage c={current} /></div>;
    if (current && view === "evidence") return <div className="min-h-0 flex-1 overflow-auto"><EvidencePage c={current} /></div>;
    if (current && view === "automations") return <div className="min-h-0 flex-1 overflow-auto"><AutomationsPage c={current} plugins={plugins} nodes={graph.nodes} say={say} /></div>;
    if (current && view === "report") return <div className="min-h-0 flex-1 overflow-auto"><ReportPage c={current} /></div>;
    if (!current) return <NoCase onNew={() => setDialog("new")} />;
    return <GraphPage caseId={current.id} graph={shownGraph} graphs={graphs} activeGraph={activeGraph} setActiveGraph={setActiveGraph} reload={loadGraph} selected={selected} setSelected={setSelected} graphRef={graphRef}
      transforms={applicable} onRun={(id) => void run(id)} onDelete={() => void del()} say={say} focusJob={focusJob} setFocusJob={setFocusJob}
      onJobFinished={jobFinished} jobsOpen={jobsOpen} setJobsOpen={setJobsOpen} onRunning={setRunning} onOpenDossier={openDossier} />;
  };

  return (
    <div className="app-glow flex h-full flex-col text-zinc-100">
      <CommandPalette commands={commands} />
      <TopBar cases={cases} current={current} onSwitch={(id) => { setCaseId(id); if (!CASE_VIEWS.includes(view) && !activeTab) setView("graph"); }}
        onNewCase={() => setDialog("new")} onEditCase={() => setDialog("edit")} running={running}
        onShowJobs={() => { setView("graph"); setJobsOpen(true); }} onOpen={(v) => setView(v)} />
      <div className="flex min-h-0 flex-1">
        <Sidebar groups={groups} view={view} onView={(v) => setView(v as View)} collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
        <main className="flex min-w-0 flex-1 flex-col">{body()}</main>
      </div>
      {dialog && <CaseDialog existing={dialog === "edit" ? current : null} onClose={() => setDialog(null)}
        onSaved={(c) => { setDialog(null); setCaseId(c.id); void loadCases(); say(dialog === "new" ? `Case "${c.name}" created` : "Case saved"); }} />}
      {toast && (
        <div key={toast.id} className="fixed bottom-4 right-4 z-50 flex max-w-md items-start gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-3 text-sm shadow-2xl">
          <span className="flex-1 break-words">{toast.text}</span>
          <button className="text-zinc-500 hover:text-zinc-200" onClick={() => setToast(null)}><Icon name="x" size={14} /></button>
        </div>
      )}
    </div>
  );
}

function NoCase({ onNew }: { onNew: () => void }) {
  return (
    <div className="flex flex-1 items-center justify-center p-6">
      <div className="max-w-md text-center">
        <Icon name="briefcase" size={36} className="mx-auto mb-4 text-zinc-600" />
        <h1 className="text-lg font-semibold">No case selected</h1>
        <p className="mt-1 text-sm text-zinc-400">A case holds the entities, scope, notes and evidence of one investigation.</p>
        <button className="mt-4 rounded-md bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500" onClick={onNew}>Create a case</button>
      </div>
    </div>
  );
}
