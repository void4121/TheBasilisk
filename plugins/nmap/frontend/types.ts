export type Selection = Record<string, string | boolean | number | null>;
export interface Choice { args: string[]; help: string; needs_root?: boolean; intrusive?: boolean }
export interface Option {
  id: string; group: string; kind: "flag" | "choice" | "int" | "ports"; label: string; help?: string;
  default?: string; choices?: Record<string, Choice>; needs_root?: boolean; min?: number; max?: number;
}
export interface Catalog { options: Option[]; presets: Record<string, Selection>; user_presets: Record<string, Selection>; is_root: boolean }
export interface Scan { id: string; time: string; label: string; targets: string[]; args: string[]; job_id: number | null; hosts_up: number; open_ports: number }
export interface HostDiff { ip: string; state: "new" | "gone" | "same"; opened: Record<string, string>; closed: Record<string, string>; changed: Record<string, { from: string; to: string }> }
