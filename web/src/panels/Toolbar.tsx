import { resetLayout } from "../DockLayout";
import { Icon, Mark } from "../design/Icon";
import { net } from "../net";
import { actions, useStudio } from "../store";

/** Simulation clock: seconds as mm:ss.mmm in tabular figures, so the readout never jitters. */
function Clock() {
  const t = useStudio((s) => s.simTime);
  const mode = useStudio((s) => s.status?.mode ?? "edit");
  const m = Math.floor(t / 60);
  const sec = t - m * 60;
  return (
    <div className={`clock mode-${mode}`} title="Simulated time">
      <span className="clock-label">T</span>
      <span className="clock-digits">
        {String(m).padStart(2, "0")}:{sec.toFixed(3).padStart(6, "0")}
      </span>
    </div>
  );
}

export function Toolbar() {
  const status = useStudio((s) => s.status);
  const history = useStudio((s) => s.history);
  const dirty = useStudio((s) => s.dirty);
  const project = useStudio((s) => s.project);
  const gizmoMode = useStudio((s) => s.gizmoMode);
  const gizmoSpace = useStudio((s) => s.gizmoSpace);
  const extensions = useStudio((s) => s.extensions);
  const branding = useStudio((s) => s.branding);
  const theme = useStudio((s) => s.theme);
  const setTheme = useStudio((s) => s.setTheme);
  const mode = status?.mode ?? "edit";
  const busy = !status || status.building;
  const attached = status?.backend === "attached";
  const name = project ? project.split("/").filter(Boolean).pop()!.replace(/\.gstudio$/, "") : "untitled";
  const extActions = extensions.flatMap((e) => e.actions);

  return (
    <header className="toolbar">
      <div className="brand">
        {branding?.logo ? <img src={branding.logo} alt="" className="logo" /> : <Mark />}
        <span className="brand-name">{branding?.name ?? "Genesis Studio"}</span>
      </div>

      <div className="sheet" title={project ?? "Not saved yet"}>
        <span className="sheet-name">{name}</span>
        <span className={`sheet-state ${dirty ? "dirty" : ""}`}>{dirty ? "unsaved" : "saved"}</span>
      </div>

      <div className="tool-group">
        <button className="icon-btn" onClick={actions.save} title="Save project (⌘S)"><Icon name="save" /></button>
        <button className="icon-btn" onClick={actions.exportPython} title="Export a standalone Genesis script"><Icon name="code" /></button>
        <button className="icon-btn" onClick={resetLayout} title="Restore the default panel layout"><Icon name="layout" /></button>
      </div>

      <div className="tool-group">
        <button className="icon-btn" disabled={!history.canUndo} onClick={actions.undo}
          title={history.undoLabel ? `Undo: ${history.undoLabel} (⌘Z)` : "Nothing to undo"}><Icon name="undo" /></button>
        <button className="icon-btn" disabled={!history.canRedo} onClick={actions.redo}
          title={history.redoLabel ? `Redo: ${history.redoLabel} (⇧⌘Z)` : "Nothing to redo"}><Icon name="redo" /></button>
      </div>

      <div className="tool-group segmented" role="group" aria-label="Gizmo">
        <button className={gizmoMode === "translate" ? "on" : ""} onClick={() => useStudio.setState({ gizmoMode: "translate" })}
          title="Move (W)"><Icon name="move" /></button>
        <button className={gizmoMode === "rotate" ? "on" : ""} onClick={() => useStudio.setState({ gizmoMode: "rotate" })}
          title="Rotate (E)"><Icon name="rotate" /></button>
        <button onClick={() => useStudio.setState({ gizmoSpace: gizmoSpace === "world" ? "local" : "world" })}
          title={`Gizmo axes: ${gizmoSpace} (X to toggle)`}><Icon name={gizmoSpace === "world" ? "world" : "local"} /></button>
      </div>

      <div className="transport" role="group" aria-label="Simulation">
        {mode === "playing" ? (
          <button className="transport-btn primary" disabled={busy} onClick={() => actions.control("pause")} title="Pause (Space)">
            <Icon name="pause" />
          </button>
        ) : (
          <button className="transport-btn primary" disabled={busy} onClick={() => actions.control("play")} title="Play (Space)">
            <Icon name="play" />
          </button>
        )}
        <button className="transport-btn" disabled={busy} onClick={() => actions.control("step")} title="Step one dt">
          <Icon name="step" />
        </button>
        <button className="transport-btn" disabled={busy || mode === "edit"} onClick={() => actions.control("stop")}
          title={attached ? "Reset the script's scene" : "Stop and return to the authored scene (Esc)"}>
          <Icon name="stop" />
        </button>
        <Clock />
      </div>

      {extActions.length > 0 && (
        <div className="tool-group ext-actions">
          {extActions.map((a) => (
            <button key={a.op + a.id} className="text-btn" title={a.tooltip || a.label} disabled={busy}
              onClick={() => net.request(a.op, { args: a.args }).catch(() => {})}>
              {a.label}
            </button>
          ))}
        </div>
      )}

      <div className="toolbar-end">
        <button className="icon-btn" onClick={() => setTheme(theme === "cyanotype" ? "vellum" : "cyanotype")}
          title={`Theme: ${theme === "cyanotype" ? "Cyanotype (dark)" : "Vellum (light)"}. Click to switch`}>
          <Icon name="theme" />
        </button>
      </div>
    </header>
  );
}
