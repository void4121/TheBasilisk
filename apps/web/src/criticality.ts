// Asset criticality tag (ADR 0019). How much a compromise of this asset would matter. Shared by the inspector,
// attack-surface page and graph.
import type { Node } from "./api";

export type Criticality = Node["criticality"];

export const CRITICALITIES: { id: Criticality; label: string; tone: string; dot: string; help: string }[] = [
  { id: "", label: "Untagged", tone: "text-zinc-400", dot: "#52525b", help: "Not tagged" },
  { id: "info", label: "Info", tone: "text-sky-300", dot: "#38bdf8", help: "Informational only" },
  { id: "low", label: "Low", tone: "text-emerald-300", dot: "#34d399", help: "Little impact if compromised" },
  { id: "medium", label: "Medium", tone: "text-amber-300", dot: "#fbbf24", help: "Noticeable impact" },
  { id: "high", label: "High", tone: "text-orange-300", dot: "#fb923c", help: "Serious impact (sensitive data, key service)" },
  { id: "critical", label: "Critical", tone: "text-red-300", dot: "#ef4444", help: "Crown jewels: severe impact" },
];

const BY = new Map(CRITICALITIES.map((x) => [x.id ?? "", x]));
export const crit = (c: Criticality | undefined) => BY.get(c ?? "") ?? CRITICALITIES[0];
