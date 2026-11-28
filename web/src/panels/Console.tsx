import { useEffect, useRef } from "react";
import { useStudio } from "../store";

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
          {l.kind === "py" && !l.text.startsWith("#") ? <span className="prompt">&gt;&gt;&gt; </span> : null}
          {l.text}
        </div>
      ))}
    </div>
  );
}
