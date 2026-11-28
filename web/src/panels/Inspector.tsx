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

function Section({ title, children, defaultOpen = true }: { title: string; children: React.ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="section">
      <h4 onClick={() => setOpen(!open)}>{open ? "▾" : "▸"} {title}</h4>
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
      {sections.map((section) => {
        const ref = node[section];
        const type = ref?.type ?? DEFAULTS[section];
        return (
          <Section key={section} title={`${section} · ${type}${ref ? "" : " (default)"}`} defaultOpen={section !== "surface"}>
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
          <div className="inspector-head"><strong>Scene</strong></div>
          {SETTINGS.map(([key, type, title]) => (
            <Section key={key} title={`${title} · ${type}`}>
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
