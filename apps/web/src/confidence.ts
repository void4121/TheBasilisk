// How sure the analyst is of a link (ADR 0018). Shared by the inspector, dossier and breaches pages.
import type { Confidence } from "./api";

export const CONFIDENCES: { id: Confidence; label: string; tone: string; help: string }[] = [
  { id: "", label: "Not rated", tone: "text-zinc-400", help: "Found by a tool or added, not checked yet" },
  { id: "confirmed", label: "Confirmed", tone: "text-emerald-400", help: "Verified: two independent sources, or the subject's own statement" },
  { id: "likely", label: "Likely", tone: "text-sky-400", help: "Strong indicators (same photo, same unusual handle)" },
  { id: "possible", label: "Possible", tone: "text-amber-400", help: "Plausible but unverified (common name, one weak source)" },
  { id: "ruled_out", label: "Ruled out", tone: "text-red-400", help: "Checked: not this subject (e.g. a namesake). Hidden from the dossier" },
];

export const confLabel = (c: Confidence | undefined) => CONFIDENCES.find((x) => x.id === (c ?? ""))?.label ?? "Not rated";
export const confTone = (c: Confidence | undefined) => CONFIDENCES.find((x) => x.id === (c ?? ""))?.tone ?? "text-zinc-400";
