// Create a case or edit its name, description and scope.
import { FormEvent, useState } from "react";
import { api, Case, Intake } from "../api";
import { btn, input, primary } from "../ui";
import Modal from "./Modal";

const EMPTY_INTAKE: Intake = { client: "", case_ref: "", purpose: "", legal_basis: "", authorized_by: "", authorized_on: "", retention_until: "", restrictions: "" };

interface Props { existing: Case | null; onClose: () => void; onSaved: (c: Case) => void }

export default function CaseDialog({ existing, onClose, onSaved }: Props) {
  const [name, setName] = useState(existing?.name ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [scope, setScope] = useState(existing?.scope ?? "");
  const [intake, setIntake] = useState<Intake>({ ...EMPTY_INTAKE, ...existing?.intake });
  const [showIntake, setShowIntake] = useState(Object.values(existing?.intake ?? {}).some(Boolean));
  const [error, setError] = useState("");
  const field = (k: keyof Intake, label: string, ph = "", type = "text") => (
    <label className="flex flex-col gap-1"><span className="text-xs text-zinc-400">{label}</span>
      <input type={type} className={input} value={intake[k] ?? ""} placeholder={ph} onChange={(e) => setIntake({ ...intake, [k]: e.target.value })} /></label>);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const body = { name: name.trim(), description, scope, intake };
      onSaved(existing ? await api.updateCase(existing.id, body) : await api.createCase(body));
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
  };

  return (
    <Modal title={existing ? `Case settings: ${existing.name}` : "New case"} onClose={onClose}>
      <form onSubmit={save} className="flex flex-col gap-3 text-sm">
        <label className="flex flex-col gap-1"><span className="text-zinc-400">Name</span>
          <input autoFocus className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. ACME external pentest" /></label>
        <label className="flex flex-col gap-1"><span className="text-zinc-400">Description</span>
          <input className={input} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional" /></label>
        <label className="flex flex-col gap-1"><span className="text-zinc-400">Scope: one domain, IP or CIDR per line</span>
          <textarea className={`${input} h-36 font-mono`} value={scope} onChange={(e) => setScope(e.target.value)} placeholder={"example.com\n203.0.113.0/24"} />
          <span className="text-xs text-zinc-500">Active transforms and scans only run against targets inside this scope. A domain covers its subdomains. Leave empty for no restriction.</span></label>
        <div className="rounded-md border border-zinc-800">
          <button type="button" className="flex w-full items-center justify-between px-3 py-2 text-left text-zinc-300" onClick={() => setShowIntake(!showIntake)}>
            <span>Client &amp; authorization <span className="text-xs text-zinc-500">(printed on the report; for PI / client work)</span></span><span className="text-zinc-500">{showIntake ? "−" : "+"}</span></button>
          {showIntake && <div className="grid grid-cols-2 gap-2 border-t border-zinc-800 p-3">
            {field("client", "Client")}{field("case_ref", "Reference / file no.")}
            <label className="col-span-2 flex flex-col gap-1"><span className="text-xs text-zinc-400">Purpose: what the client wants to know</span>
              <textarea className={`${input} h-16`} value={intake.purpose ?? ""} onChange={(e) => setIntake({ ...intake, purpose: e.target.value })} /></label>
            <div className="col-span-2">{field("legal_basis", "Legal basis / permissible purpose", "e.g. litigation support, FCRA permissible purpose, written consent")}</div>
            {field("authorized_by", "Authorized by")}{field("authorized_on", "Authorized on", "", "date")}
            {field("retention_until", "Keep data until", "", "date")}
            <div className="col-span-2">{field("restrictions", "Restrictions", "e.g. no contact with the subject, public sources only")}</div>
          </div>}
        </div>
        {error && <p className="text-red-400">{error}</p>}
        <div className="mt-2 flex justify-end gap-2">
          <button type="button" className={btn} onClick={onClose}>Cancel</button>
          <button type="submit" className={primary} disabled={!name.trim()}>{existing ? "Save" : "Create case"}</button>
        </div>
      </form>
    </Modal>
  );
}
