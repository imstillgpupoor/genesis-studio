import { Fragment, useEffect, useRef } from "react";
import { useStudio } from "../store";

// A light touch of syntax: comments, strings, numbers and the gs namespace, enough to scan a log of edits.
const TOKEN = /(#.*$)|('[^']*'|"[^"]*")|(\bgs\.[\w.]+)|(\b-?\d+(?:\.\d+)?(?:e-?\d+)?\b)/gm;

function highlight(text: string) {
  const out: React.ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(TOKEN)) {
    if (m.index! > last) out.push(text.slice(last, m.index));
    const cls = m[1] ? "tk-comment" : m[2] ? "tk-string" : m[3] ? "tk-api" : "tk-number";
    out.push(<span key={m.index} className={cls}>{m[0]}</span>);
    last = m.index! + m[0].length;
  }
  out.push(text.slice(last));
  return out.map((n, i) => <Fragment key={i}>{n}</Fragment>);
}

export function Console() {
  const logs = useStudio((s) => s.logs);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [logs]);
  return (
    <div className="panel-body console" ref={ref}>
      {logs.map((l, i) => (
        <div key={i} className={`line ${l.kind}`}>
          <span className="prompt">{l.kind === "error" ? "!" : l.text.startsWith("#") ? " " : "›"}</span>
          <span className="text">{l.kind === "py" ? highlight(l.text) : l.text}</span>
        </div>
      ))}
    </div>
  );
}
