import { useEffect, useMemo, useState } from "react";
import { Icon } from "../design/Icon";
import { ImportDialog, type ImportRequest } from "./ImportDialog";
import { net } from "../net";
import { actions, useStudio } from "../store";

const PRIMITIVES: { label: string; type: string; params: Record<string, unknown> }[] = [
  { label: "Box", type: "morphs.Box", params: { size: [0.1, 0.1, 0.1], pos: [0.5, 0.0, 0.3] } },
  { label: "Sphere", type: "morphs.Sphere", params: { radius: 0.05, pos: [0.5, 0.0, 0.3] } },
  { label: "Cylinder", type: "morphs.Cylinder", params: { radius: 0.04, height: 0.12, pos: [0.5, 0.0, 0.3] } },
  { label: "Plane", type: "morphs.Plane", params: {} },
];

function morphForFile(path: string): string | null {
  const p = path.toLowerCase();
  if (p.endsWith(".urdf")) return "morphs.URDF";
  if (p.endsWith(".xml")) return "morphs.MJCF";
  if (/\.(obj|stl|glb|gltf|ply)$/.test(p)) return "morphs.Mesh";
  if (/\.(usd|usda|usdc|usdz)$/.test(p)) return "morphs.USD"; // a whole stage: one entity per body
  return null;
}

export function AssetBrowser() {
  const connected = useStudio((s) => s.connected);
  const [files, setFiles] = useState<string[]>([]);
  const [projectFiles, setProjectFiles] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [importing, setImporting] = useState<ImportRequest | null>(null);
  useEffect(() => {
    if (!connected) return;
    net
      .request<{ files: string[]; projectFiles: string[] }>("assets")
      .then((r) => {
        setFiles(r.files);
        setProjectFiles(r.projectFiles ?? []);
      })
      .catch(() => {});
  }, [connected]);
  const shown = useMemo(() => {
    const f = filter.toLowerCase();
    return [...projectFiles, ...files].filter((p) => morphForFile(p) && (!f || p.toLowerCase().includes(f))).slice(0, 300);
  }, [files, projectFiles, filter]);

  return (
    <div className="panel-body assets">
      <div className="prims">
        {PRIMITIVES.map((p) => (
          <button key={p.label} onClick={() => actions.add({ type: p.type, params: p.params }, p.label.toLowerCase())}>
            <Icon name="plus" size={12} />{p.label}
          </button>
        ))}
      </div>
      <input className="filter" placeholder="Filter Genesis assets (urdf, xml, obj…)" value={filter}
        onChange={(e) => setFilter(e.target.value)} />
      <div className="files">
        {shown.map((p) => (
          <div key={p} className="row file" title={`Add ${p}`}
            onClick={() => setImporting({ file: p, morph: morphForFile(p)!,
              name: p.split("/").slice(-1)[0].replace(/\.[^.]+$/, "") })}>
            <span className="ext">{p.split(".").pop()}</span> {p}
          </div>
        ))}
      </div>
      {importing && <ImportDialog request={importing} onClose={() => setImporting(null)} />}
    </div>
  );
}
