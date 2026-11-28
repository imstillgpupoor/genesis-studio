// Import options for a file asset, generated from the morph's own Genesis schema.
import { useEffect, useState } from "react";
import { actions } from "../store";
import { SchemaForm } from "./SchemaForm";

const IMPORT_FIELDS: Record<string, string[]> = {
  "morphs.URDF": ["pos", "euler", "scale", "fixed", "merge_fixed_links", "convexify", "decimate", "collision"],
  "morphs.MJCF": ["pos", "euler", "scale", "convexify", "decimate", "collision"],
  "morphs.Mesh": ["pos", "euler", "scale", "fixed", "convexify", "decimate", "collision"],
  "morphs.USD": ["pos", "euler", "scale", "fixed", "convexify", "decimate", "collision"],
};

export interface ImportRequest {
  file: string;
  morph: string;
  name: string;
}

export function ImportDialog({ request, onClose }: { request: ImportRequest; onClose: () => void }) {
  const [name, setName] = useState(request.name);
  const [params, setParams] = useState<Record<string, unknown>>({ file: request.file });
  const isStage = request.morph === "morphs.USD";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const submit = async () => {
    onClose();
    await actions.add({ type: request.morph, params }, isStage ? undefined : name);
  };

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={`Import ${request.file}`}>
        <header>
          <div className="modal-kicker">{request.morph.replace("morphs.", "")} import</div>
          <div className="modal-title mono">{request.file}</div>
        </header>
        {!isStage && (
          <label className="modal-row">
            <span>name</span>
            <input value={name} autoFocus onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submit()} />
          </label>
        )}
        <SchemaForm
          type={request.morph}
          params={params}
          only={IMPORT_FIELDS[request.morph]}
          onSet={(k, v) => setParams((p) => ({ ...p, [k]: v, ...(k === "euler" ? { quat: undefined } : {}) }))}
          onUnset={(k) => setParams(({ [k]: _drop, ...rest }) => rest)}
        />
        <footer>
          <button onClick={onClose}>Cancel</button>
          <button className="primary" onClick={submit}>Add to scene</button>
        </footer>
      </div>
    </div>
  );
}
