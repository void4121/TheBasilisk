// "Add a finding": something found by hand (search launcher, a site without an API) becomes an entity linked to
// the subject, with a rating and a reason; web pages can be captured as evidence in the same step.
import { FormEvent, useState } from "react";
import { api, Confidence, Node } from "../../api";
import { CONFIDENCES } from "../../confidence";
import { detectType, ENTITY_CATALOG } from "../../entityTypes";
import { btn, input, primary } from "../../ui";

const LINKS = ["uses", "has_email", "has_phone", "has_account", "lives_at", "lived_at", "works_at", "worked_at", "relative_of", "associate_of", "alias_of", "mentioned_in", "related_to"];

export default function AddFinding({ caseId, subject, onDone, say }: { caseId: number; subject: Node; onDone: () => void; say: (m: string) => void }) {
  const [value, setValue] = useState("");
  const [type, setType] = useState("");
  const [link, setLink] = useState("related_to");
  const [conf, setConf] = useState<Confidence>("possible");
  const [note, setNote] = useState("");
  const [capture, setCapture] = useState(true);
  const [busy, setBusy] = useState(false);
  const t = type || detectType(value);
  const isUrl = /^https?:\/\//i.test(value.trim());
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const n = await api.addEntity(caseId, t, value.trim());
      await api.addEdge(caseId, subject.id, n.id, link, conf, note.trim());
      if (isUrl && capture) {
        say("Saved. Capturing the page…");
        const files = await api.capture(caseId, value.trim(), n.id, note.trim());
        const warn = (files[files.length - 1]?.meta as { warnings?: string[] } | undefined)?.warnings ?? [];
        say(`Captured ${files.length} file(s)${warn.length ? `: ${warn.join("; ")}` : ""}`);
      } else say("Finding added");
      setValue(""); setNote(""); setType(""); onDone();
    } catch (err) { say(err instanceof Error ? err.message : String(err)); }
    setBusy(false);
  };
  return (
    <form onSubmit={submit} className="space-y-2 text-sm">
      <input className={`${input} w-full`} placeholder="Paste a URL, username, email, phone, address, name…" value={value} onChange={(e) => setValue(e.target.value)} />
      <div className="grid grid-cols-2 gap-2">
        <select className={input} value={t} onChange={(e) => setType(e.target.value)} title="entity type (guessed from the value)">
          {ENTITY_CATALOG.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</select>
        <select className={input} value={link} onChange={(e) => setLink(e.target.value)} title="how it relates to the subject">
          {LINKS.map((l) => <option key={l}>{l}</option>)}</select>
        <select className={input} value={conf} onChange={(e) => setConf(e.target.value as Confidence)}>
          {CONFIDENCES.filter((c) => c.id !== "ruled_out").map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}</select>
        <input className={input} placeholder="why / where found" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      {isUrl && <label className="flex items-center gap-2 text-xs text-zinc-400"><input type="checkbox" checked={capture} onChange={(e) => setCapture(e.target.checked)} />
        Capture the page as evidence (HTML + screenshot + SHA-256 manifest)</label>}
      <div className="flex justify-end gap-2">
        {value && <button type="button" className={btn} onClick={() => setValue("")}>Clear</button>}
        <button className={primary} disabled={busy || !value.trim()}>{busy ? "Saving…" : "Add to dossier"}</button>
      </div>
    </form>
  );
}
