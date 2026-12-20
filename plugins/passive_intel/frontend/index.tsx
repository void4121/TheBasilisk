// Recon runner (ReconUI's Run tab): paste domains / org names / IPs, pick a mode, and it adds them to the case
// and starts the matching transforms as jobs. Results land in the graph, Assets and Domains pages.
import { definePlugin, host, Job, JobLog, TabProps, ui, useState } from "@osint/plugin-ui";

type Mode = "footprint" | "discovery" | "enrich" | "probe" | "org";
const MODES: Record<Mode, { label: string; help: string; active?: boolean }> = {
  footprint: { label: "Full passive pipeline", help: "Domains: profile → subdomains → resolve → enrich every public IP. Orgs: registry + certificate search. IPs: passive enrichment." },
  discovery: { label: "Discovery only", help: "Domains: DNS/mail profile + subdomains (not resolved). Orgs: registry + certificate search." },
  enrich: { label: "Enrich IPs (passive)", help: "Owner, ASN, reverse DNS and Shodan InternetDB for IPs and netblocks up to /24." },
  probe: { label: "Enrich IPs + ACTIVE probe", help: "Also connects to ~50 common ports on each IP (banners, TLS, HTTP). Only for in-scope IPs you are authorised to test.", active: true },
  org: { label: "Organization search", help: "ARIN/RIPE netblocks and ASNs, plus domains from certificates, for each org name." },
};
const lines = (t: string) => t.split(/[\n,]+/).map((x) => x.split("#")[0].trim()).filter(Boolean);

function ReconTab({ caseId, currentCase, refreshGraph }: TabProps) {
  const [mode, setMode] = useState<Mode>("footprint");
  const [domains, setDomains] = useState("");
  const [orgs, setOrgs] = useState("");
  const [ips, setIps] = useState("");
  const [auth, setAuth] = useState(false);
  const [jobs, setJobs] = useState<{ id: number; label: string }[]>([]);
  const [msg, setMsg] = useState("");

  const run = async () => {
    if (caseId === null) return;
    const m = MODES[mode];
    if (m.active && !auth) { setMsg("Tick the authorization box for an active probe."); return; }
    setMsg("Adding entities…");
    const add = async (type: string, values: string[]) => {
      const ids: number[] = [];
      for (const v of values) { try { ids.push((await host.addEntity(caseId, type, v)).id); } catch (e) { setMsg(`${v}: ${e instanceof Error ? e.message : e}`); } }
      return ids;
    };
    const ipList = lines(ips), dom = lines(domains).map((d) => d.toLowerCase()), org = lines(orgs);
    const ipIds = [...await add("ip", ipList.filter((x) => !x.includes("/"))), ...await add("netblock", ipList.filter((x) => x.includes("/")))];
    const domIds = mode === "enrich" || mode === "probe" || mode === "org" ? [] : await add("domain", dom);
    const orgIds = mode === "footprint" || mode === "discovery" || mode === "org" ? await add("company", org) : [];
    refreshGraph();
    const plan: [string, number[], string][] = [];
    if (mode === "footprint") plan.push(["passive_intel.footprint", domIds, "footprint"]);
    if (mode === "discovery") plan.push(["passive_intel.domain_profile", domIds, "profile"], ["passive_intel.subdomains", domIds, "subdomains"]);
    if (["footprint", "discovery", "org"].includes(mode)) plan.push(["passive_intel.org_netblocks", orgIds, "org netblocks"], ["passive_intel.org_domains", orgIds, "org domains"]);
    if (["footprint", "enrich", "probe"].includes(mode)) plan.push(["passive_intel.ip_enrich", ipIds, "enrich"]);
    if (mode === "probe") plan.push(["passive_intel.probe", ipIds.filter((_, i) => i < ipList.filter((x) => !x.includes("/")).length), "active probe"]);
    const started: { id: number; label: string }[] = [];
    for (const [tid, ids, label] of plan) {
      if (ids.length === 0) continue;
      try { const j = await host.startJob(caseId, tid, ids); started.push({ id: j.id, label: `${label} (${ids.length})` }); }
      catch (e) { setMsg(`${label}: ${e instanceof Error ? e.message : String(e)}`); }
    }
    setJobs((j) => [...started, ...j]);
    if (started.length) setMsg(`${started.length} job(s) started. Results appear on the graph, Assets and Domains pages as they finish.`);
    else if (!msg.includes(":")) setMsg("Nothing to run for this mode: fill in the matching fields.");
  };
  const done = (_j: Job, live: boolean) => { if (live) refreshGraph(); };
  const m = MODES[mode];
  const showDomains = !["enrich", "probe", "org"].includes(mode), showOrgs = ["footprint", "discovery", "org"].includes(mode), showIps = ["footprint", "enrich", "probe"].includes(mode);

  return (
    <div className={ui.page}>
      <div><h1 className="text-xl font-semibold">Recon runner</h1>
        <p className="text-sm text-zinc-400">Start from what the client gave you (a domain, an org name, a few IPs). Passive modes only contact public data sources, never the target.
          Discovered assets are <b>candidates, not scope</b>: confirm ownership with the client before any active test.</p></div>
      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <section className={`${ui.card} space-y-3`}>
          <label className="block text-sm"><span className="text-zinc-400">Mode</span>
            <select className={`${ui.input} w-full`} value={mode} onChange={(e) => { setMode(e.target.value as Mode); setMsg(""); }}>
              {(Object.keys(MODES) as Mode[]).map((k) => <option key={k} value={k}>{MODES[k].label}</option>)}
            </select></label>
          <p className={`text-xs ${m.active ? "text-amber-300" : "text-zinc-500"}`}>{m.help}</p>
          {showDomains && <label className="block text-sm"><span className="text-zinc-400">Domains (one per line)</span>
            <textarea className={`${ui.input} h-24 w-full font-mono`} value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="example.com" /></label>}
          {showOrgs && <label className="block text-sm"><span className="text-zinc-400">Organization names (one per line)</span>
            <textarea className={`${ui.input} h-16 w-full`} value={orgs} onChange={(e) => setOrgs(e.target.value)} placeholder="Example Corporation" /></label>}
          {showIps && <label className="block text-sm"><span className="text-zinc-400">IPs / CIDRs {mode === "footprint" ? "(optional, known IPs)" : ""}</span>
            <textarea className={`${ui.input} h-24 w-full font-mono`} value={ips} onChange={(e) => setIps(e.target.value)} placeholder={"203.0.113.10\n198.51.100.0/24"} /></label>}
          {m.active && <label className="flex items-start gap-2 rounded border border-amber-900 bg-amber-950/30 p-2 text-sm text-amber-200">
            <input type="checkbox" className="mt-1" checked={auth} onChange={(e) => setAuth(e.target.checked)} />
            I have written authorization to actively test these IPs. (The server also refuses IPs outside the case scope.)</label>}
          <div className="flex items-center gap-3"><button className={ui.primary} onClick={run} disabled={caseId === null}>Run</button>
            <span className="text-sm text-zinc-400">{msg}</span></div>
        </section>
        <section className={`${ui.card} space-y-2 text-sm`}>
          <div className="font-medium">Case scope</div>
          <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded bg-zinc-950 p-2 font-mono text-xs text-zinc-300">{currentCase?.scope || "(no scope set: active transforms are not restricted)"}</pre>
          <p className="text-xs text-zinc-500">Edit it from the case menu (top bar) → Case settings & scope.</p>
        </section>
      </div>
      {jobs.map((j) => (
        <section key={j.id} className={ui.card}>
          <div className="mb-2 text-sm font-medium">Job #{j.id} · {j.label}</div>
          <JobLog jobId={j.id} onDone={done} className="max-h-56 rounded bg-zinc-950" />
        </section>
      ))}
    </div>
  );
}

export default definePlugin({ tabs: { ReconTab } });
