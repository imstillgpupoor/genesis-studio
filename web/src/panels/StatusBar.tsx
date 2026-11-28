// The title block: like the corner box of an engineering drawing, the facts about this sheet in one strip.
import { useStudio } from "../store";

export function StatusBar() {
  const connected = useStudio((s) => s.connected);
  const status = useStudio((s) => s.status);
  const geometry = useStudio((s) => s.geometry);
  const stage = useStudio((s) => s.stage);
  const node = useStudio((s) => s.stage?.entities.find((e) => e.id === s.selection));
  const version = useStudio((s) => s.version);
  const mode = status?.building ? "building" : status?.mode ?? "offline";
  const attached = status?.backend === "attached";
  const rtf = useStudio((s) => s.realtimeFactor);

  return (
    <footer className="statusbar">
      <span className={`cell state state-${connected ? mode : "offline"}`}>
        <i className="lamp" />
        {connected ? mode : "disconnected"}
      </span>
      <span className="cell">{attached ? "attached to script" : `backend ${status?.backend ?? "–"}`}</span>
      {rtf !== null && (
        <span className={`cell ${rtf > 1.25 || rtf < 0.8 ? "rtf-off" : ""}`} title="Simulated seconds per wall-clock second">
          {rtf >= 100 ? Math.round(rtf) : rtf.toFixed(2)}× real time
        </span>
      )}
      <span className="cell">dt {status?.dt ? `${(status.dt * 1000).toFixed(status.dt < 0.001 ? 2 : 0)} ms` : "–"}</span>
      <span className="cell">{stage?.entities.length ?? 0} entities · {geometry?.nLinks ?? 0} links</span>
      {status?.lastBuildSeconds != null && <span className="cell">build {status.lastBuildSeconds.toFixed(2)} s</span>}
      <span className="cell grow">{node ? <>selected <b>{node.name}</b> <em>{node.morph.type}</em></> : "z-up · metres · euler angles in degrees"}</span>
      {status?.lastError && <span className="cell error" title={status.lastError}>{status.lastError}</span>}
      <span className="cell">genesis studio {version}</span>
    </footer>
  );
}
