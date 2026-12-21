// Themes: a theme sets the neutral palette (+ a default accent); an accent may override it. Stored per browser.
// The palette values live in index.css; this file only switches <html data-theme / data-accent / data-glow>.
export const THEMES = [
  { id: "graphite", name: "Graphite", note: "Neutral dark grey, sky blue", swatch: ["#09090b", "#27272a", "#0ea5e9"] },
  { id: "midnight", name: "Midnight", note: "Deep navy, indigo", swatch: ["#080d1c", "#1f2840", "#6366f1"] },
  { id: "frost", name: "Frost", note: "Soft blue-grey, arctic cyan", swatch: ["#1b1f27", "#2e3440", "#88c0d0"] },
  { id: "ember", name: "Ember", note: "Warm charcoal, orange", swatch: ["#0c0a09", "#292524", "#f97316"] },
  { id: "terminal", name: "Terminal", note: "Green-black, phosphor green", swatch: ["#050b07", "#15261c", "#22c55e"] },
  { id: "violet", name: "Nightshade", note: "Purple-black, magenta", swatch: ["#0c0814", "#241c33", "#c050e8"] },
] as const;
export const ACCENTS = [
  ["sky", "#0ea5e9"], ["indigo", "#6366f1"], ["violet", "#8b5cf6"], ["fuchsia", "#d946ef"], ["rose", "#f43f5e"],
  ["orange", "#f97316"], ["amber", "#f59e0b"], ["emerald", "#10b981"], ["teal", "#14b8a6"], ["cyan", "#06b6d4"],
] as const;

export interface ThemePrefs { theme: string; accent: string; glow: boolean }
const KEY = "osint.ui.theme";
export const THEME_EVENT = "osint:theme";

export function loadTheme(): ThemePrefs {
  try { return { theme: "graphite", accent: "", glow: true, ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<ThemePrefs>) }; }
  catch { return { theme: "graphite", accent: "", glow: true }; }
}

/** Apply (and remember) a theme; components that draw with raw colours (the graph) listen for THEME_EVENT. */
export function applyTheme(p: ThemePrefs, save = true): void {
  const el = document.documentElement;
  el.dataset.theme = THEMES.some((t) => t.id === p.theme) ? p.theme : "graphite";
  if (ACCENTS.some(([a]) => a === p.accent)) el.dataset.accent = p.accent; else delete el.dataset.accent;
  el.dataset.glow = p.glow ? "on" : "off";
  if (save) try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* private mode */ }
  window.dispatchEvent(new Event(THEME_EVENT));
}

/** Current value of a theme CSS variable, e.g. cssVar("--n-800"). */
export const cssVar = (name: string): string => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
