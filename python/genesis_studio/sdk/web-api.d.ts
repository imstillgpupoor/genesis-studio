// Genesis Studio extension panel API (SDK 1.0, stable).
//
// A panel is an ES module served by the studio. It must export:
//
//     export function mount(element: HTMLElement, studio: StudioAPI): (() => void) | void
//
// `mount` is called when the panel is shown; return a function to clean up (unsubscribe, stop timers).
// Style panels with the studio's CSS classes (gs-ext-pad, gs-kv, gs-table, gs-button) and CSS variables
// (--text, --muted, --accent, --line, ...) so they follow the editor's theme.

export interface OptionRef {
  type: string; // e.g. "morphs.Box"
  params: Record<string, unknown>; // only explicitly-set parameters
}

export interface EntityNode {
  id: string;
  name: string;
  morph: OptionRef;
  material: OptionRef | null;
  surface: OptionRef | null;
}

export interface Stage {
  format_version: number;
  settings: Record<string, OptionRef>;
  entities: EntityNode[];
}

export interface RuntimeStatus {
  mode: "edit" | "playing" | "paused";
  generation: number; // bumps on every scene rebuild
  step: number;
  t: number;
  building: boolean;
  backend: string; // "cpu", "gpu", ... or "attached"
}

export interface StudioState {
  stage: Stage | null;
  status: RuntimeStatus | null;
  selection: string | null; // selected entity node id
}

export interface StudioAPI {
  readonly extensionId: string;
  /** Call one of your extension's ops by short name, or any op as "ext.id/op". Rejects with the server's error. */
  call<T = unknown>(op: string, args?: Record<string, unknown>): Promise<T>;
  /** Run an undoable stage command: core ("add_entity", "set_param", ...) or "<ext id>.<command>". */
  command<T = unknown>(name: string, args?: Record<string, unknown>): Promise<T>;
  /** Raw protocol request: "control" ({action}), "undo", "redo", "export_python", "describe" ({type}), ... */
  request<T = unknown>(op: string, args?: Record<string, unknown>): Promise<T>;
  getState(): StudioState;
  /** Called with (state, previous) when the stage, status or selection changes. Returns an unsubscribe function. */
  subscribe(fn: (state: StudioState, previous: StudioState) => void): () => void;
  select(entityId: string | null): void;
  /** Write a line to the studio console. */
  log(text: string): void;
}
