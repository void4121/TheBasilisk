// Subjects (ADR 0018): the people / organizations a case is about. Pick one to see its dossier, run the search
// launcher, add what you find by hand and capture pages as evidence.
import { FormEvent, useEffect, useMemo, useState } from "react";
import { api, Case, Dossier as DossierData, Edge, Node } from "../../api";
import { entityStyle } from "../../entityTypes";
import { Icon } from "../../icons";
import { launchers } from "../../searchLinks";
import { btn, card, input, page, primary } from "../../ui";
import AddFinding from "./AddFinding";
import Dossier from "./Dossier";
import Launcher from "./Launcher";
import Timeline from "./Timeline";

interface Props {
  c: Case; nodes: Node[]; edges: Edge[]; reload: () => void; say: (m: string) => void;
  focusId: number | null; setFocusId: (id: number | null) => void; onShow: (id: number) => void;
}

export default function SubjectsPage({ c, nodes, edges, reload, say, focusId, setFocusId, onShow }: Props) {
  const subjects = nodes.filter((n) => n.subject);
  const current = nodes.find((n) => n.id === focusId) ?? subjects[0] ?? null;
  const [data, setData] = useState<DossierData | null>(null);
  const [depth, setDepth] = useState(2);
  const [showRuledOut, setShowRuledOut] = useState(false);
  const [launchFor, setLaunchFor] = useState<{ type: string; value: string } | null>(null);
  const [opened, setOpened] = useState<Set<string>>(new Set());
  const stamp = `${nodes.length}:${edges.length}:${edges.map((e) => e.confidence).join("")}`;

  useEffect(() => {
    if (!current) { setData(null); return; }
    api.dossier(c.id, current.id, depth, showRuledOut).then(setData).catch((e) => say(String(e)));
  }, [c.id, current?.id, depth, showRuledOut, stamp]);
  useEffect(() => { setLaunchFor(null); setOpened(new Set()); }, [current?.id]);

  const context = useMemo(() => (data?.sections ?? []).filter((s) => s.key === "orgs" || s.key === "places")
    .flatMap((s) => s.items.filter((i) => i.via.confidence !== "possible").map((i) => i.entity.label || i.entity.value)), [data]);
  const target = launchFor ?? (current ? { type: current.type, value: current.value } : null);

  return (
    <div className={`${page} max-w-7xl`}>
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-zinc-800 text-zinc-300"><Icon name="user" size={20} /></span>
        <div className="flex-1"><h1 className="text-xl font-semibold">Subjects</h1>
          <p className="text-sm text-zinc-400">The people and organizations “{c.name}” is about. A dossier collects everything linked to a subject;
            rate each link (confirmed / likely / possible / ruled out) so namesakes stay out of the report.</p></div>
      </div>
      <div className="grid gap-5 lg:grid-cols-[220px_1fr_340px]">
        <aside className="space-y-3">
          <div className="space-y-1">
            {subjects.map((s) => <SubjectButton key={s.id} n={s} active={current?.id === s.id} onClick={() => setFocusId(s.id)} />)}
            {current && !current.subject && <SubjectButton n={current} active onClick={() => undefined} />}
            {subjects.length === 0 && <p className="text-xs text-zinc-500">No subjects yet. Add one below, or right-click a person in the graph → Mark as subject.</p>}
          </div>
          <NewSubject caseId={c.id} onAdded={(id) => { reload(); setFocusId(id); }} say={say} />
        </aside>
        <main className="min-w-0 space-y-4">
          {current ? <>
            <div className={`${card} flex flex-wrap items-center gap-3`}>
              <div className="min-w-0 flex-1">
                <div className="text-xs text-zinc-500">{entityStyle(current.type).label}{current.subject ? " · subject" : ""}</div>
                <div className="truncate text-lg font-semibold">{current.label || current.value}</div>
              </div>
              {!current.subject && <button className={primary} onClick={() => api.editEntity(c.id, current.id, { subject: true }).then(reload).catch((e) => say(String(e)))}>Mark as subject</button>}
              <label className="flex items-center gap-1.5 text-xs text-zinc-400">depth
                <select className={`${input} py-0.5 text-xs`} value={depth} onChange={(e) => setDepth(Number(e.target.value))}>
                  {[1, 2, 3].map((d) => <option key={d} value={d}>{d} link{d > 1 ? "s" : ""} away</option>)}</select></label>
              <label className="flex items-center gap-1.5 text-xs text-zinc-400"><input type="checkbox" checked={showRuledOut} onChange={(e) => setShowRuledOut(e.target.checked)} />show ruled out</label>
              <button className={btn} onClick={() => onShow(current.id)}><Icon name="share" size={14} />Graph</button>
            </div>
            {data && <Dossier caseId={c.id} data={data} onChanged={reload} say={say} onShow={onShow} onLaunch={(type, value) => setLaunchFor({ type, value })} />}
            <Timeline caseId={c.id} subjectId={current.id} stamp={stamp} />
          </> : <div className={`${card} text-sm text-zinc-400`}>Pick or add a subject.</div>}
        </main>
        {current && <aside className="space-y-4">
          <section className={card}>
            <h3 className="mb-2 font-medium">Add a finding</h3>
            <AddFinding caseId={c.id} subject={current} onDone={reload} say={say} />
          </section>
          {target && <section className={card}>
            <div className="mb-2 flex items-center gap-2"><h3 className="flex-1 font-medium">Search launcher</h3>
              {launchFor && <button className="text-xs text-zinc-500 hover:text-zinc-200" onClick={() => setLaunchFor(null)}>back to subject</button>}</div>
            <p className="mb-3 truncate text-xs text-zinc-500">for <span className="font-mono text-zinc-300">{target.value}</span>. Opens in your browser; add what you find above.</p>
            <Launcher groups={launchers(target.type, target.value, target.type === "person" ? context : [])} opened={opened}
              onOpen={(u) => setOpened(new Set([...opened, u]))} />
          </section>}
        </aside>}
      </div>
    </div>
  );
}

function SubjectButton({ n, active, onClick }: { n: Node; active: boolean; onClick: () => void }) {
  const st = entityStyle(n.type);
  return (
    <button onClick={onClick} className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm ${active ? "bg-zinc-800 text-zinc-100" : "text-zinc-300 hover:bg-zinc-900"}`}>
      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: st.color }}><Icon name={st.icon} size={11} /></span>
      <span className="truncate">{n.label || n.value}</span>{!n.subject && <span className="ml-auto text-[10px] text-zinc-500">not a subject</span>}
    </button>
  );
}

function NewSubject({ caseId, onAdded, say }: { caseId: number; onAdded: (id: number) => void; say: (m: string) => void }) {
  const [type, setType] = useState("person");
  const [value, setValue] = useState("");
  const add = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const n = await api.addEntity(caseId, type, value.trim());
      await api.editEntity(caseId, n.id, { subject: true });
      setValue(""); onAdded(n.id);
    } catch (err) { say(err instanceof Error ? err.message : String(err)); }
  };
  return (
    <form onSubmit={add} className="space-y-1.5 border-t border-zinc-800 pt-3">
      <div className="text-xs text-zinc-500">New subject</div>
      <select className={`${input} w-full`} value={type} onChange={(e) => setType(e.target.value)}>
        {["person", "company", "username", "email", "phone"].map((t) => <option key={t} value={t}>{entityStyle(t).label}</option>)}</select>
      <input className={`${input} w-full`} placeholder={type === "person" ? "Full name" : entityStyle(type).example} value={value} onChange={(e) => setValue(e.target.value)} />
      <button className={`${btn} w-full justify-center`} disabled={!value.trim()}><Icon name="plus" size={14} />Add subject</button>
    </form>
  );
}
