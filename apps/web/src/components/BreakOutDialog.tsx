// "Break out": put a node and everything hanging off it into its own graph of the case (ADR 0016).
import { useState } from "react";
import { api, CaseGraph, Node } from "../api";
import { input, primary, btn } from "../ui";
import Modal from "./Modal";

interface Props {
  caseId: number;
  source: CaseGraph;
  roots: Node[];
  onClose: () => void;
  onDone: (g: CaseGraph, moved: number) => void;
  say: (msg: string) => void;
}

export default function BreakOutDialog({ caseId, source, roots, onClose, onDone, say }: Props) {
  const [name, setName] = useState(roots.length === 1 ? roots[0].label || roots[0].value : `${roots.length} entities`);
  const [move, setMove] = useState(true);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { const r = await api.breakOut(caseId, source.id, roots.map((n) => n.id), name.trim().slice(0, 100), move); onDone(r.graph, r.moved); }
    catch (e) { say(e instanceof Error ? e.message : String(e)); setBusy(false); }
  };
  return (
    <Modal title="Break out into a new graph" onClose={onClose}>
      <div className="space-y-4 text-sm">
        <p className="text-zinc-400">
          The new graph gets {roots.length === 1 ? <b className="font-mono text-zinc-200">{roots[0].value}</b> : <b>{roots.length} entities</b>} and
          everything linked below {roots.length === 1 ? "it" : "them"} in <b>{source.name}</b>. Transforms you run there add their results to that graph.
        </p>
        <label className="block"><span className="mb-1 block text-xs text-zinc-500">Graph name</span>
          <input autoFocus className={`${input} w-full`} value={name} maxLength={100} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && name.trim()) void go(); }} /></label>
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-0.5" checked={move} onChange={(e) => setMove(e.target.checked)} />
          <span><span className="text-zinc-200">Move the branch out of {source.name}</span>
            <span className="block text-xs text-zinc-500">{roots.length === 1 ? "The node stays" : "The nodes stay"} in both graphs as the link between them. Anything also linked from elsewhere in {source.name} stays there too. Unticked: copy only.</span></span>
        </label>
        <div className="flex justify-end gap-2"><button className={btn} onClick={onClose}>Cancel</button>
          <button className={primary} disabled={!name.trim() || busy} onClick={() => void go()}>Break out</button></div>
      </div>
    </Modal>
  );
}
