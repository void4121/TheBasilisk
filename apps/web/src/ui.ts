// Shared Tailwind class strings (also re-exported to plugin tabs via @osint/plugin-ui).
export const btn = "inline-flex items-center gap-1.5 rounded-md border border-zinc-700/70 bg-zinc-800/80 px-3 py-1.5 text-sm text-zinc-200 hover:bg-zinc-700 hover:border-zinc-600 disabled:opacity-40 disabled:pointer-events-none";
export const primary = "inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-40 disabled:pointer-events-none";
export const input = "rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none placeholder:text-zinc-600 focus:border-sky-500 focus:ring-1 focus:ring-sky-500/40";
export const card = "rounded-lg border border-zinc-800 bg-zinc-900/70 p-4";
export const danger = "inline-flex items-center gap-1.5 rounded-md bg-red-900/60 px-3 py-1.5 text-sm text-red-200 hover:bg-red-800 disabled:opacity-40";
/** Borderless button for toolbars and menus. */
export const ghost = "inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm text-zinc-300 hover:bg-zinc-800 hover:text-zinc-100 disabled:opacity-40 disabled:pointer-events-none";
/** Square icon-only button. */
export const iconBtn = "inline-flex h-8 w-8 items-center justify-center rounded-md text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100 disabled:opacity-40 disabled:pointer-events-none";
/** Small uppercase heading inside panels. */
export const sectionTitle = "text-[11px] font-semibold uppercase tracking-wider text-zinc-500";
/** Page wrapper for full-page views (plugin tabs may use it too). */
export const page = "mx-auto w-full max-w-6xl space-y-5 p-6";
