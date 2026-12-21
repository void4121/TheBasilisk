// Subject chronology (ADR 0020): dated facts about the subject and its dossier on one timeline, newest first.
import { useEffect, useState } from "react";
import { api, ChronoEvent } from "../../api";
import { Icon } from "../../icons";
import { card } from "../../ui";

const DOT: Record<string, string> = { attr: "#38bdf8", capture: "#f472b6", evidence: "#a78bfa", note: "#facc15", entity: "#52525b" };

export default function Timeline({ caseId, subjectId, stamp }: { caseId: number; subjectId: number; stamp: string }) {
  const [events, setEvents] = useState<ChronoEvent[] | null>(null);
  useEffect(() => { setEvents(null); api.subjectTimeline(caseId, subjectId).then(setEvents).catch(() => setEvents([])); }, [caseId, subjectId, stamp]);
  if (!events || events.length === 0) return null;
  return (
    <section className={card}>
      <h3 className="mb-3 flex items-center gap-2 font-medium"><Icon name="activity" size={15} />Chronology
        <span className="text-xs font-normal text-zinc-500">({events.length} dated facts)</span></h3>
      <ol className="relative space-y-3 border-l border-zinc-800 pl-4">
        {events.map((e, i) => (
          <li key={i} className="relative">
            <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full" style={{ backgroundColor: DOT[e.kind] ?? "#52525b" }} />
            <div className="font-mono text-xs text-zinc-400">{e.ts}</div>
            <div className="text-sm text-zinc-200">{e.label}</div>
            {e.entity && <div className="text-xs text-zinc-500">{e.entity}{e.detail ? ` · ${e.detail}` : ""}</div>}
          </li>
        ))}
      </ol>
    </section>
  );
}
