import { useEffect, useState, type ReactNode } from "react";
import { ExtPanel, applyBranding, panelsAt } from "./extensions";
import { AssetBrowser } from "./panels/AssetBrowser";
import { Console } from "./panels/Console";
import { Inspector } from "./panels/Inspector";
import { StageTree } from "./panels/StageTree";
import { Toolbar } from "./panels/Toolbar";
import { actions, useStudio } from "./store";
import { Viewport, engine } from "./viewport/Viewport";

function useShortcuts() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA")) return;
      const mod = e.metaKey || e.ctrlKey;
      const s = useStudio.getState();
      if (mod && e.key.toLowerCase() === "z") {
        e.preventDefault();
        e.shiftKey ? actions.redo() : actions.undo();
      } else if (mod && e.key.toLowerCase() === "s") {
        e.preventDefault();
        actions.save();
      } else if (mod) {
        return;
      } else if (e.key === "w") useStudio.setState({ gizmoMode: "translate" });
      else if (e.key === "e") useStudio.setState({ gizmoMode: "rotate" });
      else if (e.key === "x") useStudio.setState({ gizmoSpace: s.gizmoSpace === "world" ? "local" : "world" });
      else if (e.key === "f") engine?.focusSelection();
      else if (e.key === " ") {
        e.preventDefault();
        actions.control(s.status?.mode === "playing" ? "pause" : "play");
      } else if (e.key === "Escape") {
        if (s.status && s.status.mode !== "edit") actions.control("stop");
        else s.select(null);
      } else if ((e.key === "Backspace" || e.key === "Delete") && s.selection) {
        actions.remove(s.selection);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

/** A panel region with tabs: the core panel first, then any extension panels docked there. */
function Region({ className, tabs }: { className: string; tabs: { key: string; title: ReactNode; body: ReactNode }[] }) {
  const [active, setActive] = useState(tabs[0]?.key);
  const current = tabs.find((t) => t.key === active) ?? tabs[0];
  return (
    <div className={`panel ${className}`}>
      <div className="panel-title tabs">
        {tabs.map((t) => (
          <button key={t.key} className={`tab ${t.key === current?.key ? "on" : ""}`} onClick={() => setActive(t.key)}>
            {t.title}
          </button>
        ))}
      </div>
      {current?.body}
    </div>
  );
}

function extTabs(location: "left" | "right" | "bottom") {
  const extensions = useStudio.getState().extensions;
  return panelsAt(extensions, location).map(({ ext, panel }) => ({
    key: `${ext}/${panel.id}`,
    title: panel.title,
    body: <ExtPanel ext={ext} panel={panel} />,
  }));
}

export function App() {
  useShortcuts();
  const extensions = useStudio((s) => s.extensions);
  const branding = useStudio((s) => s.branding);
  useEffect(() => applyBranding(branding), [branding]);
  const k = extensions.map((e) => e.id).join(",");
  return (
    <div className="app">
      <Toolbar />
      <aside className="left">
        <Region key={`stage${k}`} className="stage-panel" tabs={[{ key: "stage", title: "Stage", body: <StageTree /> }]} />
        <Region key={`add${k}`} className="asset-panel"
          tabs={[{ key: "add", title: "Add", body: <AssetBrowser /> }, ...extTabs("left")]} />
      </aside>
      <main className="center">
        <Viewport />
        <Region key={`console${k}`} className="console-panel"
          tabs={[{ key: "console", title: "Console", body: <Console /> }, ...extTabs("bottom")]} />
      </main>
      <aside className="right">
        <Region key={`inspector${k}`} className="inspector-region"
          tabs={[{ key: "inspector", title: "Inspector", body: <Inspector /> }, ...extTabs("right")]} />
      </aside>
    </div>
  );
}
