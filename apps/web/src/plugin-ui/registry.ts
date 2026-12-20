// Finds plugins/<id>/frontend/index.tsx at build time; each is loaded only when its tab is opened.
import type { PluginFrontend } from "./sdk";

type Loader = () => Promise<{ default: PluginFrontend }>;
const modules = import.meta.glob<{ default: PluginFrontend }>("../../../../plugins/*/frontend/index.tsx");

export const FRONTEND_LOADERS: Record<string, Loader> = Object.fromEntries(
  Object.entries(modules).map(([path, load]) => [path.split("/").at(-3) ?? path, load]),
);
