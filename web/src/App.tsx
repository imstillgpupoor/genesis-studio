import { useEffect } from "react";
import { DockLayout } from "./DockLayout";
import { applyBranding } from "./extensions";
import { StatusBar } from "./panels/StatusBar";
import { Toolbar } from "./panels/Toolbar";
import { actions, useStudio } from "./store";
import { engine } from "./viewport/Viewport";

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
      else if (e.key === "1") engine?.setView("front");
      else if (e.key === "3") engine?.setView("side");
      else if (e.key === "7") engine?.setView("top");
      else if (e.key === "0") engine?.setView("persp");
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
  const branding = useStudio((s) => s.branding);
  useEffect(() => applyBranding(branding), [branding]);
  return (
    <div className="app">
      <Toolbar />
      <DockLayout />
      <StatusBar />
    </div>
  );
}
