// Dockable workspace: every panel (core and extension) is a dockview panel the user can move, tab, split or float.
import { DockviewReact, type DockviewApi, type DockviewReadyEvent, type IDockviewPanelProps } from "dockview-react";
import "dockview-react/dist/styles/dockview.css";
import { useEffect, useRef } from "react";
import { ExtPanel, type ExtPanelInfo } from "./extensions";
import { AssetBrowser } from "./panels/AssetBrowser";
import { Console } from "./panels/Console";
import { Inspector } from "./panels/Inspector";
import { StageTree } from "./panels/StageTree";
import { useStudio } from "./store";
import { Viewport } from "./viewport/Viewport";

const LAYOUT_KEY = "genesis-studio.layout.v1";
const THEME = { name: "studio", className: "dockview-theme-studio", gap: 0 };

const components: Record<string, React.FunctionComponent<IDockviewPanelProps<any>>> = {
  viewport: () => <Viewport />,
  stage: () => <StageTree />,
  assets: () => <AssetBrowser />,
  console: () => <Console />,
  inspector: () => <Inspector />,
  ext: ({ params }: IDockviewPanelProps<{ ext: string; panel: ExtPanelInfo }>) => (
    <ExtPanel ext={params.ext} panel={params.panel} />
  ),
};

const ANCHOR: Record<ExtPanelInfo["location"], string> = { left: "assets", right: "inspector", bottom: "console" };

let dockApi: DockviewApi | null = null;

function buildDefault(api: DockviewApi) {
  api.clear();
  const vp = api.addPanel({ id: "viewport", component: "viewport", title: "Viewport" });
  vp.group.header.hidden = true; // the viewport is the canvas, not a tab
  api.addPanel({ id: "stage", component: "stage", title: "Stage", position: { referencePanel: "viewport", direction: "left" }, initialWidth: 250 });
  api.addPanel({ id: "assets", component: "assets", title: "Add", position: { referencePanel: "stage", direction: "below" } });
  api.addPanel({ id: "inspector", component: "inspector", title: "Inspector", position: { referencePanel: "viewport", direction: "right" }, initialWidth: 360 });
  api.addPanel({ id: "console", component: "console", title: "Console", position: { referencePanel: "viewport", direction: "below" }, initialHeight: 170 });
  api.getPanel("inspector")?.api.setActive();
  vp.api.setActive();
  // initialWidth/Height are hints; pin the side panels so the viewport gets the rest at any window size.
  // Proportional to the window, clamped, so a narrow window still leaves the viewport most of the width.
  const w = api.width || window.innerWidth;
  const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
  api.getPanel("stage")?.group.api.setSize({ width: clamp(w * 0.18, 170, 250) });
  api.getPanel("inspector")?.group.api.setSize({ width: clamp(w * 0.25, 230, 360) });
  api.getPanel("console")?.group.api.setSize({ height: 170 });
}

/** Add any extension panel the layout doesn't have yet, tabbed into the group its location names. */
function syncExtensionPanels(api: DockviewApi) {
  const exts = useStudio.getState().extensions;
  for (const e of exts) {
    for (const p of e.panels) {
      const id = `ext:${e.id}/${p.id}`;
      if (api.getPanel(id)) continue;
      const anchor = api.getPanel(ANCHOR[p.location]) ? ANCHOR[p.location] : "viewport";
      api.addPanel({ id, component: "ext", title: p.title, params: { ext: e.id, panel: p },
        position: { referencePanel: anchor, direction: "within" }, inactive: true });
    }
  }
}

export function resetLayout() {
  if (!dockApi) return;
  try {
    localStorage.removeItem(LAYOUT_KEY);
  } catch {
    /* storage unavailable */
  }
  buildDefault(dockApi);
  syncExtensionPanels(dockApi);
}

export function DockLayout() {
  const extensions = useStudio((s) => s.extensions);
  const ready = useRef(false);

  const onReady = (event: DockviewReadyEvent) => {
    const api = event.api;
    dockApi = api;
    let restored = false;
    try {
      const saved = localStorage.getItem(LAYOUT_KEY);
      if (saved) {
        api.fromJSON(JSON.parse(saved));
        restored = !!api.getPanel("viewport");
        const vp = api.getPanel("viewport");
        if (vp) vp.group.header.hidden = true;
      }
    } catch {
      restored = false;
    }
    if (!restored) buildDefault(api);
    syncExtensionPanels(api);
    api.onDidLayoutChange(() => {
      try {
        localStorage.setItem(LAYOUT_KEY, JSON.stringify(api.toJSON()));
      } catch {
        /* storage unavailable (private mode): layout just isn't remembered */
      }
    });
    ready.current = true;
  };

  // Extension manifests arrive with the server's hello, possibly after the dock is ready.
  useEffect(() => {
    if (ready.current && dockApi) syncExtensionPanels(dockApi);
  }, [extensions]);

  return <DockviewReact className="dock" components={components} onReady={onReady} theme={THEME} />;
}
