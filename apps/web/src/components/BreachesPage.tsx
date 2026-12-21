// Breaches & leaks (ADR 0018): every `breach` entity of the case (Have I Been Pwned breaches, ransomware /
// extortion claims from public trackers) with what it affects, plus the ransomware groups and a tracker launcher.
import { useState } from "react";
import { api, Case, Confidence, Edge, Node } from "../api";
import { CONFIDENCES, confTone } from "../confidence";
import { Icon } from "../icons";
import { TRACKERS } from "../searchLinks";
import { btn, card, input, page, primary } from "../ui";

interface Props {
  c: Case; nodes: Node[]; edges: Edge[]; reload: () => void; say: (m: string) => void; onShow: (id: number) => void;
  run: (tid: string, ids: number[]) => void; has: (tid: string) => boolean;
}
type A = Record<string, unknown>;
const str = (v: unknown) => (v === undefined || v === null ? "" : String(v));

export default function BreachesPage({ c, nodes, edges, reload, say, onShow, run, has }: Props) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const breaches = nodes.filter((n) => n.type === "breach");
  const actors = nodes.filter((n) => n.type === "threat_actor");
  const orgs = nodes.filter((n) => n.type === "domain" || n.type === "company");
  const domains = nodes.filter((n) => n.type === "domain");
  const claims = breaches.filter((b) => (b.attrs as A).kind === "ransomware claim");
  const [term, setTerm] = useState(orgs.find((n) => n.type === "company")?.value ?? domains[0]?.value.split(".")[0] ?? "");
  const [copied, setCopied] = useState("");
  const rate = (e: Edge, confidence: Confidence) => api.rateEdge(c.id, e.id, { confidence }).then(reload).catch((x) => say(String(x)));

  return (
    <div className={page}>
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-zinc-800 text-zinc-300"><Icon name="lock" size={20} /></span>
        <div><h1 className="text-xl font-semibold">Breaches &amp; leaks</h1>
          <p className="text-sm text-zinc-400">Known breaches of a service (Have I Been Pwned) and ransomware / extortion claims recorded by public trackers.
            Only tracker metadata is stored: never leak-site addresses or leaked data.</p></div>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className={card}>
          <div className="mb-1 font-medium">Check this case</div>
          <p className="mb-3 text-sm text-zinc-400">{orgs.length} domain(s) / organization(s) in the case.</p>
          <div className="flex flex-wrap gap-2">
            {has("breach_intel.ransomware_claims") && <button className={primary} disabled={!orgs.length} onClick={() => run("breach_intel.ransomware_claims", orgs.map((n) => n.id))}>
              <Icon name="search" size={14} />Ransomware claims (all)</button>}
            {has("passive_intel.hibp_domain") && <button className={btn} disabled={!domains.length} onClick={() => run("passive_intel.hibp_domain", domains.map((n) => n.id))}>
              Site breaches on HIBP ({domains.length})</button>}
            {has("breach_intel.group_profile") && actors.length > 0 && <button className={btn} onClick={() => run("breach_intel.group_profile", actors.map((n) => n.id))}>Profile {actors.length} group(s)</button>}
          </div>
          <p className="mt-3 text-xs text-zinc-500">Results appear here when the jobs finish. Emails → breaches: People OSINT (needs an HIBP key).</p>
        </div>
        <div className={card}>
          <div className="mb-1 font-medium">Search the trackers yourself</div>
          <p className="mb-2 text-xs text-zinc-500">Opens the site and copies the search word, so you can paste it into the site's search box.</p>
          <input className={`${input} mb-2 w-full`} value={term} onChange={(e) => setTerm(e.target.value)} placeholder="organization name" />
          <div className="flex max-h-48 flex-wrap gap-1.5 overflow-auto">
            {TRACKERS.map((t) => <a key={t.url} href={t.url} target="_blank" rel="noreferrer noopener" title={t.note ?? t.url}
              onClick={() => { void navigator.clipboard?.writeText(term); setCopied(t.url); }}
              className="rounded-full border border-zinc-700 px-2.5 py-0.5 text-xs text-zinc-300 hover:border-zinc-500 hover:text-zinc-100">
              {copied === t.url ? "✓ " : ""}{t.name}</a>)}
          </div>
        </div>
      </div>

      <section className={card}>
        <h2 className="mb-3 font-medium">Breaches &amp; claims <span className="text-sm font-normal text-zinc-500">{breaches.length} · {claims.length} ransomware claim(s)</span></h2>
        {breaches.length === 0 && <p className="text-sm text-zinc-500">None yet.</p>}
        <div className="divide-y divide-zinc-800">
          {breaches.map((b) => {
            const a = b.attrs as A;
            const isClaim = a.kind === "ransomware claim";
            const into = edges.filter((e) => e.target === b.id && byId.has(e.source));
            const urls = Array.isArray(a.tracker_urls) ? (a.tracker_urls as string[]) : [];
            return (
              <div key={b.id} className="py-3">
                <div className="flex items-start gap-2">
                  <span className={`mt-0.5 rounded px-1.5 text-[10px] font-medium uppercase ${isClaim ? "bg-red-950 text-red-300" : "bg-amber-950 text-amber-300"}`}>{isClaim ? "ransomware" : "breach"}</span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{b.label || b.value}</div>
                    <div className="text-xs text-zinc-500">
                      {isClaim ? [str(a.group) && `group ${str(a.group)}`, str(a.discovered) && `posted ${str(a.discovered)}`, str(a.attack_date) && `attack ${str(a.attack_date)}`,
                        str(a.country), str(a.sector), Array.isArray(a.sources) && `via ${(a.sources as string[]).join(", ")}`].filter(Boolean).join(" · ")
                        : [str(a.date) && `breached ${str(a.date)}`, a.pwn_count ? `${Number(a.pwn_count).toLocaleString()} accounts` : "",
                          Array.isArray(a.data) && (a.data as string[]).slice(0, 6).join(", ")].filter(Boolean).join(" · ")}
                    </div>
                    {isClaim && a.match === "name" && <div className="mt-0.5 text-xs text-amber-400">Weak match: the name only appears inside a longer post title. Check it on the tracker before relying on it.</div>}
                    {isClaim && a.match === "exact" && <div className="mt-0.5 text-xs text-sky-400">Exact name match: make sure it is the same organization (country, sector, website) before rating it confirmed.</div>}
                    {isClaim && a.match === "domain" && <div className="mt-0.5 text-xs text-emerald-400">The post names the domain.</div>}
                    {urls.length > 0 && <div className="mt-1 flex flex-wrap gap-3 text-xs">{urls.map((u) => <a key={u} href={u} target="_blank" rel="noreferrer noopener" className="text-sky-400 hover:underline">{new URL(u).hostname} ↗</a>)}</div>}
                  </div>
                  <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" title="Show in graph" onClick={() => onShow(b.id)}><Icon name="share" size={13} /></button>
                </div>
                {into.map((e) => (
                  <div key={e.id} className="ml-14 mt-1.5 flex items-center gap-2 text-xs">
                    <span className="truncate text-zinc-400">{byId.get(e.source)?.value} <span className="text-zinc-600">{e.type}</span></span>
                    <select className={`${input} ml-auto py-0.5 text-xs ${confTone(e.confidence)}`} value={e.confidence ?? ""} onChange={(x) => void rate(e, x.target.value as Confidence)}>
                      {CONFIDENCES.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}</select>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      </section>

      {actors.length > 0 && <section className={card}>
        <h2 className="mb-3 font-medium">Ransomware / extortion groups <span className="text-sm font-normal text-zinc-500">{actors.length}</span></h2>
        <div className="grid gap-3 md:grid-cols-2">
          {actors.map((t) => {
            const a = t.attrs as A;
            const refs = Array.isArray(a.references) ? (a.references as string[]) : [];
            const victims = edges.filter((e) => e.target === t.id).length;
            return (
              <div key={t.id} className="rounded-md border border-zinc-800 p-3 text-sm">
                <div className="flex items-center gap-2"><span className="font-mono font-medium">{t.value}</span>
                  {a.raas === true && <span className="rounded bg-zinc-800 px-1.5 text-[10px] uppercase text-zinc-400">RaaS</span>}
                  <span className="ml-auto text-xs text-zinc-500">{victims} claim(s) in case</span></div>
                {str(a.first_seen) && <div className="text-xs text-zinc-500">first seen {str(a.first_seen)}{str(a.also_known_as) ? ` · aka ${str(a.also_known_as)}` : ""}</div>}
                {str(a.description) && <p className="mt-1 line-clamp-4 text-xs text-zinc-400">{str(a.description)}</p>}
                <div className="mt-1 flex flex-wrap gap-3 text-xs">
                  {str(a.ransomware_live) && <a className="text-sky-400 hover:underline" href={str(a.ransomware_live)} target="_blank" rel="noreferrer noopener">ransomware.live ↗</a>}
                  {refs.slice(0, 4).map((r) => <a key={r} className="text-sky-400 hover:underline" href={r} target="_blank" rel="noreferrer noopener">{new URL(r).hostname} ↗</a>)}
                </div>
              </div>
            );
          })}
        </div>
      </section>}
    </div>
  );
}
