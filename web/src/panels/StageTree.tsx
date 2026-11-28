import { useState } from "react";
import { useStudio } from "../store";

export function StageTree() {
  const stage = useStudio((s) => s.stage);
  const geometry = useStudio((s) => s.geometry);
  const selection = useStudio((s) => s.selection);
  const selectedLink = useStudio((s) => s.selectedLink);
  const select = useStudio((s) => s.select);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  if (!stage) return <div className="panel-body muted">…</div>;
  return (
    <div className="panel-body tree">
      <div className={`row scene ${selection === null ? "sel" : ""}`} onClick={() => select(null)}>Scene</div>
      {stage.entities.map((e) => {
        const links = geometry?.links.filter((l) => l.nodeId === e.id) ?? [];
        const open = expanded[e.id];
        return (
          <div key={e.id}>
            <div className={`row entity ${selection === e.id && selectedLink === null ? "sel" : selection === e.id ? "sel-soft" : ""}`}
              onClick={() => select(e.id)}>
              <span className="twisty" onClick={(ev) => { ev.stopPropagation(); setExpanded({ ...expanded, [e.id]: !open }); }}>
                {links.length > 1 ? (open ? "▾" : "▸") : ""}
              </span>
              <span className="label">{e.name}</span>
              <span className="type">{e.morph.type.replace("morphs.", "")}</span>
            </div>
            {open && links.map((l) => (
              <div key={l.idx} className={`row link ${selectedLink === l.idx ? "sel" : ""}`}
                onClick={() => select(e.id, l.idx)}>{l.name}</div>
            ))}
          </div>
        );
      })}
    </div>
  );
}
