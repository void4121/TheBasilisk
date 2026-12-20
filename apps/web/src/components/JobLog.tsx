// Live (SSE) output of one job. Used by JobsPanel and exported to plugin tabs.
import { useEffect, useRef, useState } from "react";
import { Job, JobLine, streamJob } from "../api";

const STREAM_COLOR: Record<JobLine["stream"], string> = {
  info: "text-zinc-500", stdout: "text-zinc-200", stderr: "text-red-300", result: "text-emerald-300",
};

interface Props { jobId: number; onDone?: (job: Job, finishedWhileWatching: boolean) => void; className?: string }

export default function JobLog({ jobId, onDone, className = "" }: Props) {
  const [lines, setLines] = useState<JobLine[]>([]);
  const end = useRef<HTMLDivElement>(null);
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    setLines([]);
    const openedAt = Date.now();
    return streamJob(jobId, (l) => setLines((prev) => [...prev, l]), (job) => {
      // finished_at before we opened the stream = an old job opened from history
      done.current?.(job, !!job.finished_at && Date.parse(job.finished_at) >= openedAt - 2000);
    });
  }, [jobId]);
  useEffect(() => end.current?.scrollIntoView({ block: "nearest" }), [lines]);

  return (
    <pre className={`overflow-auto px-3 py-2 font-mono text-xs leading-5 ${className}`}>
      {lines.map((l) => <div key={l.seq} className={STREAM_COLOR[l.stream]}>{l.text}</div>)}
      <div ref={end} />
    </pre>
  );
}
