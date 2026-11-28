import { useState } from "react";
import { actions, useStudio } from "../store";
import { LIVE_PARAMS, type EntityNode } from "../types";
import { SchemaForm } from "./SchemaForm";

const DEFAULTS: Record<string, string> = { material: "materials.Rigid", surface: "surfaces.Default" };
const SETTINGS: [string, string, string][] = [
  ["sim", "options.SimOptions", "Simulation"],
  ["rigid", "options.RigidOptions", "Rigid solver"],
];

function liveKeysFor(section: string) {
  return new Set([...LIVE_PARAMS].filter((k) => k.startsWith(section + ".")).map((k) => k.split(".")[1]));
}

/** A section head set like a drawing's title strip: index, name, a rule, and the Genesis type it edits. */
function Section({ index, title, type, note, children, defaultOpen = true }: {
  index: number; title: string; type: string; note?: string; children: React.ReactNode; defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className={`section ${open ? "open" : ""}`}>
      <h4 onClick={() => setOpen(!open)} title={open ? "Collapse" : "Expand"}>
        <span className="section-index">{String(index).padStart(2, "0")}</span>
        <span className="section-title">{title}</span>
        <span className="section-rule" />
        <span className="section-type">{type}{note ? <em> {note}</em> : null}</span>
      </h4>
      {open && children}
    </section>
  );
}

function EntityInspector({ node }: { node: EntityNode }) {
  const [name, setName] = useState(node.name);
  const sections: ("morph" | "material" | "surface")[] = ["morph", "material", "surface"];
  return (
    <div>
      <div className="inspector-head">
        <input className="name" value={name} onChange={(e) => setName(e.target.value)} key={node.id + node.name}
          onBlur={() => name !== node.name && actions.rename(node.id, name)}
          onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
        <button className="danger" title="Delete (⌫)" onClick={() => actions.remove(node.id)}>Delete</button>
      </div>
      {sections.map((section, i) => {
        const ref = node[section];
        const type = ref?.type ?? DEFAULTS[section];
        return (
          <Section key={section} index={i + 1} title={section} type={type} note={ref ? undefined : "default"}
            defaultOpen={section !== "surface"}>
            <SchemaForm
              type={type}
              params={ref?.params ?? {}}
              liveKeys={node.morph.type === "morphs.USD" ? new Set() : liveKeysFor(section)}
              onSet={(k, v) => actions.setParam(`${node.id}/${section}`, k, v, ref ? undefined : type)}
              onUnset={(k) => actions.unsetParam(`${node.id}/${section}`, k)}
            />
          </Section>
        );
      })}
    </div>
  );
}

export function Inspector() {
  const stage = useStudio((s) => s.stage);
  const node = useStudio((s) => s.stage?.entities.find((e) => e.id === s.selection) ?? null);
  if (!stage) return <div className="panel-body muted">Waiting for the server…</div>;
  return (
    <div className="panel-body inspector">
      {node ? (
        <EntityInspector key={node.id} node={node} />
      ) : (
        <div>
          <div className="inspector-head"><span className="inspector-kicker">scene</span><strong>Scene settings</strong></div>
          {SETTINGS.map(([key, type, title], i) => (
            <Section key={key} index={i + 1} title={title} type={type}>
              <SchemaForm type={stage.settings[key]?.type ?? type} params={stage.settings[key]?.params ?? {}}
                onSet={(k, v) => actions.setParam(`settings/${key}`, k, v)}
                onUnset={(k) => actions.unsetParam(`settings/${key}`, k)} />
            </Section>
          ))}
        </div>
      )}
    </div>
  );
}
