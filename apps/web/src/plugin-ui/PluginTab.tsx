// Renders one plugin tab. Load errors and render crashes are contained here (golden rule 4).
import { Component, ComponentType, ErrorInfo, ReactNode, useEffect, useState } from "react";
import { FRONTEND_LOADERS } from "./registry";
import type { TabProps } from "./sdk";

class Boundary extends Component<{ children: ReactNode }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(e: unknown) { return { error: e instanceof Error ? e.message : String(e) }; }
  componentDidCatch(e: unknown, info: ErrorInfo) { console.error("plugin tab crashed", e, info.componentStack); }
  render() { return this.state.error ? <Problem text={`This tab crashed: ${this.state.error}`} /> : this.props.children; }
}

const Problem = ({ text }: { text: string }) => <p className="m-6 rounded-md border border-red-900 bg-red-950/40 p-3 text-sm text-red-300">{text}</p>;

interface Props extends TabProps { component: string }

export default function PluginTab({ component, ...props }: Props) {
  const [Comp, setComp] = useState<ComponentType<TabProps> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setComp(null); setError("");
    const load = FRONTEND_LOADERS[props.pluginId];
    if (!load) { setError(`Plugin "${props.pluginId}" has no frontend/index.tsx (rebuild with make build?).`); return; }
    load().then((m) => {
      const c = m.default?.tabs?.[component];
      if (c) setComp(() => c); else setError(`Plugin "${props.pluginId}" does not export tab component "${component}".`);
    }).catch((e: unknown) => setError(`Could not load plugin "${props.pluginId}": ${e instanceof Error ? e.message : String(e)}`));
  }, [props.pluginId, component]);

  if (error) return <Problem text={error} />;
  if (!Comp) return <p className="p-6 text-sm text-zinc-500">Loading…</p>;
  return <Boundary key={`${props.pluginId}.${component}`}><Comp {...props} /></Boundary>;
}
