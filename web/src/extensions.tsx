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

/** A distribution's accent replaces the sodium accent in both themes; text on it is picked for contrast. */
export function applyBranding(b: Branding | null) {
  if (!b) return;
  document.title = b.name;
  if (!b.accent) return;
  const root = document.documentElement.style;
  root.setProperty("--gs-color-accent-base", b.accent);
  root.setProperty("--accent", b.accent);
  const m = /^#?([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i.exec(b.accent.trim());
  if (m) {
    const lin = m.slice(1).map((h) => {
      const c = parseInt(h, 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    const L = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
    // White text when it contrasts better than near-black would (WCAG relative luminance).
    root.setProperty("--gs-color-accent-ink", (1.05 / (L + 0.05)) > ((L + 0.05) / 0.05) ? "#ffffff" : "#16130f");
  }
}
