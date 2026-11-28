// Inspector form generated from a Genesis option class's pydantic JSON schema.
import { useEffect, useMemo, useState } from "react";
import { useStudio } from "../store";
import type { JsonSchema, OptionDescription } from "../types";

interface Props {
  type: string;
  params: Record<string, unknown>;
  /** Show only these fields, in this order (e.g. import options). */
  only?: string[];
  liveKeys?: Set<string>;
  onSet: (key: string, value: unknown) => void;
  onUnset: (key: string) => void;
}

/** Split `anyOf: [X, null]` into (X, nullable). */
function unwrap(s: JsonSchema): { schema: JsonSchema; nullable: boolean } {
  if (s.anyOf) {
    const nonNull = s.anyOf.filter((v) => v.type !== "null");
    const nullable = nonNull.length !== s.anyOf.length;
    if (nonNull.length === 1) return { schema: { ...nonNull[0], default: s.default }, nullable };
    return { schema: { ...s, anyOf: nonNull }, nullable };
  }
  return { schema: s, nullable: false };
}

function kindOf(s: JsonSchema): "number" | "integer" | "boolean" | "string" | "enum" | "vector" | "json" {
  if (s.enum) return "enum";
  if (s.type === "number") return "number";
  if (s.type === "integer") return "integer";
  if (s.type === "boolean") return "boolean";
  if (s.type === "string") return "string";
  if (s.type === "array" && s.prefixItems && s.prefixItems.every((p) => p.type === "number" || p.type === "integer"))
    return "vector";
  return "json";
}

const fmt = (v: number) => (Number.isInteger(v) ? String(v) : String(Math.round(v * 1e5) / 1e5));

function NumberField({ value, placeholder, onCommit, integer, axis }: {
  value: number | undefined; placeholder: string; integer?: boolean; axis?: string; onCommit: (v: number) => void;
}) {
  const [text, setText] = useState(value === undefined ? "" : fmt(value));
  useEffect(() => setText(value === undefined ? "" : fmt(value)), [value]);
  const commit = () => {
    if (text.trim() === "") return;
    const v = integer ? parseInt(text, 10) : parseFloat(text);
    if (Number.isFinite(v) && v !== value) onCommit(v);
    else setText(value === undefined ? "" : fmt(value));
  };
  return (
    <input
      className="num"
      data-axis={axis}
      aria-label={axis}
      value={text}
      placeholder={placeholder}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
    />
  );
}

function Field({ name, raw, value, isSet, doc, live, onSet, onUnset }: {
  name: string; raw: JsonSchema; value: unknown; isSet: boolean; doc: string; live: boolean;
  onSet: (v: unknown) => void; onUnset: () => void;
}) {
  const { schema, nullable } = unwrap(raw);
  const kind = kindOf(schema);
  const shown = isSet ? value : schema.default;
  const placeholder = shown === null || shown === undefined ? (nullable ? "auto" : "") : "";
  let control: JSX.Element;
  switch (kind) {
    case "boolean":
      control = <input type="checkbox" checked={Boolean(shown)} onChange={(e) => onSet(e.target.checked)} />;
      break;
    case "number":
    case "integer":
      control = (
        <NumberField value={typeof shown === "number" ? shown : undefined} placeholder={placeholder}
          integer={kind === "integer"} onCommit={onSet} />
      );
      break;
    case "enum":
      control = (
        <select value={JSON.stringify(shown ?? null)} onChange={(e) => onSet(JSON.parse(e.target.value))}>
          {nullable && <option value="null">auto</option>}
          {schema.enum!.map((v) => <option key={String(v)} value={JSON.stringify(v)}>{String(v)}</option>)}
        </select>
      );
      break;
    case "vector": {
      const n = schema.prefixItems!.length;
      const arr = Array.isArray(shown) ? (shown as number[]) : undefined;
      control = (
        <div className={`vec vec${n}`}>
          {Array.from({ length: n }, (_, i) => (
            <NumberField key={i} axis={n === 3 ? "xyz"[i] : n === 4 ? "wxyz"[i] : undefined} value={arr?.[i]} placeholder="–"
              onCommit={(v) => {
                const base = arr ? [...arr] : Array.from({ length: n }, () => 0);
                base[i] = v;
                onSet(base);
              }} />
          ))}
        </div>
      );
      break;
    }
    case "string":
      control = <TextField value={typeof shown === "string" ? shown : ""} placeholder={placeholder} onCommit={onSet} />;
      break;
    default:
      // Union types (e.g. a path or a stream) whose current value is a string edit as plain text.
      if (typeof shown === "string") {
        control = <TextField value={shown} placeholder={placeholder} mono onCommit={onSet} />;
        break;
      }
      control = (
        <TextField value={shown === undefined || shown === null ? "" : JSON.stringify(shown)} placeholder={placeholder}
          mono onCommit={(t) => { try { onSet(JSON.parse(t)); } catch { /* ignore invalid JSON */ } }} />
      );
  }
  return (
    <div className={`field ${isSet ? "set" : ""}`} title={doc}>
      <label>
        {name}
        {live && <span className="badge live" title="Applies instantly, no rebuild">live</span>}
      </label>
      <div className="control">{control}</div>
      <button className="reset" disabled={!isSet} title="Reset to default" onClick={onUnset}>↺</button>
    </div>
  );
}

function TextField({ value, placeholder, onCommit, mono }: {
  value: string; placeholder: string; mono?: boolean; onCommit: (v: string) => void;
}) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <input className={mono ? "mono" : ""} value={text} placeholder={placeholder}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => text !== value && onCommit(text)}
      onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
  );
}

export function SchemaForm({ type, params, only, liveKeys, onSet, onUnset }: Props) {
  const desc = useStudio((s) => s.schemas[type]);
  const describe = useStudio((s) => s.describe);
  const [filter, setFilter] = useState("");
  const [showAll, setShowAll] = useState(false);
  useEffect(() => describe(type), [type, describe]);

  const rows = useMemo(() => {
    if (!desc || desc === "loading" || !desc.schema) return [];
    const all = (desc as OptionDescription).schema!.properties;
    if (only) return only.filter((k) => k in all).map((k) => [k, all[k]] as [string, JsonSchema]);
    const props = Object.entries(all);
    // Explicitly-set fields first, then the rest in schema order.
    return [...props.filter(([k]) => k in params), ...props.filter(([k]) => !(k in params))];
  }, [desc, params, only]);

  if (!desc || desc === "loading") return <div className="muted">Loading {type}…</div>;
  if (!desc.schema) return <div className="muted">{type}: no editable schema yet ({desc.schemaError}).</div>;
  const visible = rows.filter(([k]) => !filter || k.toLowerCase().includes(filter.toLowerCase()));
  const limited = showAll || filter || only ? visible : visible.slice(0, Math.max(10, Object.keys(params).length));
  return (
    <div className="schema-form">
      {desc.summary && <div className="summary">{desc.summary}</div>}
      {liveKeys && !only && (
        <div className="legend">
          {liveKeys.size > 0 ? <><span className="badge live">live</span> instant · others rebuild</>
            : "changes rebuild the scene"}
        </div>
      )}
      {!only && (
        <input className="filter" placeholder={`Filter ${rows.length} fields…`} value={filter}
          onChange={(e) => setFilter(e.target.value)} />
      )}
      {limited.map(([key, schema]) => (
        <Field key={key} name={key} raw={schema} value={params[key]} isSet={key in params && params[key] !== undefined}
          doc={desc.fields[key]?.doc ?? ""} live={liveKeys?.has(key) ?? false}
          onSet={(v) => onSet(key, v)} onUnset={() => onUnset(key)} />
      ))}
      {!showAll && !filter && visible.length > limited.length && (
        <button className="link" onClick={() => setShowAll(true)}>Show all {visible.length} fields</button>
      )}
    </div>
  );
}
