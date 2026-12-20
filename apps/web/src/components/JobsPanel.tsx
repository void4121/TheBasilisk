// Job history for the current case + live output of the focused job.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, isFinal, Job, JobStatus } from "../api";
import JobLog from "./JobLog";

interface Props {
  caseId: number;
  focusId: number | null;
  onFocus: (jobId: number) => void;
  onFinished: (job: Job) => void;
}

export const STATUS_COLOR: Record<JobStatus, string> = {
  queued: "text-zinc-400", running: "text-sky-400", succeeded: "text-emerald-400", failed: "text-red-400", cancelled: "text-amber-400",
};

export default function JobsPanel({ caseId, focusId, onFocus, onFinished }: Props) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const finished = useRef(onFinished);
  finished.current = onFinished;

  const reload = useCallback(() => { api.jobs(caseId).then(setJobs).catch(() => undefined); }, [caseId]);
  useEffect(reload, [reload, focusId]);

  const done = useCallback((job: Job, live: boolean) => {
    setJobs((prev) => (prev.some((j) => j.id === job.id) ? prev.map((j) => (j.id === job.id ? job : j)) : [job, ...prev]));
    if (live) finished.current(job);
  }, []);

  const focused = jobs.find((j) => j.id === focusId);
  const cancel = () => { if (focusId !== null) api.cancelJob(focusId).catch(() => undefined); };

  return (
    <section className="flex h-56 border-t border-zinc-800 bg-zinc-950">
      <ul className="w-72 overflow-auto border-r border-zinc-800 text-sm">
        <li className="px-3 py-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Jobs</li>
        {jobs.length === 0 && <li className="px-3 text-zinc-600">No jobs yet. Run a transform.</li>}
        {jobs.map((j) => (
          <li key={j.id}>
            <button onClick={() => onFocus(j.id)} className={`w-full px-3 py-1 text-left hover:bg-zinc-800 ${j.id === focusId ? "bg-zinc-800" : ""}`}>
              <span className="text-zinc-500">#{j.id}</span> <span className="font-mono">{j.target}</span>
              <span className={`ml-2 text-xs ${STATUS_COLOR[j.status]}`}>{j.status}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b border-zinc-800 px-3 py-1.5 text-sm">
          {focused ? <><span className="font-mono">#{focused.id} {focused.target}</span><span className={STATUS_COLOR[focused.status]}>{focused.status}</span>
            {focused.error && <span className="truncate text-red-400">{focused.error}</span>}</> : <span className="text-zinc-500">Select a job to see its output.</span>}
          {focused && !isFinal(focused.status) && (
            <button onClick={cancel} className="ml-auto rounded-md bg-zinc-800 px-2 py-0.5 text-xs text-red-300 hover:bg-zinc-700">Cancel</button>
          )}
        </div>
        {focusId !== null && <JobLog key={focusId} jobId={focusId} onDone={done} className="flex-1" />}
      </div>
    </section>
  );
}
