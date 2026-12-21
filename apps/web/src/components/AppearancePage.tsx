// Profile → Appearance: colour theme, accent colour and glow. Applied instantly, remembered per browser.
import { useState } from "react";
import { Icon } from "../icons";
import { ACCENTS, applyTheme, loadTheme, THEMES, ThemePrefs } from "../theme";
import { card, page } from "../ui";

export default function AppearancePage() {
  const [p, setP] = useState<ThemePrefs>(loadTheme);
  const set = (patch: Partial<ThemePrefs>) => { const next = { ...p, ...patch }; setP(next); applyTheme(next); };
  return (
    <div className={page}>
      <div><h1 className="text-xl font-semibold">Appearance</h1>
        <p className="text-sm text-zinc-400">Pick a theme and an accent colour. Entity colours in the graph and status colours (red, amber, green) stay the same in every theme.</p></div>
      <section className={card}>
        <h2 className="mb-3 font-medium">Theme</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {THEMES.map((t) => {
            const on = p.theme === t.id;
            return (
              <button key={t.id} onClick={() => set({ theme: t.id })} data-theme={t.id}
                className={`group overflow-hidden rounded-lg border text-left transition ${on ? "border-sky-400 ring-2 ring-sky-500/40" : "border-zinc-700 hover:border-zinc-500"}`}>
                {/* mini preview rendered with the theme's own variables */}
                <div className="flex h-24 bg-zinc-950">
                  <div className="w-10 border-r border-zinc-800 bg-zinc-900 p-1.5 space-y-1.5">
                    <div className="h-1.5 rounded bg-sky-500" /><div className="h-1.5 rounded bg-zinc-700" /><div className="h-1.5 rounded bg-zinc-700" />
                  </div>
                  <div className="flex-1 p-2">
                    <div className="mb-2 h-2 w-1/2 rounded bg-zinc-700" />
                    <div className="flex items-center gap-2"><span className="h-4 w-4 rounded-full bg-sky-500 shadow-[0_0_10px_rgb(var(--glow)/0.7)]" /><span className="h-px w-8 bg-zinc-600" />
                      <span className="h-4 w-4 rounded-full bg-violet-400" /><span className="h-px w-8 bg-zinc-600" /><span className="h-4 w-4 rounded-full bg-emerald-400" /></div>
                    <div className="mt-2 inline-block rounded bg-sky-600 px-2 py-0.5 text-[10px] text-white">Run</div>
                  </div>
                </div>
                <div className="flex items-center gap-2 bg-zinc-900 px-3 py-2">
                  <div><div className="text-sm font-medium text-zinc-100">{t.name}</div><div className="text-xs text-zinc-400">{t.note}</div></div>
                  {on && <Icon name="check" size={16} className="ml-auto text-sky-300" />}
                </div>
              </button>
            );
          })}
        </div>
      </section>
      <section className={card}>
        <h2 className="mb-1 font-medium">Accent colour</h2>
        <p className="mb-3 text-sm text-zinc-500">Buttons, selection, links and highlights. "Theme default" uses the theme's own accent.</p>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => set({ accent: "" })} className={`rounded-full border px-3 py-1 text-xs ${p.accent === "" ? "border-sky-400 text-sky-200" : "border-zinc-700 text-zinc-400 hover:border-zinc-500"}`}>Theme default</button>
          {ACCENTS.map(([id, hex]) => (
            <button key={id} onClick={() => set({ accent: id })} title={id} aria-label={id}
              className={`h-8 w-8 rounded-full ring-offset-2 ring-offset-zinc-900 transition ${p.accent === id ? "ring-2 ring-zinc-100" : "hover:scale-110"}`}
              style={{ backgroundColor: hex, boxShadow: `0 0 12px ${hex}66` }} />
          ))}
        </div>
      </section>
      <section className={card}>
        <label className="flex cursor-pointer items-center gap-3">
          <input type="checkbox" checked={p.glow} onChange={(e) => set({ glow: e.target.checked })} />
          <span><span className="font-medium">Accent glow</span><span className="block text-sm text-zinc-500">A soft coloured light at the top of the app. Turn off for a flat look.</span></span>
        </label>
      </section>
    </div>
  );
}
