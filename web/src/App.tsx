import { useEffect } from "react";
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

export function App() {
  useShortcuts();
  return (
    <div className="app">
      <Toolbar />
      <aside className="left">
        <div className="panel stage-panel">
          <div className="panel-title">Stage</div>
          <StageTree />
        </div>
        <div className="panel asset-panel">
          <div className="panel-title">Add</div>
          <AssetBrowser />
        </div>
      </aside>
      <main className="center">
        <Viewport />
        <div className="panel console-panel">
          <div className="panel-title">Console <span className="muted">· every edit as Genesis Python</span></div>
          <Console />
        </div>
      </main>
      <aside className="right panel">
        <div className="panel-title">Inspector</div>
        <Inspector />
      </aside>
    </div>
  );
}
