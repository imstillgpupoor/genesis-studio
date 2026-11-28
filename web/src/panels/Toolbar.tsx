import { resetLayout } from "../DockLayout";
import { net } from "../net";
import { actions, useStudio } from "../store";

export function Toolbar() {
  const status = useStudio((s) => s.status);
  const simTime = useStudio((s) => s.simTime);
  const history = useStudio((s) => s.history);
  const dirty = useStudio((s) => s.dirty);
  const project = useStudio((s) => s.project);
  const connected = useStudio((s) => s.connected);
  const gizmoMode = useStudio((s) => s.gizmoMode);
  const gizmoSpace = useStudio((s) => s.gizmoSpace);
  const mode = status?.mode ?? "edit";
  const busy = !status || status.building;
  const name = project ? project.split("/").filter(Boolean).pop() : "untitled";
  const attached = status?.backend === "attached";
  const extensions = useStudio((s) => s.extensions);
  const branding = useStudio((s) => s.branding);
  const extActions = extensions.flatMap((e) => e.actions);

  return (
    <header className="toolbar">
      <div className="brand">
        {branding?.logo && <img src={branding.logo} alt="" className="logo" />}
        {branding?.name ?? "Genesis Studio"}
      </div>
      <div className="project" title={project ?? "Not saved yet"}>{name}{dirty ? " •" : ""}</div>
      <div className="group">
        <button onClick={actions.save} title="Save (⌘S)">Save</button>
        <button onClick={actions.exportPython} title="Export a standalone Genesis script">Export .py</button>
        <button onClick={resetLayout} title="Restore the default panel layout">Layout</button>
      </div>
      <div className="group">
        <button disabled={!history.canUndo} onClick={actions.undo} title={`Undo ${history.undoLabel ?? ""} (⌘Z)`}>↶</button>
        <button disabled={!history.canRedo} onClick={actions.redo} title={`Redo ${history.redoLabel ?? ""} (⇧⌘Z)`}>↷</button>
      </div>
      <div className="group">
        <button className={gizmoMode === "translate" ? "on" : ""} onClick={() => useStudio.setState({ gizmoMode: "translate" })} title="Move (W)">Move</button>
        <button className={gizmoMode === "rotate" ? "on" : ""} onClick={() => useStudio.setState({ gizmoMode: "rotate" })} title="Rotate (E)">Rotate</button>
        <button onClick={() => useStudio.setState({ gizmoSpace: gizmoSpace === "world" ? "local" : "world" })} title="Toggle gizmo space (X)">
          {gizmoSpace === "world" ? "World" : "Local"}
        </button>
      </div>
      <div className="group transport">
        {mode === "playing" ? (
          <button className="primary" disabled={busy} onClick={() => actions.control("pause")} title="Pause (Space)">❚❚ Pause</button>
        ) : (
          <button className="primary" disabled={busy} onClick={() => actions.control("play")} title="Play (Space)">▶ Play</button>
        )}
        <button disabled={busy} onClick={() => actions.control("step")} title="Step one dt">Step</button>
        <button disabled={busy || mode === "edit"} onClick={() => actions.control("stop")}
          title={attached ? "Reset the script's scene (scene.reset())" : "Stop and reset (Esc)"}>
          ■ {attached ? "Reset" : "Stop"}
        </button>
      </div>
      {extActions.length > 0 && (
        <div className="group">
          {extActions.map((a) => (
            <button key={a.op + a.id} title={a.tooltip || a.label} disabled={busy}
              onClick={() => net.request(a.op, { args: a.args }).catch(() => {})}>
              {a.label}
            </button>
          ))}
        </div>
      )}
      <div className="status">
        <span className={`dot ${connected ? "ok" : "bad"}`} />
        {status ? (
          <>
            <span>{status.building ? "building…" : mode}</span>
            <span>t {simTime.toFixed(2)}s</span>
            {status.lastBuildSeconds !== null && <span>build {status.lastBuildSeconds.toFixed(2)}s</span>}
            <span title={attached ? "Attached to a running script: live edits only" : "Genesis backend"}>
              {attached ? "attached to script" : status.backend}
            </span>
          </>
        ) : (
          <span>{connected ? "starting Genesis…" : "disconnected"}</span>
        )}
      </div>
    </header>
  );
}
