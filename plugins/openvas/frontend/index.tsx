// OpenVAS tab: connection status, start a scan on the graph selection, recent gvmd tasks + report import.
import { callAction, definePlugin, host, Job, JobLog, TabProps, ui, useCallback, useEffect, useState } from "@osint/plugin-ui";

interface Item { id: string; name: string }
interface Status { ok: boolean; message?: string; version?: string; configs?: Item[]; port_lists?: Item[]; scanners?: Item[];
  defaults?: Record<string, string>; alive_tests?: string[]; alive_default?: string }
interface Task { id: string; name: string; status: string; progress: number; last_report: string | null; severity: string; comment: string }

const TARGETS = ["ip", "host", "domain", "netblock"];
const STATUS_TONE: Record<string, string> = { Done: "text-emerald-400", Running: "text-sky-400", Requested: "text-sky-300", Queued: "text-zinc-400",
  Stopped: "text-amber-400", Interrupted: "text-red-400", New: "text-zinc-500" };
const sevTone = (s: number) => (s >= 9 ? "bg-red-600" : s >= 7 ? "bg-orange-600" : s >= 4 ? "bg-amber-500 text-zinc-950" : s > 0 ? "bg-sky-700" : "bg-zinc-700");

function OpenvasTab({ pluginId, caseId, selected, refreshGraph }: TabProps) {
  const [st, setSt] = useState<Status | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [opt, setOpt] = useState({ config_id: "", port_list_id: "", scanner_id: "", alive_test: "" });
  const [jobId, setJobId] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const targets = selected.filter((n) => TARGETS.includes(n.type));

  const loadStatus = useCallback(() => {
    setSt(null);
    callAction<Status>(pluginId, "status", {}, caseId).then((s) => {
      setSt(s);
      if (s.ok) {
        const byName = (list: Item[] | undefined, name: string | undefined) => list?.find((i) => i.name === name)?.id ?? list?.[0]?.id ?? "";
        setOpt({ config_id: byName(s.configs, s.defaults?.config), port_list_id: byName(s.port_lists, s.defaults?.port_list),
          scanner_id: byName(s.scanners, s.defaults?.scanner), alive_test: s.alive_default ?? "Scan Config Default" });
      }
    }).catch((e: unknown) => setSt({ ok: false, message: String(e) }));
  }, [pluginId, caseId]);
  const loadTasks = useCallback(() => {
    callAction<{ tasks: Task[] }>(pluginId, "tasks", {}, caseId).then((r) => setTasks(r.tasks)).catch(() => undefined);
  }, [pluginId, caseId]);
  useEffect(() => { loadStatus(); loadTasks(); }, [loadStatus, loadTasks]);
  useEffect(() => { if (!tasks.some((t) => ["Running", "Requested", "Queued"].includes(t.status))) return; const t = setInterval(loadTasks, 10000); return () => clearInterval(t); }, [tasks, loadTasks]);

  const start = async () => {
    if (caseId === null || targets.length === 0) return;
    const names = targets.map((n) => n.value).slice(0, 8).join(", ");
    if (!confirm(`Start an OpenVAS vulnerability scan of ${targets.length} target(s)?\n\n${names}${targets.length > 8 ? " …" : ""}\n\n`
      + "Vulnerability scans are intrusive and can disrupt fragile services. Only scan systems you are authorised to test.")) return;
    try { const j = await host.startJob(caseId, "openvas.scan", targets.map((n) => n.id), opt); setJobId(j.id); setMsg(""); setTimeout(loadTasks, 1500); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const importReport = async (reportId: string) => {
    if (caseId === null) return;
    if (targets.length === 0) { setMsg("Select the hosts/IPs/netblocks in the graph whose findings you want to import."); return; }
    try { const j = await host.startJob(caseId, "openvas.import_report", targets.map((n) => n.id), { report_id: reportId }); setJobId(j.id); setMsg(""); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const done = (_j: Job, live: boolean) => { if (live) { refreshGraph(); loadTasks(); } };
  const sel = (key: keyof typeof opt, list: Item[] | string[] | undefined) => (
    <select className={`${ui.input} w-full`} value={opt[key]} onChange={(e) => setOpt({ ...opt, [key]: e.target.value })}>
      {(list ?? []).map((i) => typeof i === "string" ? <option key={i} value={i}>{i}</option> : <option key={i.id} value={i.id}>{i.name}</option>)}
    </select>
  );

  return (
    <div className={ui.page}>
      <div className="flex items-start gap-3">
        <div className="flex-1"><h1 className="text-xl font-semibold">OpenVAS / Greenbone</h1>
          <p className="text-sm text-zinc-400">Runs vulnerability scans on your local OpenVAS and turns findings into ports and vulnerabilities on the graph.</p></div>
        <button className={ui.btn} onClick={() => { loadStatus(); loadTasks(); }}>Refresh</button>
      </div>

      {st === null ? <div className={ui.card}><p className="text-sm text-zinc-500">Connecting to gvmd…</p></div> : !st.ok ? (
        <div className="rounded-lg border border-amber-800 bg-amber-950/30 p-4 text-sm">
          <div className="mb-1 font-medium text-amber-200">Not connected to OpenVAS</div>
          <p className="text-amber-100/80">{st.message}</p>
          <ol className="mt-3 list-decimal space-y-1 pl-5 text-zinc-300">
            <li>Make sure OpenVAS runs: <code className="text-sky-300">sudo gvm-start</code> (first time: <code className="text-sky-300">sudo gvm-setup</code>).</li>
            <li>Allow this app to use gvmd's socket: <code className="text-sky-300">sudo usermod -aG _gvm $USER</code>, then log out and back in.</li>
            <li>Enter your Greenbone login: profile menu (top right) → <b>Plugins & API keys</b> → OpenVAS → Settings & keys.</li>
          </ol>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className={`${ui.card} space-y-3`}>
            <div className="flex items-baseline justify-between"><h2 className="font-medium">New scan</h2><span className="text-xs text-emerald-400">connected · gvmd {st.version}</span></div>
            <div>
              <div className={`${ui.sectionTitle} mb-1`}>Targets (graph selection)</div>
              {targets.length === 0 ? <p className="text-sm text-zinc-500">Select IPs, hosts, domains or netblocks in the graph first.</p> : (
                <div className="flex max-h-28 flex-wrap gap-1 overflow-auto">{targets.map((n) => <span key={n.id} className="rounded bg-zinc-800 px-2 py-0.5 font-mono text-xs">{n.value}</span>)}</div>
              )}
            </div>
            <label className="block text-sm"><span className="text-zinc-400">Scan config</span>{sel("config_id", st.configs)}</label>
            <label className="block text-sm"><span className="text-zinc-400">Port list</span>{sel("port_list_id", st.port_lists)}</label>
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm"><span className="text-zinc-400">Scanner</span>{sel("scanner_id", st.scanners)}</label>
              <label className="block text-sm"><span className="text-zinc-400">Alive test</span>{sel("alive_test", st.alive_tests)}</label>
            </div>
            <p className="text-xs text-zinc-500">Targets are checked against the case scope. Hosts that block ping: use alive test “Consider Alive”.</p>
            <button className={ui.primary} disabled={targets.length === 0 || caseId === null} onClick={start}>Start scan</button>
            {msg && <p className="text-sm text-amber-300">{msg}</p>}
          </section>

          <section className={`${ui.card} space-y-2`}>
            <h2 className="font-medium">Recent OpenVAS tasks</h2>
            <p className="text-xs text-zinc-500">Includes scans started in Greenbone's web UI. “Import” adds a report's findings for the selected graph entities.</p>
            <div className="max-h-96 overflow-auto">
              <table className="w-full text-sm">
                <tbody>
                  {tasks.length === 0 && <tr><td className="py-2 text-zinc-500">No tasks yet.</td></tr>}
                  {tasks.map((t) => {
                    const sev = Number(t.severity || 0);
                    return (
                      <tr key={t.id} className="border-t border-zinc-800">
                        <td className="py-2 pr-2"><div className="truncate text-zinc-200" title={t.name}>{t.name}</div>
                          <div className={`text-xs ${STATUS_TONE[t.status] ?? "text-zinc-400"}`}>{t.status}{["Running", "Requested"].includes(t.status) ? ` · ${t.progress}%` : ""}</div>
                          {t.status === "Running" && <div className="mt-1 h-1 rounded bg-zinc-800"><div className="h-1 rounded bg-sky-500" style={{ width: `${t.progress}%` }} /></div>}</td>
                        <td className="w-14 text-center">{t.severity !== "" && <span className={`rounded px-1.5 py-0.5 text-xs ${sevTone(sev)}`}>{sev.toFixed(1)}</span>}</td>
                        <td className="w-20 text-right">{t.last_report && <button className={ui.btn} onClick={() => importReport(t.last_report!)}>Import</button>}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {jobId !== null && (
        <section className={ui.card}>
          <div className="mb-2 font-medium">Job #{jobId}</div>
          <JobLog key={jobId} jobId={jobId} onDone={done} className="max-h-72 rounded bg-zinc-950" />
        </section>
      )}
    </div>
  );
}

export default definePlugin({ tabs: { OpenvasTab } });
