// Extension panels: ES modules served by the studio, mounted with a small, stable `studio` API.
// The API contract is documented for authors in python/genesis_studio/sdk/web-api.d.ts.
import { useEffect, useRef, useState } from "react";
import { net } from "./net";
import { useStudio } from "./store";

export interface ExtPanelInfo {
  id: string;
  title: string;
  location: "left" | "right" | "bottom";
  url: string;
}

export interface ExtActionInfo {
  id: string;
  label: string;
  op: string;
  args: Record<string, unknown>;
  tooltip: string;
}

export interface ExtManifest {
  id: string;
  name: string;
  version: string;
  panels: ExtPanelInfo[];
  actions: ExtActionInfo[];
  commands: string[];
}

export interface Branding {
  name: string;
  accent: string | null;
  logo: string | null;
  tagline: string;
}

type Snapshot = Pick<ReturnType<typeof useStudio.getState>, "stage" | "status" | "selection" | "geometry">;

function snapshot(): Snapshot {
  const s = useStudio.getState();
  return { stage: s.stage, status: s.status, selection: s.selection, geometry: s.geometry };
}

export function studioApi(extId: string) {
  return {
    extensionId: extId,
    /** Call one of this extension's ops (short name) or any op by full "ext.id/op" name. */
    call: (op: string, args: Record<string, unknown> = {}) =>
      net.request(op.includes("/") ? op : `${extId}/${op}`, { args }),
    /** Run any undoable stage command, e.g. "set_param" or "<ext id>.<command>". */
    command: (name: string, args: Record<string, unknown> = {}) => net.command(name, args),
    /** Raw protocol request (control, undo, export_python …). */
    request: (op: string, args: Record<string, unknown> = {}) => net.request(op, args),
    getState: snapshot,
    /** Called with (state, previousState) whenever stage, status, selection or geometry change. */
    subscribe(fn: (state: Snapshot, prev: Snapshot) => void) {
      let prev = snapshot();
      return useStudio.subscribe(() => {
        const next = snapshot();
        if (next.stage !== prev.stage || next.status !== prev.status || next.selection !== prev.selection ||
            next.geometry !== prev.geometry) {
          const p = prev;
          prev = next;
          fn(next, p);
        }
      });
    },
    select: (id: string | null) => useStudio.getState().select(id),
    log: (text: string) => useStudio.getState().log(`# [${extId}] ${text}`, "info"),
  };
}

export function ExtPanel({ ext, panel }: { ext: string; panel: ExtPanelInfo }) {
  const host = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let cleanup: unknown;
    let cancelled = false;
    import(/* @vite-ignore */ panel.url)
      .then((mod) => {
        if (cancelled || !host.current) return;
        if (typeof mod.mount !== "function") throw new Error(`${panel.url} does not export mount()`);
        cleanup = mod.mount(host.current, studioApi(ext));
      })
      .catch((e) => setError(String(e?.message ?? e)));
    return () => {
      cancelled = true;
      if (typeof cleanup === "function") (cleanup as () => void)();
      if (host.current) host.current.innerHTML = "";
    };
  }, [ext, panel.url]);
  return (
    <div className="panel-body ext-panel">
      {error && <div className="ext-error">Panel failed to load: {error}</div>}
      <div ref={host} />
    </div>
  );
}

export function panelsAt(extensions: ExtManifest[], location: ExtPanelInfo["location"]) {
  return extensions.flatMap((e) => e.panels.filter((p) => p.location === location).map((p) => ({ ext: e.id, panel: p })));
}

export function applyBranding(b: Branding | null) {
  if (!b) return;
  document.title = b.name;
  if (b.accent) document.documentElement.style.setProperty("--accent", b.accent);
}
