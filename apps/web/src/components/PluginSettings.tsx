// Settings form for one plugin. Secrets are write-only: the API only says whether one is set.
import { FormEvent, useEffect, useState } from "react";
import { api, PluginSetting, SettingValue } from "../api";
import { btn, input, primary } from "../ui";

export default function PluginSettings({ pluginId }: { pluginId: string }) {
  const [specs, setSpecs] = useState<PluginSetting[]>([]);
  const [draft, setDraft] = useState<Record<string, SettingValue>>({});
  const [msg, setMsg] = useState("");

  useEffect(() => { api.pluginSettings(pluginId).then(setSpecs).catch((e: unknown) => setMsg(String(e))); }, [pluginId]);

  const save = async (values: Record<string, SettingValue>) => {
    try { setSpecs(await api.savePluginSettings(pluginId, values)); setDraft({}); setMsg("Saved"); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); save(draft); };
  const set = (key: string, v: SettingValue) => setDraft((d) => ({ ...d, [key]: v }));

  return (
    <form onSubmit={submit} className="mt-3 space-y-2 border-t border-zinc-800 pt-3">
      {specs.map((s) => {
        const value = s.key in draft ? draft[s.key] : s.value;
        return (
          <label key={s.key} className="flex flex-col gap-1 text-sm">
            <span>{s.label} {s.type === "secret" && <span className={`text-xs ${s.is_set ? "text-emerald-400" : "text-zinc-500"}`}>{s.is_set ? "(set)" : "(not set)"}</span>}</span>
            {s.type === "bool" ? (
              <input type="checkbox" checked={value === true} onChange={(e) => set(s.key, e.target.checked)} />
            ) : s.type === "choice" ? (
              <select className={input} value={String(value ?? "")} onChange={(e) => set(s.key, e.target.value)}>{s.choices?.map((c) => <option key={c}>{c}</option>)}</select>
            ) : (
              <div className="flex gap-2">
                <input className={`${input} flex-1`} type={s.type === "secret" ? "password" : s.type === "int" ? "number" : "text"} autoComplete="off"
                  placeholder={s.type === "secret" ? (s.is_set ? "•••••• (type to replace)" : "paste key") : ""}
                  value={s.type === "secret" ? String(draft[s.key] ?? "") : String(value ?? "")}
                  onChange={(e) => set(s.key, s.type === "int" ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value)} />
                {s.type === "secret" && s.is_set && <button type="button" className={btn} onClick={() => save({ [s.key]: null })}>Remove</button>}
              </div>
            )}
            {s.help && <span className="text-xs text-zinc-500">{s.help}</span>}
          </label>
        );
      })}
      <div className="flex items-center gap-2"><button className={primary} type="submit" disabled={Object.keys(draft).length === 0}>Save settings</button><span className="text-sm text-zinc-400">{msg}</span></div>
    </form>
  );
}
