import { create } from "zustand";
import { net } from "./net";
import type { ThemeName } from "./design/tokens";
import type { Branding, ExtManifest } from "./extensions";
import type { EntityNode, GeometryHeader, History, OptionDescription, RuntimeStatus, Stage } from "./types";

export interface LogLine {
  text: string;
  kind: "py" | "error" | "info";
}

interface StudioState {
  connected: boolean;
  version: string;
  stage: Stage | null;
  history: History;
  dirty: boolean;
  project: string | null;
  status: RuntimeStatus | null;
  simTime: number;
  /** Simulated seconds per wall-clock second over the last ~second, while playing. */
  realtimeFactor: number | null;
  geometry: GeometryHeader | null;
  selection: string | null;
  selectedLink: number | null;
  logs: LogLine[];
  gizmoMode: "translate" | "rotate";
  gizmoSpace: "world" | "local";
  schemas: Record<string, OptionDescription | "loading">;
  extensions: ExtManifest[];
  branding: Branding | null;
  theme: ThemeName;
  setTheme: (theme: ThemeName) => void;
  select: (id: string | null, link?: number | null) => void;
  log: (text: string, kind?: LogLine["kind"]) => void;
  describe: (type: string) => void;
  selectedNode: () => EntityNode | null;
}

const MAX_LOGS = 500;
const THEME_KEY = "genesis-studio.theme";

function initialTheme(): ThemeName {
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(THEME_KEY);
  } catch {
    /* storage unavailable */
  }
  const theme: ThemeName = saved === "vellum" || saved === "cyanotype" ? saved : "cyanotype";
  document.documentElement.dataset.theme = theme;
  return theme;
}

export const useStudio = create<StudioState>((set, get) => ({
  connected: false,
  version: "",
  stage: null,
  history: { canUndo: false, canRedo: false, undoLabel: null, redoLabel: null },
  dirty: false,
  project: null,
  status: null,
  simTime: 0,
  realtimeFactor: null,
  geometry: null,
  selection: null,
  selectedLink: null,
  logs: [],
  gizmoMode: "translate",
  gizmoSpace: "world",
  schemas: {},
  extensions: [],
  branding: null,
  theme: initialTheme(),
  setTheme: (theme) => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      /* not remembered in private mode */
    }
    set({ theme });
  },
  select: (id, link = null) => set({ selection: id, selectedLink: link }),
  log: (text, kind = "py") => set((s) => ({ logs: [...s.logs.slice(-MAX_LOGS + 1), { text, kind }] })),
  describe: (type) => {
    if (get().schemas[type]) return;
    set((s) => ({ schemas: { ...s.schemas, [type]: "loading" } }));
    net
      .request<OptionDescription>("describe", { type })
      .then((d) => set((s) => ({ schemas: { ...s.schemas, [type]: d } })))
      .catch((e) => get().log(`describe ${type}: ${e.message}`, "error"));
  },
  selectedNode: () => {
    const { stage, selection } = get();
    return stage?.entities.find((e) => e.id === selection) ?? null;
  },
}));

// ---- server push -> store ---------------------------------------------------------------------------------------
export function handleServerMessage(msg: any) {
  const s = useStudio.getState();
  switch (msg.type) {
    case "hello":
      useStudio.setState({
        version: msg.version,
        extensions: msg.extensions ?? [],
        branding: msg.branding ?? null,
        logs: (msg.logs as string[]).map((t) => ({ text: t, kind: t.startsWith("# ERROR") ? "error" : "py" })),
      });
      if (msg.startupError) s.log(msg.startupError, "error");
      break;
    case "stage": {
      const stage = msg.stage as Stage;
      const keep = stage.entities.some((e) => e.id === s.selection);
      useStudio.setState({
        stage,
        history: msg.history,
        dirty: msg.dirty,
        project: msg.project,
        ...(keep ? {} : { selection: null, selectedLink: null }),
      });
      break;
    }
    case "status":
      useStudio.setState({ status: msg as RuntimeStatus });
      break;
    case "geometry":
      useStudio.setState({ geometry: msg as GeometryHeader });
      break;
    case "log":
      s.log(msg.line, msg.line.startsWith("# ERROR") ? "error" : "py");
      break;
    case "error":
      s.log(msg.message, "error");
      break;
  }
}

// ---- actions ----------------------------------------------------------------------------------------------------
export async function run(action: Promise<unknown>) {
  try {
    return await action;
  } catch (e) {
    // Command/control failures are also broadcast as "error" by the server; only log the rest here.
    const msg = (e as Error).message;
    if (msg !== "disconnected") console.warn(msg);
    return undefined;
  }
}

export const actions = {
  control: (action: "play" | "pause" | "step" | "stop") => run(net.request("control", { action })),
  undo: () => run(net.request("undo")),
  redo: () => run(net.request("redo")),
  remove: (id: string) => run(net.command("remove_entity", { id })),
  rename: (id: string, name: string) => run(net.command("rename_entity", { id, name })),
  setParam: (target: string, key: string, value: unknown, optionType?: string) =>
    run(net.command("set_param", { target, key, value, optionType })),
  unsetParam: (target: string, key: string) => run(net.command("set_param", { target, key, unset: true })),
  setTransform: (id: string, pos: number[], quat: number[]) =>
    run(net.command("set_transform", { id, pos, quat })),
  add: async (morph: { type: string; params: Record<string, unknown> }, name?: string) => {
    const r: any = await run(net.command("add_entity", { morph, name }));
    if (r) {
      const st = useStudio.getState().stage;
      const last = st?.entities[st.entities.length - 1];
      if (last) useStudio.getState().select(last.id);
    }
  },
  save: async () => {
    let path: string | undefined;
    if (!useStudio.getState().project) {
      const p = window.prompt("Save project as (a .gstudio folder path):", "untitled.gstudio");
      if (!p) return;
      path = p;
    }
    await run(net.request("save", path ? { path } : {}));
  },
  exportPython: async () => {
    const r: any = await run(net.request("export_python"));
    if (!r) return;
    const url = URL.createObjectURL(new Blob([r.code], { type: "text/x-python" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: r.filename });
    a.click();
    URL.revokeObjectURL(url);
    useStudio.getState().log(`# exported ${r.filename} (${r.code.split("\n").length} lines)`, "info");
  },
};
