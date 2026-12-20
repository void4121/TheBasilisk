// recon-ng tab: status, marketplace (install/remove), run an installed module on the selected entities.
import { callAction, definePlugin, host, Job, JobLog, TabProps, ui, useCallback, useEffect, useMemo, useState } from "@osint/plugin-ui";

interface Module { path: string; version: string; status: string; needs_keys: boolean; dependencies: boolean }
interface Status { installed: boolean; message?: string; home?: string; keys_set?: number; workspace?: string; rows?: Record<string, number> }

function ReconTab({ pluginId, caseId, selected, refreshGraph }: TabProps) {
  const [status, setStatus] = useState<Status | null>(null);
  const [modules, setModules] = useState<Module[]>([]);
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState("");
  const [output, setOutput] = useState<string[]>([]);
  const [module, setModule] = useState("");
  const [jobId, setJobId] = useState<number | null>(null);
  const [msg, setMsg] = useState("");

  const call = useCallback(async <T,>(action: string, params: Record<string, unknown> = {}) => {
    setBusy(action); setMsg("");
    try { return await callAction<T>(pluginId, action, params, caseId); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); return null; }
    finally { setBusy(""); }
  }, [pluginId, caseId]);

  const loadStatus = useCallback(() => { call<Status>("status").then((s) => s && setStatus(s)); }, [call]);
  const loadModules = useCallback(async (refresh = false) => {
    const r = await call<{ modules: Module[]; output: string[] }>("marketplace", { refresh });
    if (r) { setModules(r.modules); setOutput(r.output); }
  }, [call]);
  useEffect(() => { loadStatus(); }, [loadStatus]);
  useEffect(() => { if (status?.installed) void loadModules(); }, [status?.installed, loadModules]);

  const change = async (verb: "install" | "remove", path: string) => {
    const r = await call<{ ok: boolean; output: string[] }>(verb, { module: path });
    if (r) { setOutput(r.output); setMsg(r.ok ? `${verb === "install" ? "Installed" : "Removed"} ${path}` : `Could not ${verb} ${path}`); }
    await loadModules();
  };

  const installed = useMemo(() => modules.filter((m) => m.status !== "not installed"), [modules]);
  const shown = modules.filter((m) => m.path.includes(filter.trim().toLowerCase())).slice(0, 200);

  const run = async () => {
    if (caseId === null || !module || selected.length === 0) return;
    if (!confirm(`Run ${module} on ${selected.length} selected entities?\n\nSome recon-ng modules contact targets directly; only use them on systems you are authorised to test.`)) return;
    try { const j = await host.startJob(caseId, "recon_ng.run_module", selected.map((n) => n.id), { module }); setJobId(j.id); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const finished = (job: Job, live: boolean) => { if (live) { refreshGraph(); loadStatus(); setMsg(`Job #${job.id} ${job.status}${job.error ? `: ${job.error}` : ""}`); } };

  if (!status) return <p className="p-6 text-sm text-zinc-500">{busy ? "Checking recon-ng…" : msg}</p>;
  if (!status.installed) return (
    <div className="space-y-2 p-6"><h1 className="text-xl font-semibold">recon-ng</h1>
      <p className="text-sm text-red-300">{status.message}</p>
      <p className="text-sm text-zinc-400">On Kali: <code>sudo apt install recon-ng</code>, then reload this page.</p></div>
  );

  return (
    <div className="grid gap-4 p-6 lg:grid-cols-2">
      <section className={`${ui.card} space-y-3`}>
        <h1 className="text-xl font-semibold">Run a module</h1>
        <p className="text-sm text-zinc-400">Workspace <code>{status.workspace}</code> · {status.keys_set} API keys set (Plugins → recon-ng → Settings) · home <code className="break-all">{status.home}</code></p>
        <select className={`${ui.input} w-full`} value={module} onChange={(e) => setModule(e.target.value)}>
          <option value="">{installed.length ? "Choose an installed module…" : "Install a module first →"}</option>
          {installed.map((m) => <option key={m.path} value={m.path}>{m.path}</option>)}
        </select>
        <p className="text-sm">{selected.length === 0 ? <span className="text-zinc-500">Select entities on the Cases page; they are used as the module's SOURCE.</span>
          : <>Inputs: {selected.map((n) => <span key={n.id} className="mr-2 font-mono text-sky-300">{n.value}</span>)}</>}</p>
        <button className={ui.primary} onClick={run} disabled={!module || selected.length === 0}>Run module</button>
        <span className="ml-3 text-sm text-zinc-400">{msg}</span>
        {jobId !== null && <JobLog key={jobId} jobId={jobId} onDone={finished} className="h-64 rounded-md bg-zinc-950" />}
      </section>
      <section className={`${ui.card} space-y-3`}>
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-semibold">Marketplace</h2>
          <button className={ui.btn} onClick={() => loadModules(true)} disabled={!!busy}>{busy === "marketplace" ? "Loading…" : "Refresh index"}</button>
          <span className="text-xs text-zinc-500">{installed.length} installed / {modules.length}</span>
        </div>
        <input className={`${ui.input} w-full`} placeholder="Filter, e.g. domains-hosts" value={filter} onChange={(e) => setFilter(e.target.value)} />
        <ul className="max-h-96 overflow-auto text-sm">
          {shown.map((m) => (
            <li key={m.path} className="flex items-center gap-2 border-b border-zinc-800 py-1">
              <span className="flex-1 font-mono">{m.path}</span>
              {m.needs_keys && <span className="rounded bg-amber-900 px-1 text-xs text-amber-200" title="needs an API key">key</span>}
              {m.status === "not installed"
                ? <button className={ui.btn} disabled={!!busy} onClick={() => change("install", m.path)}>{busy === "install" ? "…" : "Install"}</button>
                : <><span className="text-xs text-emerald-400">{m.status}</span><button className={ui.btn} disabled={!!busy} onClick={() => change("remove", m.path)}>Remove</button></>}
            </li>
          ))}
        </ul>
        {output.length > 0 && <pre className="max-h-40 overflow-auto rounded-md bg-zinc-950 p-2 text-xs text-zinc-400">{output.join("\n")}</pre>}
      </section>
    </div>
  );
}

export default definePlugin({ tabs: { ReconTab } });
