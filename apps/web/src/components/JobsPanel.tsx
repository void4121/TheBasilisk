// Bottom dock: job history for the current case + live output of the focused job. Collapsible.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, isFinal, Job, JobStatus } from "../api";
import { Icon } from "../icons";
import JobLog from "./JobLog";

interface Props {
  caseId: number;
  focusId: number | null;
  onFocus: (jobId: number) => void;
  onFinished: (job: Job) => void;
  open: boolean;
  setOpen: (o: boolean) => void;
  onRunning: (n: number) => void;
}

export const STATUS_COLOR: Record<JobStatus, string> = {
  queued: "text-zinc-400", running: "text-sky-400", succeeded: "text-emerald-400", failed: "text-red-400", cancelled: "text-amber-400",
};
const DOT: Record<JobStatus, string> = { queued: "bg-zinc-500", running: "bg-sky-400 animate-pulse", succeeded: "bg-emerald-500", failed: "bg-red-500", cancelled: "bg-amber-500" };

const ago = (iso: string) => {
  const s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
  return s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)}m ago` : s < 86400 ? `${Math.floor(s / 3600)}h ago` : new Date(iso).toLocaleDateString();
};

export default function JobsPanel({ caseId, focusId, onFocus, onFinished, open, setOpen, onRunning }: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const finished = useRef(onFinished);
  finished.current = onFinished;
  const running = jobs.filter((j) => !isFinal(j.status)).length;

  const reload = useCallback(() => { api.jobs(caseId).then(setJobs).catch(() => undefined); }, [caseId]);
  useEffect(reload, [reload, focusId]);
  useEffect(() => { onRunning(running); if (!running) return; const t = setInterval(reload, 4000); return () => clearInterval(t); }, [running, reload]);

  const done = useCallback((job: Job, live: boolean) => {
    setJobs((prev) => (prev.some((j) => j.id === job.id) ? prev.map((j) => (j.id === job.id ? job : j)) : [job, ...prev]));
    if (live) finished.current(job);
  }, []);

  const focused = jobs.find((j) => j.id === focusId);
  const cancel = () => { if (focusId !== null) api.cancelJob(focusId).then(reload).catch(() => undefined); };

  return (
    <section className="flex h-full min-h-0 flex-col border-t border-zinc-800 bg-zinc-950">
      <button onClick={() => setOpen(!open)} className="flex h-8 shrink-0 items-center gap-2 border-b border-zinc-800/70 px-3 text-xs text-zinc-400 hover:text-zinc-200">
        <Icon name={open ? "down" : "up"} size={14} />
        <span className="font-semibold uppercase tracking-wider">Jobs</span>
        <span className="text-zinc-600">{jobs.length}</span>
        {running > 0 && <span className="rounded-full bg-sky-500/15 px-2 text-sky-300">{running} running</span>}
        {!open && focused && <span className="ml-2 truncate font-mono text-zinc-500">#{focused.id} {focused.target} · <span className={STATUS_COLOR[focused.status]}>{focused.status}</span></span>}
      </button>
      {open && (
        <div className="flex min-h-0 flex-1">
          <ul className="w-80 shrink-0 overflow-auto border-r border-zinc-800 py-1 text-sm">
            {jobs.length === 0 && <li className="px-3 py-2 text-zinc-600">No jobs yet. Select an entity and run a transform.</li>}
            {jobs.map((j) => (
              <li key={j.id}>
                <button onClick={() => onFocus(j.id)} className={`flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-zinc-900 ${j.id === focusId ? "bg-zinc-900" : ""}`}>
                  <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[j.status]}`} title={j.status} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-mono text-xs text-zinc-200">{"auto" in j.params && <span className="mr-1 rounded bg-sky-950 px-1 text-[10px] text-sky-300" title="Started by an automation rule">auto</span>}{j.target}</span>
                    <span className="text-[11px] text-zinc-500">#{j.id} · <span className={STATUS_COLOR[j.status]}>{j.status}</span> · {ago(j.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div className="flex min-w-0 flex-1 flex-col">
            <div className="flex h-8 shrink-0 items-center gap-2 border-b border-zinc-800 px-3 text-xs">
              {focused ? <><span className="font-mono text-zinc-300">#{focused.id} {focused.target}</span><span className={STATUS_COLOR[focused.status]}>{focused.status}</span>
                {focused.error && <span className="truncate text-red-400" title={focused.error}>{focused.error}</span>}</> : <span className="text-zinc-500">Select a job to see its output.</span>}
              {focused && !isFinal(focused.status) && (
                <button onClick={cancel} className="ml-auto rounded-md bg-zinc-800 px-2 py-0.5 text-red-300 hover:bg-zinc-700">Cancel</button>
              )}
            </div>
            {focusId !== null && <JobLog key={focusId} jobId={focusId} onDone={done} className="min-h-0 flex-1" />}
          </div>
        </div>
      )}
    </section>
  );
}
